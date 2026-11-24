"""CPU-only direct-probe protocol validation. Never load Vulkan or a model."""
import copy
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from verify_vulkan_allocation import RETIREMENT_POLICIES, observe_released_backing, operation_plan, read_measured_frame, retire_owned_probe, validate_frame


class DirectVulkanProtocolTests(unittest.TestCase):
    def test_release_timeline_has_explicit_bounds_and_does_not_send_native_commands(self):
        process=Mock();process.pid=123;process.poll.return_value=None
        target=Mock();target.memory_info.return_value=SimpleNamespace(private=100)
        observer=Mock();observer.memory_info.return_value=SimpleNamespace(private=50)
        for value in (True,0,-1,11):
            with self.assertRaises(ValueError):observe_released_backing(process,value,[])
        with patch('verify_vulkan_allocation.psutil.Process',side_effect=[target,observer]),\
             patch('verify_vulkan_allocation.time.monotonic',side_effect=[0,.1,.2,.3]),\
             patch('verify_vulkan_allocation.census.host_memory_sample',return_value={'committed_bytes':500}):
            result=observe_released_backing(process,.1,[])
        self.assertEqual(len(result['samples']),1)
        self.assertFalse(result['further_child_commands_or_Vulkan_calls'])
        process.stdin.write.assert_not_called()

    def test_host_controls_do_not_allocate_and_leave_original_protocol_unchanged_when_disabled(self):
        original=operation_plan('host-visible',True,'implicit-memory-first')
        controlled=operation_plan('host-visible',True,'implicit-memory-first',True)
        idle=[pair for pair in controlled if pair[0].startswith('host-idle-control-')]
        self.assertEqual(len(idle),3);self.assertTrue(all(op=='idle' for _,op in idle))
        self.assertEqual([pair for pair in controlled if pair not in idle],original)

    def test_host_measurement_brackets_native_call_and_keeps_nonadditive_deltas_separate(self):
        events=[];process=Mock();process.pid=123
        observer=Mock();observer.memory_info.side_effect=[SimpleNamespace(private=1000),SimpleNamespace(private=1004)]
        target=Mock();target.memory_info.side_effect=[SimpleNamespace(private=100),SimpleNamespace(private=164)]
        def host():
            events.append('host')
            return {'committed_bytes':1000 if len(events)==1 else 1128,'commit_limit_bytes':4096}
        with patch('verify_vulkan_allocation.census.host_memory_sample',side_effect=host),\
             patch('verify_vulkan_allocation.psutil.Process',side_effect=[observer,target]),\
             patch('verify_vulkan_allocation.read_probe_frame',return_value={'phase':'allocate'}):
            frame,measurement=read_measured_frame(process,'allocate',[],None,lambda:events.append('call'),True)
        self.assertEqual(events,['host','call','host'])
        self.assertEqual(measurement['host_committed_delta_bytes'],128)
        self.assertEqual(measurement['native_private_delta_bytes'],64)
        self.assertEqual(measurement['observer_private_delta_bytes'],4)
        self.assertEqual(measurement['host_limit_delta_bytes'],0)
        self.assertNotIn('summed_host_charge',measurement)

    def test_factorial_lifecycles_keep_both_allocations_mapped_from_before_bind_through_work(self):
        for name,policy in RETIREMENT_POLICIES.items():
            if not policy['hold_mapping']:continue
            operations=operation_plan('host-visible',True,name)
            labels=[label for label,_ in operations];ops=[op for _,op in operations]
            self.assertNotIn('unmap',ops)
            self.assertLess(labels.index('memory-persistently-mapped'),labels.index('memory-bound'))
            self.assertLess(labels.index('reuse-memory-persistently-mapped'),labels.index('reuse-memory-bound'))
            self.assertEqual(ops.count('map'),2)
            with self.assertRaises(ValueError):operation_plan('device-local',False,name)
        with self.assertRaises(ValueError):operation_plan('host-visible',False,'unknown')

    def test_requested_release_order_is_not_inferred_without_native_observation(self):
        for name,policy in RETIREMENT_POLICIES.items():
            if not policy['hold_mapping']:continue
            frame={'device_address_enabled':True,'buffer_alive':False,'memory_alive':False,'mapped':False,
                   'bound':False,'mapped_at_release':True,'explicit_unmap_performed':policy['explicit_unmap_policy'],**policy}
            validate_frame(frame,'release','host-visible','on',retirement=name)
            for field in ('mapped_at_release','explicit_unmap_performed','memory_first_policy'):
                wrong={**frame,field:not frame[field]}
                with self.assertRaises(ValueError):validate_frame(wrong,'release','host-visible','on',retirement=name)
            with self.assertRaises(ValueError):validate_frame({'device_address_enabled':True},None,'host-visible','on',retirement=name)

    def test_deferred_flush_occurs_after_release_and_before_reallocation_without_claiming_live_trim(self):
        plan=operation_plan('device-local',True);labels=[label for label,_ in plan]
        self.assertLess(labels.index('resource-released'),labels.index('driver-deferred-free-flushed'))
        self.assertLess(labels.index('release-delayed'),labels.index('driver-deferred-free-flushed'))
        self.assertLess(labels.index('driver-deferred-free-flushed'),labels.index('reuse-buffer-created'))
        self.assertNotIn('driver-deferred-free-flushed',[label for label,_ in operation_plan('device-local')])

    def test_pageable_features_must_be_observed_with_their_priority_dependency(self):
        base={'device_address_enabled':True,'buffer_alive':False}
        with self.assertRaises(ValueError):validate_frame(base,None,'device-local','on','pageable')
        frame={**base,'pageable_feature_enabled':True,'memory_priority_enabled':False}
        with self.assertRaises(ValueError):validate_frame(frame,None,'device-local','on','pageable')
        frame['memory_priority_enabled']=True
        validate_frame(frame,None,'device-local','on','pageable')
        with self.assertRaises(ValueError):validate_frame(frame,None,'device-local','on','default')

    def test_job_retirement_is_verified_even_after_a_clean_native_process_exit(self):
        owner=Mock();owner.active.return_value=0;process=Mock();process.poll.return_value=0
        retire_owned_probe(owner,process);owner.retire.assert_called_once_with(process)
        owner.active.return_value=1
        with self.assertRaisesRegex(RuntimeError,'Job retirement not verified'):retire_owned_probe(owner,process)

    def test_explicit_device_local_policy_excludes_mapping_and_checks_after_bind(self):
        plan=operation_plan('device-local');operations=[op for _,op in plan]
        self.assertNotIn('map',operations)
        self.assertLess(operations.index('allocate'),operations.index('bind'))
        self.assertLess(operations.index('bind'),operations.index('fill-check'))
        self.assertEqual(operations.count('fill-check'),2)
        self.assertGreater(operations.index('device-destroy'),max(i for i,op in enumerate(operations) if op=='release'))

    def test_host_visible_policy_inserts_map_unmap_without_silently_changing_type(self):
        ops=[op for _,op in operation_plan('host-visible')]
        self.assertEqual(ops[ops.index('bind')+1:ops.index('fill-check')],['map','unmap'])
        with self.assertRaises(ValueError):operation_plan('unknown')

    def test_effective_flags_and_features_are_verified_not_inferred_from_environment(self):
        base={'device_address_enabled':True,'buffer_alive':True,'memory_flags':1,'memory_alive':True,'bound':True}
        validate_frame(base,'bind','device-local','on')
        with self.assertRaises(ValueError):validate_frame({**base,'memory_flags':7},'bind','device-local','on')
        with self.assertRaises(ValueError):validate_frame(base,'bind','host-visible','on')
        with self.assertRaises(ValueError):validate_frame(base,'bind','device-local','off')
        validate_frame({**base,'memory_flags':7},'bind','host-visible','on')

    def test_unconfirmed_release_or_transfer_is_not_accepted_as_a_completed_stage(self):
        frame={'device_address_enabled':False,'buffer_alive':False,'memory_alive':False,'bound':False,'mapped':False}
        validate_frame(frame,'release','device-local','off')
        for key in ('buffer_alive','memory_alive','bound','mapped'):
            with self.assertRaises(ValueError):validate_frame({**frame,key:True},'release','device-local','off')
        with self.assertRaises(ValueError):validate_frame(frame,'fill-check','device-local','off')
        validate_frame({**frame,'GPU_endpoint_check':True},'fill-check','device-local','off')


if __name__=='__main__':unittest.main()
