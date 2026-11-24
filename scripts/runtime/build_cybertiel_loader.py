"""Build the pinned loader with eager whole-file prefetch disabled; never load a model."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import urllib.request

ROOT = Path(r'D:\Codex\strata\model-console\loader-build')
VS = Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
CMAKE = VS/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'


def main():
    if not (ROOT/'owner.json').is_file():
        raise RuntimeError('Declared build owner/root required')
    for name in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[name] = str(ROOT/'tmp')
    os.environ['MSBUILDDISABLENODEREUSE'] = '1'
    def fetch(url):
        return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'Veyra-Core-loader-repair'}), timeout=60)
    commit = 'abb76ab380c7f3f731e365a859fb4cc64e939bb8'
    archive = ROOT/'source.tar.gz'
    if not archive.exists():
        with fetch(f'https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{commit}') as response, archive.open('xb') as output:
            while block := response.read(1024*1024):
                output.write(block)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != '2e7b15ac1b42a02c0c5256f3268b312cae60d2ad7b98354ccb567a7182ffeb33':
        raise RuntimeError('Pinned upstream source archive differs')
    source_parent = ROOT/'source'
    source_parent.mkdir(exist_ok=True)
    with tarfile.open(archive) as source:
        for item in source.getmembers():
            if item.name != 'llama.cpp-'+commit and not item.name.startswith('llama.cpp-'+commit+'/'):
                raise RuntimeError('Archive revision differs')
            # Web UI sources are not inputs to the shared-library target and
            # include paths exceeding Windows' legacy MAX_PATH.
            if '/tools/ui/' in item.name:
                continue
            path = source_parent/item.name
            if not path.resolve().is_relative_to(source_parent.resolve()) or not (item.isdir() or item.isfile()):
                raise RuntimeError('Unexpected archive entry')
            source.extract(item, source_parent, filter='data')
    source = next(source_parent.iterdir())
    target = source/'src/llama-model.cpp'
    before = target.read_bytes()
    old = b'ml.init_mappings(true, use_mlock ? &pimpl->mlock_mmaps : nullptr);'
    new = b'ml.init_mappings(false, use_mlock ? &pimpl->mlock_mmaps : nullptr);'
    if before.count(old) != 1:
        raise RuntimeError('Pinned loader differs')
    target.write_bytes(before.replace(old,new))
    loader = source/'src/llama-model-loader.cpp'
    upload_old = b'            } else {\n                ggml_backend_tensor_set(cur, data, 0, n_size);\n            }\n        } else {'
    upload_new = b'''            } else {
#ifdef _WIN32
                const auto device = ggml_backend_buft_get_device(ggml_backend_buffer_get_type(cur->buffer));
                const auto registry = device ? ggml_backend_dev_backend_reg(device) : nullptr;
                if (registry && std::string(ggml_backend_reg_name(registry)) == "Vulkan" &&
                        !ggml_backend_buffer_is_host(cur->buffer)) {
                    // Bound Vulkan's synchronous pinned staging allocation.
                    constexpr size_t chunk_size = 16 * 1024 * 1024;
                    for (size_t offset = 0; offset < n_size; offset += chunk_size) {
                        const size_t count = std::min(chunk_size, n_size - offset);
                        ggml_backend_tensor_set(cur, data + offset, offset, count);
                        if (!check_tensors) {
                            mapping->unmap_fragment(weight->offs + offset, weight->offs + offset + count);
                        }
                    }
                } else {
                    ggml_backend_tensor_set(cur, data, 0, n_size);
                }
#else
                ggml_backend_tensor_set(cur, data, 0, n_size);
#endif
            }
        } else {'''
    data = loader.read_bytes()
    if data.count(upload_old) != 1:
        raise RuntimeError('Pinned upload path differs')
    loader.write_bytes(data.replace(upload_old, upload_new))
    mmap = source/'src/llama-mmap.cpp'
    release_old = b'''    void unmap_fragment(size_t first, size_t last) {
        GGML_UNUSED(first);
        GGML_UNUSED(last);
    }'''
    release_new = b'''    void unmap_fragment(size_t first, size_t last) {
        if (last <= first || last > size) { return; }
        // Windows cannot unmap a fragment of this file view. VirtualUnlock on
        // unlocked file-backed pages releases their residency without changing
        // the view or file contents (ERROR_NOT_LOCKED is the documented result).
        if (!VirtualUnlock((char *) addr + first, last - first)) {
            const DWORD error = GetLastError();
            if (error != ERROR_NOT_LOCKED) {
                LLAMA_LOG_WARN("mapped upload source release unavailable: %lu\\n", (unsigned long) error);
            }
        }
    }'''
    data = mmap.read_bytes()
    if data.count(release_old) != 1:
        raise RuntimeError('Pinned Windows mapped-page release differs')
    mmap.write_bytes(data.replace(release_old, release_new))
    configure = [str(CMAKE), '-S', str(source), '-B', str(ROOT/'build'),
        '-G', 'Visual Studio 17 2022', '-A', 'x64', '-DBUILD_SHARED_LIBS=ON',
        '-DGGML_BACKEND_DL=ON', '-DGGML_NATIVE=OFF', '-DGGML_VULKAN=OFF',
        '-DGGML_RPC=OFF', '-DLLAMA_BUILD_TESTS=OFF', '-DLLAMA_BUILD_EXAMPLES=OFF',
        '-DLLAMA_BUILD_SERVER=OFF', '-DLLAMA_BUILD_TOOLS=OFF', '-DLLAMA_CURL=OFF']
    manifest = {'commit':commit, 'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'patches':[{'file':'src/llama-model.cpp','before':old.decode(),'after':new.decode()},
                   {'file':'src/llama-model-loader.cpp','before':upload_old.decode(),'after':upload_new.decode()},
                   {'file':'src/llama-mmap.cpp','before':release_old.decode(),'after':release_new.decode()}],
        'configure':configure, 'build':[str(CMAKE),'--build',str(ROOT/'build'),'--config','Release','--target','llama','-j','2'],
        'quality':'No model/quant/context/KV/MTP changes; disable eager prefetch, chunk uploads at16MiB and release completed upload source pages', 'state':'prepared'}
    (ROOT/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    with (ROOT/'build.log').open('w') as log:
        for command in (configure,manifest['build']):
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError('Loader build failed; see '+str(ROOT/'build.log'))
    manifest['state'] = 'built'
    (ROOT/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'state':'built','commit':commit,'output':str(ROOT/'build/bin/Release')}))


if __name__ == '__main__':
    main()
