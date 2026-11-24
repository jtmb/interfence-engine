"""CPU-only checks of exact native source hooks; no build, model, GPU or service."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
import build_native_workspace as builder


class NativeWorkspaceBuildTests(unittest.TestCase):
    def test_host_commit_telemetry_is_additive_and_quiet_interval_precedes_native_readback(self):
        header=(builder.REPO/'scripts/runtime/patches/native_workspace_vulkan.hpp').read_text()
        self.assertIn('if (output && output_count >= 10)',header)
        self.assertIn('if (output_count >= 14)',header)
        self.assertIn('output[10] = before.commit_limit',header)
        self.assertIn('output[12] = after.commit_headroom',header)
        fixture=(builder.REPO/'scripts/checks/native_workspace_probe.cpp').read_text()
        start=fixture.index('std::this_thread::sleep_for')
        end=fixture.index('minimum_released =',start)
        self.assertIn('milliseconds(settle_ms)',fixture[start:end])
        self.assertNotIn('ggml_backend_tensor_get',fixture[start:end])
        self.assertIn('System-wide commit metadata unavailable',fixture)

    def test_descriptor_retirement_is_context_quiescent_opt_in_and_rebuilds_bookkeeping_without_backend_teardown(self):
        header=(builder.REPO/'scripts/runtime/patches/native_workspace_vulkan.hpp').read_text()
        start=header.index('            const char * reset_descriptors')
        fragment=header[start:header.index('            const char * flush',start)]
        for required in ('STRATA_VK_WORKSPACE_RESET_DESCRIPTORS','ctx->descriptor_set_idx == 0',
                'ctx->pipeline_descriptor_set_requirements == 0','ctx->tensor_ctxs.empty()',
                'ctx->gc.contexts.empty()','resetDescriptorPool','descriptor_sets.clear()',
                'descriptor_set_bindings.clear()','descriptor_reset_completed = true'):
            self.assertIn(required,fragment)
        for forbidden in ('destroyDescriptorPool','destroyFence','destroyDevice','ggml_vk_cleanup','freeMemory'):
            self.assertNotIn(forbidden,fragment)

    def test_deferred_progress_hint_is_opt_in_after_release_without_allocating_memory_or_resetting_device(self):
        header=(builder.REPO/'scripts/runtime/patches/native_workspace_vulkan.hpp').read_text()
        fragment=header[header.index('        if (released) {'):header.index('    const uint64_t after_bytes')]
        self.assertIn('STRATA_VK_WORKSPACE_FLUSH_DEFERRED',fragment)
        self.assertIn('std::strcmp(flush, "1") == 0',fragment)
        self.assertIn('createBuffer',fragment);self.assertIn('destroyBuffer',fragment)
        self.assertNotIn('allocateMemory',fragment);self.assertNotIn('destroyDevice',fragment)
        self.assertIn('deferred_flush_completed',fragment)

    def test_hook_rejects_missing_or_ambiguous_source_instead_of_widening_a_patch(self):
        self.assertEqual(builder.replace_once('before exact after','exact','new'),'before new after')
        for text in ('before after','exact exact'):
            with self.assertRaisesRegex(ValueError,'Pinned native hook differs'):
                builder.replace_once(text,'exact','new')

    @unittest.skipUnless(sys.platform=='win32','Pinned Windows source fixture')
    def test_patches_only_three_native_files_and_additive_headers_preserving_shaders(self):
        # Small owned fixture, not a copy of the native build or its generated assets.
        parent=Path(r'D:\Codex\strata\state\tmp')
        with tempfile.TemporaryDirectory(prefix='native-workspace-hooks-',dir=parent) as directory:
            root=Path(directory);relative=Path('ggml/src/ggml-vulkan');target=root/relative
            target.mkdir(parents=True)
            names=('ggml-vulkan.cpp','ggml-vulkan-buffers.cpp','ggml-vulkan-types.h')
            for name in names:shutil.copy2(builder.ORIGINAL/'source'/relative/name,target/name)
            shader=target/'untouched-shader.comp';shader.write_bytes(b'fixture immutable kernel\n')
            hashes=builder.patch_source(root)
            self.assertEqual(len(hashes),5)
            self.assertEqual(shader.read_bytes(),b'fixture immutable kernel\n')
            native=(target/'ggml-vulkan.cpp').read_text()
            self.assertEqual(native.count('strata_workspace_checkpoint(ctx, false);'),1)
            self.assertIn('strata_workspace_control_v1',native)
            self.assertEqual(native.count('void ggml_vk_cleanup(ggml_backend_vk_context * ctx)'),1)
            self.assertIn('workspace_allocation_bytes = mem_req.size', (target/'ggml-vulkan-buffers.cpp').read_text())
            self.assertIn('native_workspace::state workspace_control_state', (target/'ggml-vulkan-types.h').read_text())
            with self.assertRaisesRegex(ValueError,'Pinned native hook differs'):
                builder.patch_source(root)

    def test_private_native_adapter_does_not_offer_full_cleanup_as_live_reclamation(self):
        header=(builder.REPO/'scripts/runtime/patches/native_workspace_vulkan.hpp').read_text()
        self.assertNotIn('ggml_vk_cleanup(',header)
        self.assertNotIn('destroyFence(',header)
        self.assertNotIn('destroyCommandPool(',header)
        self.assertIn('ggml_backend_is_vk(backend)',header)
        self.assertIn('ctx->submit_pending',header)
        self.assertIn('!b->workspace_imported',header)
        self.assertIn('release_exclusive',header)
        self.assertIn('bindings.clear()',header)
        self.assertIn('K32GetProcessMemoryInfo',header)
        self.assertIn('K32GetPerformanceInfo',header)


if __name__=='__main__':unittest.main()
