"""Default-off scope/ownership gates; actual GPU byte checks are a separate fixture."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]/'native/llama.cpp'


class KvPriorityTests(unittest.TestCase):
    def test_backend_refuses_unknown_owners_and_invalid_values_before_native_call(self):
        text=(ROOT/'ggml/src/ggml-vulkan/ggml-vulkan.cpp').read_text()
        body=text.split('static bool ggml_backend_vk_buffer_set_memory_priority_v1(',1)[1].split('\nstatic void *',1)[0]
        for gate in ('buffer->iface.free_buffer != ggml_backend_vk_buffer_free_buffer','!buffer->context',
                '!(priority >= 0.0f && priority <= 1.0f)','!device->pageable_memory',
                '!device->memory_priority','!ctx->dev_buffer->device_memory','if (!set_priority)','if (!device)'):
            self.assertIn(gate,body)
            self.assertLess(body.index(gate),body.index('set_priority(device->device,'))
        self.assertLess(body.index('ctx->device.lock()'),body.index('guard(device->mutex)'))
        self.assertNotIn('memcpy',body);self.assertNotIn('allocateMemory',body)

    def test_opt_in_requires_both_extensions_and_features(self):
        text=(ROOT/'ggml/src/ggml-vulkan/ggml-vulkan.cpp').read_text()
        self.assertIn('!device->pageable_memory || !device->memory_priority',text)
        self.assertIn('!pageable_features.pageableDeviceLocalMemory || !memory_priority_features.memoryPriority',text)
        self.assertIn('getenv("GGML_VK_ENABLE_PAGEABLE_MEMORY")',text)
        self.assertIn('bool pageable_memory = false;', (ROOT/'ggml/src/ggml-vulkan/ggml-vulkan-types.h').read_text())

    def test_cache_hook_is_explicit_not_model_named_and_defaults_to_original_allocation(self):
        text=(ROOT/'src/llama-kv-cache.cpp').read_text()
        self.assertIn('if ((priority_env || observe_owners_env) && !no_alloc && !ggml_backend_buft_is_host(buft))',text)
        self.assertIn('if (!set_priority(owner, memory_priority))',text)
        self.assertIn('ggml_backend_buffer_get_type(tensor->buffer) != buft',text)
        self.assertIn('std::find(owners.begin(), owners.end(), tensor->buffer)',text)
        self.assertIn('owners.size() >= 1024',text)
        for value in ('low','high'):self.assertIn('strcmp(priority_env, "'+value+'")',text)
        self.assertIn('not an OS residency guarantee',text)
        self.assertEqual(text.count('ctxs_bufs.emplace(std::move(ctx), buft, "kv cache")'),1)
        self.assertNotIn('cybertiel',text.lower())

    def test_observation_does_not_enable_priority_and_refuses_unknown_selector(self):
        text=(ROOT/'src/llama-kv-cache.cpp').read_text()
        body=text.split('if ((priority_env || observe_owners_env)',1)[1].split('LLAMA_LOG_INFO("%s: %10s KV buffer',1)[0]
        self.assertLess(body.index('if (priority_env) {'),body.index('ggml_backend_reg_get_proc_address'))
        self.assertLess(body.index('if (priority_env) {'),body.index('set_priority(owner, memory_priority)'))
        self.assertIn('if (observe_owners_env)',body)
        self.assertIn('priority_env ? priority_env : "default"',body)
        self.assertIn('strcmp(observe_owners_env, "1") != 0',text)


if __name__=='__main__':unittest.main()
