"""CPU-only exact source-hook and fixture-boundary tests; no native/GPU load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_attention_trace_native as build


class AttentionTraceBuildTests(unittest.TestCase):
    def test_scalar_subgroup_preference_requires_actual_backend_control_capability(self):
        source='#include "ggml-vulkan-common.h"\nresult.subgroup_size = n_rows < 4 ? 32 : device->subgroup_size;'
        result=build.patch_subgroup_policy(source)
        self.assertIn('device->subgroup_size_control, device->subgroup_min_size, device->subgroup_max_size',result)
        self.assertIn('attention_subgroup::choose(32, device->subgroup_size',result)
        with self.assertRaises(ValueError):build.patch_subgroup_policy(result)

    def test_hooks_keep_original_math_and_change_only_existing_shuffle_flag_or_observation(self):
        cpp='(old_amd_windows   ? 8 : 0)\n    vk::PipelineShaderStageCreateFlags pipeline_shader_stage_create_flags{};'
        result=build.patch_cpp(cpp)
        self.assertIn('strata_attention_wide_shuffle(device)',result)
        self.assertIn('strata_attention_trace_shader',result)
        self.assertNotIn('f32acc =',result)
        for invalid in ('unknown',cpp+cpp):
            with self.assertRaises(ValueError):build.patch_cpp(invalid)

    def test_dispatch_trace_is_after_bindings_and_before_push_without_reordering_them(self):
        line='    subctx->s->buffer->buf.pushConstants(pipeline->layout, vk::ShaderStageFlagBits::eCompute, 0, push_constant_size(push_constants), push_constant_data(push_constants));'
        text='#include "ggml-vulkan-push-constants.h"\n'+line
        result=build.patch_common(text)
        self.assertLess(result.index('strata_attention_trace_dispatch('),result.index('->buf.pushConstants('))
        self.assertIn(line,result)

    def test_native_diagnostic_requires_two_fixture_gates_and_does_not_enable_driver_writes(self):
        text=(build.REPO/'scripts/runtime/patches/native_attention_trace.hpp').read_text()
        for value in ('STRATA_VK_ATTENTION_DIAGNOSTIC','STRATA_VK_SPARSE_KV_FIXTURE','STRATA_VK_ATTENTION_WIDE_SHUFFLE',
                'device->vendor_id!=VK_VENDOR_ID_AMD','device->driver_id!=vk::DriverId::eAmdProprietary',
                'bytes>8*1024*1024','bytes!=128','std::filesystem::exists(path)'):
            self.assertIn(value,text)
        for forbidden in ('vkQueueSubmit','setPNext','ggml_vk_cleanup','ggml_prec_set_acc'):
            self.assertNotIn(forbidden,text)


if __name__=='__main__':unittest.main()
