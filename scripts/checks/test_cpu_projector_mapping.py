"""Source scope/lifetime contracts; actual byte/image tests are separate native gates."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]/'native/llama.cpp/tools/mtmd'


class CpuProjectorMappingTests(unittest.TestCase):
    def test_metadata_estimation_keeps_original_no_allocation_path(self):
        text=(ROOT/'clip.cpp').read_text(encoding='utf-8')
        self.assertIn('if (mapped_env && !ctx_clip.no_alloc)',text)
        self.assertIn('if (mapped_env && strcmp(mapped_env, "1") != 0)',text)
        self.assertLess(text.index('Invalid CPU mapped projector selector'),text.index('if (mapped_env && !ctx_clip.no_alloc)'))
        self.assertNotIn('strcmp(mapped_env, "1") != 0 || ctx_clip.no_alloc',text)

    def test_actual_image_probe_supplies_complete_output_buffer_before_encode(self):
        text=(Path(__file__).resolve().parent/'cpu_projector_mapping_probe.cpp').read_text(encoding='utf-8')
        for gate in ('clip_n_mmproj_embd(ctx)','clip_n_output_tokens(ctx, &image)',
                '4*1024*1024/size_t(tokens)','std::numeric_limits<float>::quiet_NaN()',
                'std::isfinite(value)','std::memcmp(expected.data(), actual.data(), n) == 0'):
            self.assertIn(gate,text)
        self.assertLess(text.index('std::vector<float> embeddings('),text.index('require_probe(clip_image_encode('))

    def test_cpu_only_opt_in_keeps_original_allocator_and_reads(self):
        text=(ROOT/'clip.cpp').read_text(encoding='utf-8')
        self.assertIn('std::getenv("VEYRA_MTMD_CPU_MMAP")',text)
        for gate in ('strcmp(mapped_env, "1") != 0','ctx_clip.no_alloc','model.modality != CLIP_MODALITY_VISION',
                'GGML_BACKEND_DEVICE_TYPE_CPU','!ggml_backend_buft_is_host(buft)','tensors_to_load.size() > 65536',
                'cur->buffer || cur->data || cur->view_src','GGML_TYPE_F32','GGML_TYPE_F16','GGML_TYPE_BF16',
                'std::numeric_limits<size_t>::max() / extent','extent != ggml_nbytes(cur)'):
            self.assertIn(gate,text)
        self.assertEqual(text.count('ctx_clip.buf.reset(ggml_backend_alloc_ctx_tensors_from_buft(ctx_clip.ctx_data.get(), buft))'),1)
        self.assertIn('fin.read(reinterpret_cast<char *>(cur->data), num_bytes)',text)
        self.assertIn('ggml_backend_cpu_buffer_from_ptr',text)
        self.assertIn('ctx_clip.mapped_weights->range(offset, num_bytes)',text)

    def test_owner_lifetime_outlives_scheduler_buffers_and_declines_write_sharing(self):
        text=(ROOT/'clip.cpp').read_text(encoding='utf-8');body=text.split('~clip_ctx() {',1)[1].split('// this function',1)[0]
        self.assertLess(body.index('ggml_backend_sched_synchronize'),body.index('buf.reset()'))
        self.assertLess(body.index('buf.reset()'),body.index('mapped_weights.reset()'))
        header=(ROOT/'readonly-cpu-weights.hpp').read_text()
        for gate in ('GENERIC_READ, FILE_SHARE_READ','PAGE_READONLY','FILE_MAP_READ','length > bytes - offset',
                'readonly_cpu_weights(const readonly_cpu_weights &) = delete','UnmapViewOfFile','CloseHandle(mapping)',
                'CloseHandle(file)','std::numeric_limits<size_t>::max()'):
            self.assertIn(gate,header)
        self.assertNotIn('PAGE_READWRITE',header);self.assertNotIn('FILE_SHARE_WRITE',header)


if __name__=='__main__':unittest.main()
