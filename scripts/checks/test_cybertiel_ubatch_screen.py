"""Candidate-scope and failed-screen retention checks; no inference or telemetry."""
import copy
import io
import json
import re
from functools import lru_cache
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
import cybertiel_ubatch_screen as screen
from cybertiel_model import (NATIVE, DISABLE_HOST_VISIBLE, runtime_plan, ubatch_benchmark_plan,
    gate_up23_benchmark_plan, no_op_offload_benchmark_plan, gate_up24_noop_benchmark_plan,
    cpu24_min1024_rebar_benchmark_plan, cpu24_min1024_rebar_none_load_benchmark_plan,
    cpu25_min1024_base_benchmark_plan, cpu25_min1024_rebar_none_load_benchmark_plan,
    cpu26_min1024_base_benchmark_plan, cpu26_min1024_rebar_none_load_benchmark_plan,
    cpu26_t12_min1024_base_benchmark_plan, cpu26_t12_min1024_none_load_control_plan,
    cpu26_t12_min1024_rebar_none_load_benchmark_plan,
    cpu26_t24_b12_min1024_base_benchmark_plan,
    cpu26_t24_b12_min1024_none_load_control_plan,
    cpu26_t24_b12_min1024_rebar_none_load_benchmark_plan,
    cpu26_t16_b12_min1024_base_benchmark_plan,
    cpu26_t16_b12_min1024_none_load_control_plan,
    cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan,
    cpu26_t16_b16_min1024_base_benchmark_plan,
    cpu26_t16_b16_min1024_none_load_control_plan,
    cpu26_t16_b16_min1024_rebar_none_load_benchmark_plan,
    cpu27_t16_b16_min1024_base_benchmark_plan,
    cpu27_t16_b16_min1024_none_load_control_plan,
    cpu27_t16_b16_min1024_rebar_none_load_benchmark_plan,
    parse_rebar_memory_capability, environment_for_plan)


# These plan-only tests require exact agreement with the November 8 declaration.
# The original plan is evidence, not a recipe to rewrite after a model move.
HISTORICAL_DOMAIN_V2_TESTS = frozenset(
    {
        "test_cpu27_mmap_plan_is_matched_rebar_only_and_rejects_thread_drift",
        "test_decode_confidence_only_changes_draft_cutoff_not_target_sampler",
        "test_decode_full17_reduces_handoffs_without_changing_mtp_quant_or_caches",
        "test_decode_mtp2_is_candidate_first_with_one_argument_change_and_fixed_quality_contract",
        "test_decode_mtp2_threads24_keeps_prefill_pool_and_protected_model_settings",
        "test_decode_mtp6_uses_winning_rebar_control_and_only_changes_draft_depth_and_one_layer",
        "test_expert_streaming_retains_original_compute_libraries_and_exact_large_prefill",
        "test_explicit_owner_ram_floor_is_disclosed_and_does_not_change_runtime_or_commit_guards",
        "test_mapped_expert_cache_is_private_and_matched_with_fixed_quant_context_mtp",
        "test_matched_cpu25_rebar_none_plan_is_exact_abba_candidate",
        "test_matched_cpu26_plan_uses_measured_gpu_relief_and_exact_abba_labels",
        "test_matched_cpu26_t12_none_load_plan_isolates_rebar",
        "test_matched_cpu26_t16_b12_none_load_plan_isolates_rebar",
        "test_matched_cpu26_t16_b16_none_load_plan_isolates_rebar",
        "test_matched_cpu26_t24_b12_none_load_plan_isolates_rebar",
        "test_matched_cpu27_t16_b16_none_load_plan_isolates_rebar",
        "test_matched_rebar_none_plan_changes_only_reviewed_load_mode_and_memory_policy",
        "test_matched_rebar_plan_is_two_fresh_ab_ba_pairs_with_only_memory_policy_changed",
        "test_min1024_candidate_keeps_base_guards_and_changes_only_image_floor",
        "test_native_moe_cache_uses_original_runtime_and_all_projections_with_matched_rebar",
        "test_pageable_cpu256_is_matched_allocated_not_disk_streamed_and_preserves_guards",
        "test_prefill384_changes_only_target_microbatch_and_preserves_winner_guards",
        "test_prefill512_is_a_distinct_single_microbatch_change_not_an_unchecked384_override",
        "test_prefill_aligned384_changes_only_batch_alignment_and_retains384_workspace",
        "test_u512_cpu16_cpuvision_has_exact_extra_gpu_layer_and_no_other_change",
        "test_u512_cpu17_cpuvision_requires_same_bf16_image_case_and_real_vision_gate",
        "test_u512_cpu20_mtp2_is_distinct_and_keeps_real_mtp_and_protected_capabilities",
        "test_u512_gpu_placement_uses_latest_winner_and_only_changes_reviewed_expert_layers",
    }
)


@lru_cache(maxsize=1)
def historical_domain_v2_path_only():
    fixed = screen.DOMAIN_DECLARATION / "runtime-plan-fixed.json"
    if (
        screen.digest(fixed)
        != "5c68302005129dcb5268f65503e93fd2e037698247f414f8bf41921f786e2793"
        or screen.digest(screen.DOMAIN_REQUEST)
        != "454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab"
        or screen.digest(screen.PROFILE) != screen.PROFILE_SHA256
    ):
        return False
    original = json.loads(fixed.read_text(encoding="utf-8"))
    if (
        original.pop("device_preflight", None)
        != "Vulkan0: AMD Radeon RX 7900 XT (enumeration only)"
    ):
        return False
    current = gate_up24_noop_benchmark_plan(
        json.loads(screen.PROFILE.read_text(encoding="utf-8-sig"))
    )
    if current == original:
        return False

    # Compare only the four locations proven to contain the moved weights.
    # Any other plan drift leaves the tests enabled and the runner fail-closed.
    def moved_path(value):
        old_root = "F:\\models\\"
        if value.startswith(old_root):
            return "F:\\Strata-data\\models\\" + value[len(old_root) :]
        return value

    for key in ("model", "verified_head"):
        original[key]["path"] = moved_path(original[key]["path"])
    for flag in ("--mmproj", "-m"):
        index = original["argv"].index(flag) + 1
        original["argv"][index] = moved_path(original["argv"][index])
    return current == original


class UbatchScreenTests(unittest.TestCase):
    def setUp(self):
        if (
            self._testMethodName in HISTORICAL_DOMAIN_V2_TESTS
            and historical_domain_v2_path_only()
        ):
            self.skipTest(
                "2026-12-06: immutable 2026-11-08 domain-v2 plan pins F:\\models; "
                f"only model-library paths moved. Evidence: {screen.DOMAIN_DECLARATION / 'runtime-plan-fixed.json'}"
            )

    def config(self):
        return json.loads(screen.PROFILE.read_text(encoding='utf-8-sig'))

    def test_min1024_candidate_keeps_base_guards_and_changes_only_image_floor(self):
        case=r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_000308_843037_cpu24-noop-code-vision-predeclaration\vision-case-predeclared.json'
        manifests=[]
        for selector in ('--cpu-gate-up24-noop-domain-v2','--cpu24-v2-vision-min1024',
                         '--cpu24-v2-vision-min1024-rebar'):
            stream=io.StringIO()
            with patch.object(sys,'argv',['screen',selector,'--vision-case',case]),patch('sys.stdout',stream):
                screen.main()
            manifests.append(json.loads(stream.getvalue()))
        old,floor,rebar=manifests
        self.assertEqual(floor['mode'],'plan_only_no_process_started')
        base=old['plans'][0]['argv'];index=base.index('--host')
        expected=base[:index]+['--image-min-tokens','1024']+base[index:]
        self.assertEqual(floor['plans'][0]['argv'],expected)
        self.assertEqual(floor['predeclared_request_sha256'],old['predeclared_request_sha256'])
        self.assertEqual(floor['prompt_candidate'],old['prompt_candidate'])
        self.assertEqual(floor['vision_case'],old['vision_case'])
        self.assertEqual(floor['guard_options'],old['guard_options'])
        self.assertNotIn('capacity_admission',floor)
        self.assertNotIn('capacity_candidate',floor['guard_options'])
        restored=copy.deepcopy(floor['plans'][0]);index=restored['argv'].index('--image-min-tokens')
        self.assertEqual(restored['argv'][index+1],'1024');del restored['argv'][index:index+2]
        self.assertEqual(restored,old['plans'][0])
        self.assertTrue(floor['visual_resolution_candidate']['native_request_evidence_required'])
        rebar_plan=copy.deepcopy(rebar['plans'][0])
        self.assertEqual(rebar_plan['argv'],expected)
        self.assertEqual(rebar_plan['environment_overrides'],{})
        self.assertEqual(rebar_plan['environment_remove'],[DISABLE_HOST_VISIBLE])
        for key in ('environment_remove','requires_rebar_visible_memory','benchmark_rebar_visible_memory'):
            rebar_plan.pop(key,None)
        for key in ('benchmark_label','purpose','placement_source','environment_overrides'):
            rebar_plan[key]=floor['plans'][0][key]
        self.assertEqual(rebar_plan,floor['plans'][0])
        self.assertTrue(rebar['rebar_memory_candidate']['resource_guards_unchanged'])

    def test_removed_capacity_selector_is_rejected_without_launch(self):
        case=r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_000308_843037_cpu24-noop-code-vision-predeclaration\vision-case-predeclared.json'
        with patch.object(sys,'argv',['screen','--cpu24-v2-capacity18-commit29','--vision-case',case]):
            with self.assertRaises(SystemExit):screen.main()

    def test_matched_rebar_plan_is_two_fresh_ab_ba_pairs_with_only_memory_policy_changed(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu24-min1024-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],['control','rebar','rebar','control'])
        self.assertEqual(manifest['guard_options'],{'action_timeout':180,'extra_startup_reserve':True,
            'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True})
        plans=manifest['plans'];self.assertEqual(len(plans),4)
        control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('requires_rebar_visible_memory',False) for plan in plans],
                         [False,True,True,False])
        for plan in plans[1:]:
            self.assertEqual(plan['argv'],control['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertNotIn('environment_remove',control)
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['benchmark_ubatch'],control['benchmark_ubatch'])
        self.assertEqual(candidate['benchmark_cpu_gate_up_layers'],control['benchmark_cpu_gate_up_layers'])
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_rebar_none_plan_changes_only_reviewed_load_mode_and_memory_policy(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu24-min1024-rebar-none']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['comparison_kind'],'matched_rebar_none_abba')
        self.assertEqual(manifest['matched_arm_order'],['control','rebar_none','rebar_none','control'])
        self.assertEqual(manifest['rebar_memory_candidate']['load_mode'],'none')
        self.assertTrue(manifest['rebar_memory_candidate']['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('requires_rebar_none_load_mode',False) for plan in plans],
                         [False,True,True,False])
        expected=list(control['argv']);index=expected.index('--load-mode')
        self.assertEqual(expected[index+1],'mmap');expected[index+1]='none'
        for plan in plans[1:3]:self.assertEqual(plan['argv'],expected)
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['load_mode_requested'],
                         'none (candidate-only allocated weight buffers; guarded RAM/commit admission)')
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['context_capacity'],control['context_capacity'])
        self.assertEqual(candidate['target_kv'],control['target_kv'])
        self.assertEqual(candidate['draft_kv'],control['draft_kv'])
        self.assertEqual(candidate['benchmark_ubatch'],control['benchmark_ubatch'])
        self.assertEqual(candidate['benchmark_cpu_gate_up_layers'],control['benchmark_cpu_gate_up_layers'])

    def test_matched_cpu25_rebar_none_plan_is_exact_abba_candidate(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu25-min1024-rebar-none']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu25_rebar_none_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu25','rebar_none_cpu25','control'])
        candidate_meta=manifest['rebar_memory_candidate']
        self.assertEqual(candidate_meta['id'],'cpu25-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(candidate_meta['cpu_gate_up_layers'],25)
        self.assertEqual(candidate_meta['load_mode'],'none')
        self.assertTrue(candidate_meta['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('requires_rebar_visible_memory',False) for plan in plans],
                         [False,True,True,False])
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[25]*4)
        control_mode=control['argv'].index('--load-mode')
        self.assertEqual(control['argv'][control_mode+1],'mmap')
        expected=list(control['argv']);expected[control_mode+1]='none'
        for plan in plans[1:3]:self.assertEqual(plan['argv'],expected)
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],candidate_meta['id'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['context_capacity'],control['context_capacity'])
        self.assertEqual(candidate['target_kv'],control['target_kv'])
        self.assertEqual(candidate['draft_kv'],control['draft_kv'])
        self.assertEqual(candidate['benchmark_ubatch'],128)
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu26_plan_uses_measured_gpu_relief_and_exact_abba_labels(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-min1024-rebar-none']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu26_rebar_none_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu26','rebar_none_cpu26','control'])
        candidate_meta=manifest['rebar_memory_candidate']
        self.assertEqual(candidate_meta['id'],'cpu26-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(candidate_meta['cpu_gate_up_layers'],26)
        self.assertEqual(candidate_meta['load_mode'],'none')
        self.assertTrue(candidate_meta['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[26]*4)
        control_mode=control['argv'].index('--load-mode')
        self.assertEqual(control['argv'][control_mode+1],'mmap')
        expected=list(control['argv']);expected[control_mode+1]='none'
        for plan in plans[1:3]:self.assertEqual(plan['argv'],expected)
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],candidate_meta['id'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(candidate['benchmark_ubatch'],128)
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu26_t12_none_load_plan_isolates_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t12-min1024-none-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu26_t12_none_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu26_t12','rebar_none_cpu26_t12','control'])
        metadata=manifest['rebar_memory_candidate']
        self.assertEqual(metadata['id'],'cpu26-t12-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(metadata['cpu_gate_up_layers'],26)
        self.assertEqual(metadata['cpu_threads'],12)
        self.assertEqual(metadata['load_mode'],'none')
        self.assertTrue(metadata['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[26]*4)
        self.assertEqual([plan.get('benchmark_cpu_thread_count') for plan in plans],[12]*4)
        for plan in plans:
            self.assertEqual(plan['argv'][plan['argv'].index('--threads')+1],'12')
            self.assertEqual(plan['argv'][plan['argv'].index('--threads-batch')+1],'12')
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
            self.assertTrue(plan['benchmark_none_load_control'])
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertNotIn('environment_remove',control)
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],metadata['id'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu26_t24_b12_none_load_plan_isolates_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t24-b12-min1024-none-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu26_t24_b12_none_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu26_t24_b12','rebar_none_cpu26_t24_b12','control'])
        metadata=manifest['rebar_memory_candidate']
        self.assertEqual(metadata['id'],'cpu26-t24-b12-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(metadata['cpu_gate_up_layers'],26)
        self.assertEqual(metadata['cpu_threads'],24)
        self.assertEqual(metadata['cpu_batch_threads'],12)
        self.assertEqual(metadata['load_mode'],'none')
        self.assertTrue(metadata['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[26]*4)
        for plan in plans:
            self.assertEqual(plan['argv'][plan['argv'].index('--threads')+1],'24')
            self.assertEqual(plan['argv'][plan['argv'].index('--threads-batch')+1],'12')
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],metadata['id'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu26_t16_b12_none_load_plan_isolates_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu26_t16_b12_none_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu26_t16_b12','rebar_none_cpu26_t16_b12','control'])
        metadata=manifest['rebar_memory_candidate']
        self.assertEqual(metadata['id'],'cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(metadata['cpu_gate_up_layers'],26)
        self.assertEqual(metadata['cpu_threads'],16)
        self.assertEqual(metadata['cpu_batch_threads'],12)
        self.assertEqual(metadata['load_mode'],'none')
        self.assertTrue(metadata['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[26]*4)
        for plan in plans:
            self.assertEqual(plan['argv'][plan['argv'].index('--threads')+1],'16')
            self.assertEqual(plan['argv'][plan['argv'].index('--threads-batch')+1],'12')
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],metadata['id'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu26_t16_b16_none_load_plan_isolates_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b16-min1024-none-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu26_t16_b16_none_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu26_t16_b16','rebar_none_cpu26_t16_b16','control'])
        metadata=manifest['rebar_memory_candidate']
        self.assertEqual(metadata['id'],'cpu26-t16-b16-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(metadata['cpu_gate_up_layers'],26)
        self.assertEqual(metadata['cpu_threads'],16)
        self.assertEqual(metadata['cpu_batch_threads'],16)
        self.assertEqual(metadata['load_mode'],'none')
        self.assertTrue(metadata['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[26]*4)
        for plan in plans:
            self.assertEqual(plan['argv'][plan['argv'].index('--threads')+1],'16')
            self.assertEqual(plan['argv'][plan['argv'].index('--threads-batch')+1],'16')
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],metadata['id'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_matched_cpu27_t16_b16_none_load_plan_isolates_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu27-t16-b16-min1024-none-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu27_t16_b16_none_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
                         ['control','rebar_none_cpu27_t16_b16','rebar_none_cpu27_t16_b16','control'])
        metadata=manifest['rebar_memory_candidate']
        self.assertEqual(metadata['id'],'cpu27-t16-b16-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(metadata['cpu_gate_up_layers'],27)
        self.assertEqual(metadata['cpu_threads'],16)
        self.assertEqual(metadata['cpu_batch_threads'],16)
        self.assertEqual(metadata['load_mode'],'none')
        self.assertTrue(metadata['resource_guards_unchanged'])
        plans=manifest['plans'];control=plans[0];candidate=plans[1]
        self.assertEqual([plan.get('benchmark_cpu_gate_up_layers') for plan in plans],[27]*4)
        expected_override=rf'^blk\.({'|'.join(map(str,range(27)))})\.ffn_(gate|up)_exps\.weight$=CPU'
        for plan in plans:
            self.assertEqual(plan['argv'][plan['argv'].index('--override-tensor')+1],expected_override)
            self.assertEqual(plan['argv'][plan['argv'].index('--threads')+1],'16')
            self.assertEqual(plan['argv'][plan['argv'].index('--threads-batch')+1],'16')
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],metadata['id'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))

    def test_cpu27_mmap_plan_is_matched_rebar_only_and_rejects_thread_drift(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu27-t16-b12-min1024-mmap-rebar']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['comparison_kind'],'matched_cpu27_t16_b12_mmap_rebar_abba')
        self.assertEqual(manifest['matched_arm_order'],
            ['control','rebar_mmap_cpu27_t16_b12','rebar_mmap_cpu27_t16_b12','control'])
        self.assertEqual(manifest['guard_options'],{'action_timeout':180,'extra_startup_reserve':True,
            'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True})
        plans=manifest['plans'];control,candidate=plans[:2]
        for plan in plans:
            for flag,value in (('--threads','16'),('--threads-batch','12'),('--load-mode','mmap')):
                self.assertEqual(plan['argv'][plan['argv'].index(flag)+1],value)
            self.assertEqual(plan['benchmark_cpu_gate_up_layers'],27)
            self.assertEqual(plan['context_capacity'],131072)
            self.assertEqual(plan['target_kv'],'q8_0')
            self.assertEqual(plan['draft_kv'],'q8_0')
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertNotIn('requires_rebar_none_load_mode',candidate)
        self.assertEqual(manifest['rebar_memory_candidate']['cpu_threads'],16)
        self.assertEqual(manifest['rebar_memory_candidate']['cpu_batch_threads'],12)
        self.assertEqual(manifest['rebar_memory_candidate']['load_mode'],'mmap')
        self.assertEqual(manifest['predeclared_request_sha256'],screen.digest(screen.DOMAIN_REQUEST))
        import cybertiel_model
        with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
            cybertiel_model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate)
            wrong['argv'][wrong['argv'].index('--threads-batch')+1]='16'
            with self.assertRaises(screen.guard.GuardError):cybertiel_model.verify_artifact(wrong)

    def test_explicit_owner_ram_floor_is_disclosed_and_does_not_change_runtime_or_commit_guards(self):
        manifests=[]
        for extra in ([],['--physical-ram-floor-gib','4'],['--physical-ram-floor-gib','3']):
            stream=io.StringIO()
            with patch.object(sys,'argv',['screen','--matched-cpu27-t16-b12-min1024-mmap-rebar',*extra]),patch('sys.stdout',stream):
                screen.main()
            manifests.append(json.loads(stream.getvalue()))
        old=manifests[0]
        for new,floor in zip(manifests[1:],(4,3)):
            self.assertEqual(new['plans'],old['plans'])
            self.assertEqual(new['predeclared_request_sha256'],old['predeclared_request_sha256'])
            self.assertEqual(new['guard_options'],dict(old['guard_options'],physical_ram_floor_gib=floor))
            self.assertEqual(new['owner_authorized_policy_change']['physical_ram_early_stop_gib']['now'],floor)
            self.assertFalse(new['rebar_memory_candidate']['resource_guards_unchanged'])
        self.assertNotIn('owner_authorized_policy_change',old)

    def test_mapped_expert_cache_is_private_and_matched_with_fixed_quant_context_mtp(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu27-t16-b12-min1024-mmap-rebar',
                    '--mapped-expert-cache-mib','4096','--physical-ram-floor-gib','3']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue())
        self.assertEqual(manifest['mode'],'plan_only_no_process_started')
        self.assertEqual(manifest['mapped_expert_cache']['budget_mib'],4096)
        control,candidate=manifest['plans'][:2]
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['exe'],candidate['exe'])
        self.assertIn('expert-cache-clang-build',control['exe'])
        for plan in manifest['plans']:
            self.assertEqual(plan['model']['quantization'],'UD-Q4_K_XL')
            self.assertTrue(plan['model']['integrated_mtp'])
            self.assertEqual(plan['context_capacity'],131072)
            self.assertEqual(plan['target_kv'],'q8_0')
            self.assertEqual(plan['draft_kv'],'q8_0')
            self.assertEqual(plan['environment_overrides']['GGML_CPU_EXPERT_RESIDENT_MIB'],'4096')
        import cybertiel_model
        with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
            cybertiel_model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate);wrong['mapped_expert_cache_mib']=2048
            with self.assertRaises(screen.guard.GuardError):cybertiel_model.verify_artifact(wrong)

    def test_native_moe_cache_uses_original_runtime_and_all_projections_with_matched_rebar(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-native-moe-cache-rebar','--physical-ram-floor-gib','3']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue());control,candidate=manifest['plans'][:2]
        self.assertEqual(manifest['matched_arm_order'],['control','rebar_native_moe_cache','rebar_native_moe_cache','control'])
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['exe'],screen.sys.modules['cybertiel_model'].EXE)
        for plan in manifest['plans']:
            args=plan['argv'];self.assertEqual(args.count('--n-cpu-moe'),1)
            self.assertEqual(args[args.index('--n-cpu-moe')+1],'40');self.assertNotIn('--cpu-moe',args)
            self.assertEqual(args[args.index('--moe-cache-mib')+1],'10240')
            self.assertNotIn('--override-tensor',args);self.assertNotIn('--no-op-offload',args)
            self.assertEqual(plan['model']['quantization'],'UD-Q4_K_XL')
            self.assertTrue(plan['model']['integrated_mtp']);self.assertEqual(plan['context_capacity'],131072)
            self.assertEqual(plan['target_kv'],'q8_0');self.assertEqual(plan['draft_kv'],'q8_0')
        import cybertiel_model
        with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
            cybertiel_model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--moe-cache-mib')+1]='11264'
            with self.assertRaises(screen.guard.GuardError):cybertiel_model.verify_artifact(bad)
        smaller=cybertiel_model.native_moe_cache10240_rebar_plan(self.config(),6144)
        self.assertEqual(smaller['benchmark_moe_cache_mib'],6144)
        self.assertEqual(smaller['argv'][smaller['argv'].index('--moe-cache-mib')+1],'6144')
        self.assertEqual(smaller['benchmark_candidate_id'],'native-moe-cache6144-v2-vision-min1024-rebar-v1')
        with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
            cybertiel_model.verify_artifact(smaller)
            smallest=cybertiel_model.native_moe_cache10240_rebar_plan(self.config(),5120)
            self.assertEqual(smallest['benchmark_moe_cache_mib'],5120)
            cybertiel_model.verify_artifact(smallest)

    def test_expert_streaming_retains_original_compute_libraries_and_exact_large_prefill(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-native-moe-cache-rebar','--native-moe-cache-mib','5120',
                    '--expert-stream-upload','--physical-ram-floor-gib','3']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue());self.assertEqual(manifest['order'],[2048]*4)
        control,candidate=manifest['plans'][:2]
        self.assertEqual(control['argv'],candidate['argv']);self.assertEqual(control['exe'],candidate['exe'])
        self.assertEqual(manifest['expert_stream_upload']['prefill_ubatch'],2048)
        self.assertTrue(manifest['expert_stream_upload']['native_trace_required'])
        import cybertiel_model
        original=json.loads(cybertiel_model.RUNTIME_MANIFEST.read_text())
        built=json.loads((cybertiel_model.EXPERT_STREAM_ROOT/'build-receipt.json').read_text())
        hashes={v['name']:v['sha256'] for v in built['files']}
        for value in original['files']:
            if value['name']!='llama.dll':self.assertEqual(hashes[value['name']],value['sha256'])
        with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
            cybertiel_model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--ubatch-size')+1]='1024'
            with self.assertRaises(screen.guard.GuardError):cybertiel_model.verify_artifact(bad)

    def test_pageable_cpu256_is_matched_allocated_not_disk_streamed_and_preserves_guards(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                    '--pageable-cpu-ubatch256']),patch('sys.stdout',stream):
            screen.main()
        manifest=json.loads(stream.getvalue());self.assertEqual(manifest['order'],[256]*4)
        self.assertEqual(manifest['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        self.assertFalse(manifest['pageable_cpu_workspace']['disk_expert_streaming'])
        import cybertiel_model as model
        control,candidate=manifest['plans'][:2]
        self.assertEqual(control['argv'],candidate['argv'])
        self.assertEqual(control['exe'],str(model.EXPERT_STREAM_ROOT/'runtime/llama-server.exe'))
        for plan in manifest['plans']:
            self.assertEqual(plan['model']['quantization'],'UD-Q4_K_XL')
            self.assertTrue(plan['model']['integrated_mtp']);self.assertEqual(plan['context_capacity'],131072)
            self.assertEqual((plan['target_kv'],plan['draft_kv']),('q8_0','q8_0'))
            self.assertEqual(plan['argv'][plan['argv'].index('--load-mode')+1],'none')
            self.assertNotIn('--moe-cache-mib',plan['argv'])
            self.assertTrue(plan['requires_pageable_cpu_workspace'])
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(control));model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--threads')+1]='24'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)
        with patch.object(screen,'matched_arm_error',return_value=None):
            record={'arm':'rebar','requires_pageable_cpu_workspace':True}
            self.assertIn('workspace evidence missing',screen.matched_rebar_arm_error(record,'id','hash'))
            record['pageable_cpu_workspace_evidence']=True
            self.assertIsNone(screen.matched_rebar_arm_error(record,'id','hash'))

    def test_decode_mtp6_uses_winning_rebar_control_and_only_changes_draft_depth_and_one_layer(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--decode-mtp6']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());a,b=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['control','mtp6','mtp6','control'])
        self.assertEqual(m['order'],[256]*4)
        self.assertIn('prefill deferred',m['optimization_phase'])
        self.assertEqual(a['environment_overrides'],b['environment_overrides'])
        self.assertTrue(a['requires_rebar_visible_memory']);self.assertTrue(b['requires_rebar_visible_memory'])
        restored=list(b['argv'])
        for flag in ('--spec-draft-n-max','--override-tensor'):
            restored[restored.index(flag)+1]=a['argv'][a['argv'].index(flag)+1]
        self.assertEqual(restored,a['argv'])
        self.assertEqual(b['argv'][b['argv'].index('--spec-draft-n-max')+1],'6')
        self.assertEqual(b['benchmark_cpu_gate_up_layers'],27)
        self.assertEqual(b['model'],a['model']);self.assertEqual(b['verified_head'],a['verified_head'])
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(a));model.verify_artifact(copy.deepcopy(b))
            bad=copy.deepcopy(b);bad['argv'][bad['argv'].index('--spec-draft-n-max')+1]='8'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)

    def test_decode_full17_reduces_handoffs_without_changing_mtp_quant_or_caches(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--decode-full17']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());a,b=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['control','full17','full17','control'])
        self.assertEqual(a['environment_overrides'],b['environment_overrides'])
        restored=list(b['argv']);restored[restored.index('--override-tensor')+1]=a['argv'][a['argv'].index('--override-tensor')+1]
        self.assertEqual(restored,a['argv'])
        self.assertEqual(b['argv'][b['argv'].index('--override-tensor')+1],
            rf'^blk\.({'|'.join(map(str,range(17)))})\.ffn_(gate|up|down)_exps\.weight$=CPU')
        self.assertEqual(b['model'],a['model']);self.assertEqual(b['verified_head'],a['verified_head'])
        self.assertEqual((b['target_kv'],b['draft_kv'],b['context_capacity']),('q8_0','q8_0',131072))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(b))
            bad=copy.deepcopy(b);bad['argv'][bad['argv'].index('--spec-draft-n-max')+1]='6'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)

    def test_decode_mtp2_is_candidate_first_with_one_argument_change_and_fixed_quality_contract(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--decode-mtp2']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['mtp2','control','control','mtp2'])
        self.assertEqual(m['initial_candidate_floor_tps'],58.8)
        restored=list(candidate['argv']);restored[restored.index('--spec-draft-n-max')+1]='3'
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--spec-draft-n-max')+1]='1'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)

    def test_decode_mtp2_threads24_keeps_prefill_pool_and_protected_model_settings(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--decode-mtp2-threads24']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['mtp2_threads24','control','control','mtp2_threads24'])
        restored=list(candidate['argv'])
        for flag in ('--threads','--spec-draft-n-max'):
            restored[restored.index(flag)+1]=control['argv'][control['argv'].index(flag)+1]
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['argv'][candidate['argv'].index('--threads')+1],'24')
        self.assertEqual(candidate['argv'][candidate['argv'].index('--threads-batch')+1],'12')
        self.assertEqual(candidate['model'],control['model'])
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--threads-batch')+1]='24'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)

    def test_decode_confidence_only_changes_draft_cutoff_not_target_sampler(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--decode-pmin50']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['pmin50','control','control','pmin50'])
        restored=list(candidate['argv']);restored[restored.index('--spec-draft-p-min')+1]='0.0'
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(m['predeclared_request_sha256'],'454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab')
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index('--spec-draft-p-min')+1]='0.75'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)

    def test_prefill384_changes_only_target_microbatch_and_preserves_winner_guards(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--prefill-ubatch384']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['mode'],'plan_only_no_process_started')
        self.assertEqual(m['order'],[384,256,256,384])
        self.assertEqual(m['matched_arm_order'],['prefill384','control','control','prefill384'])
        self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        self.assertAlmostEqual(m['initial_candidate_prefill_floor_tps'],420.4652597315343)
        restored=list(candidate['argv']);restored[restored.index('--ubatch-size')+1]='256'
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model']);self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
        self.assertTrue(control['requires_rebar_visible_memory'])
        self.assertEqual((candidate['context_capacity'],candidate['target_kv'],candidate['draft_kv']),(131072,'q8_0','q8_0'))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate));model.verify_artifact(copy.deepcopy(control))
            for flag,value in (('--ubatch-size','512'),('--ctx-size','65536'),
                               ('--cache-type-k','q4_0'),('--spec-draft-n-max','2')):
                bad=copy.deepcopy(candidate);bad['argv'][bad['argv'].index(flag)+1]=value
                with self.subTest(flag=flag),self.assertRaises(screen.guard.GuardError):model.verify_artifact(bad)
            missing=copy.deepcopy(candidate);missing.pop('benchmark_prefill_ubatch384')
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(missing)

    def test_prefill384_filters_weak_pilots_and_fresh_pair_decode_regression(self):
        def arm(label,prefill,decode):
            return {'arm':label,'measurements':[{'timings':{'prompt_n':8000,'prompt_ms':8000/prefill*1000,
                'predicted_n':100,'predicted_ms':100/decode*1000}}]}
        self.assertIn('Prefill below',screen.prefill384_rejection([arm('prefill384',415,57)]))
        self.assertIn('Decode below',screen.prefill384_rejection([arm('prefill384',450,55)]))
        self.assertIsNone(screen.prefill384_rejection([arm('prefill384',450,57)]))
        self.assertIn('prefill gain',screen.prefill384_rejection([arm('prefill384',450,57),arm('control',440,56)]))
        self.assertIn('decode regression',screen.prefill384_rejection([arm('prefill384',450,57),arm('control',400,58)]))
        self.assertIsNone(screen.prefill384_rejection([arm('prefill384',450,57),arm('control',400,56)]))
        self.assertIsNone(screen.prefill384_rejection([arm('prefill512',450,57),arm('control',400,56)],'prefill512'))

    def test_prefill512_is_a_distinct_single_microbatch_change_not_an_unchecked384_override(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--prefill-ubatch512']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['order'],[512,256,256,512])
        self.assertEqual(m['matched_arm_order'],['prefill512','control','control','prefill512'])
        self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        restored=list(candidate['argv']);restored[restored.index('--ubatch-size')+1]='256'
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
        self.assertEqual((candidate['context_capacity'],candidate['target_kv'],candidate['draft_kv']),(131072,'q8_0','q8_0'))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate);wrong['argv'][wrong['argv'].index('--ubatch-size')+1]='384'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)
            wrong=copy.deepcopy(candidate);wrong['benchmark_prefill_ubatch384']=True
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)

    def test_prefill_aligned384_changes_only_batch_alignment_and_retains384_workspace(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--prefill-aligned384']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['order'],[384,256,256,384])
        self.assertEqual(m['matched_arm_order'],['prefill_aligned384','control','control','prefill_aligned384'])
        self.assertEqual(candidate['argv'][candidate['argv'].index('--batch-size')+1],'768')
        self.assertEqual(candidate['argv'][candidate['argv'].index('--ubatch-size')+1],'384')
        restored=list(candidate['argv'])
        for flag in ('--batch-size','--ubatch-size'):
            restored[restored.index(flag)+1]=control['argv'][control['argv'].index(flag)+1]
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
        self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate);wrong['argv'][wrong['argv'].index('--batch-size')+1]='512'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)

    def test_u512_gpu_placement_uses_latest_winner_and_only_changes_reviewed_expert_layers(self):
        import cybertiel_model as model
        for n in (20,21,22):
            stream=io.StringIO()
            with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                    '--pageable-cpu-ubatch256','--u512-cpu-layers',str(n)]),patch('sys.stdout',stream):screen.main()
            m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
            key=f'u512_cpu{n}'
            self.assertEqual(m['order'],[512]*4)
            self.assertEqual(m['matched_arm_order'],[key,'control','control',key])
            self.assertEqual(m['objective_decode_tps'],70)
            self.assertEqual(control['benchmark_candidate_id'],'cpu26-t16-b12-pageable-u512-rebar-mtp3-v1')
            self.assertAlmostEqual(m['initial_candidate_decode_floor_tps'],62.8376694465492)
            self.assertAlmostEqual(m['initial_candidate_prefill_floor_tps'],542.5652201459334)
            self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
                require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
            restored=list(candidate['argv']);index=restored.index('--override-tensor')+1
            restored[index]=control['argv'][index]
            self.assertEqual(restored,control['argv'])
            self.assertEqual(candidate['benchmark_cpu_gate_up_layers'],n)
            self.assertEqual(candidate['model'],control['model']);self.assertEqual(candidate['verified_head'],control['verified_head'])
            self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
            self.assertEqual((candidate['context_capacity'],candidate['target_kv'],candidate['draft_kv']),(131072,'q8_0','q8_0'))
            pattern=candidate['argv'][index].removesuffix('=CPU')
            for layer in range(41):
                self.assertEqual(bool(re.fullmatch(pattern,f'blk.{layer}.ffn_gate_exps.weight')),layer<n)
                self.assertFalse(bool(re.fullmatch(pattern,f'blk.{layer}.ffn_down_exps.weight')))
            with patch.object(model,'verify_rebar_memory_capability',return_value={}):
                model.verify_artifact(copy.deepcopy(candidate))
                wrong=copy.deepcopy(candidate);wrong['argv'][wrong['argv'].index('--ubatch-size')+1]='256'
                with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)
                wrong=copy.deepcopy(candidate);wrong.pop('benchmark_u512_cpu_layers')
                with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)

    def test_u512_filters_require_decode_gain_without_sacrificing_prefill(self):
        def arm(label,decode,prefill):
            return {'arm':label,'measurements':[{'timings':{'predicted_n':100,'predicted_ms':100/decode*1000,
                'prompt_n':8000,'prompt_ms':8000/prefill*1000}}]}
        key='u512_cpu20'
        self.assertIn('Decode below',screen.u512_speed_rejection([arm(key,62,600)],key))
        self.assertIn('Prefill below',screen.u512_speed_rejection([arm(key,70,530)],key))
        self.assertIsNone(screen.u512_speed_rejection([arm(key,70,600)],key))
        self.assertIn('decode gain',screen.u512_speed_rejection([arm(key,70,600),arm('control',68,580)],key))
        self.assertIn('prefill regression',screen.u512_speed_rejection([arm(key,70,600),arm('control',60,650)],key))
        self.assertIsNone(screen.u512_speed_rejection([arm(key,70,600),arm('control',60,580)],key))

    def test_u512_cpu20_mtp2_is_distinct_and_keeps_real_mtp_and_protected_capabilities(self):
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--u512-cpu-layers','20','--u512-mtp','2']),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['u512_cpu20_mtp2','control','control','u512_cpu20_mtp2'])
        self.assertEqual(candidate['argv'][candidate['argv'].index('--spec-type')+1],'draft-mtp')
        self.assertEqual(candidate['argv'][candidate['argv'].index('--spec-draft-n-max')+1],'2')
        restored=list(candidate['argv'])
        for flag in ('--override-tensor','--spec-draft-n-max'):
            restored[restored.index(flag)+1]=control['argv'][control['argv'].index(flag)+1]
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model']);self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual((candidate['context_capacity'],candidate['target_kv'],candidate['draft_kv']),(131072,'q8_0','q8_0'))
        self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate);wrong['argv'][wrong['argv'].index('--spec-draft-n-max')+1]='1'
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)

    def test_u512_cpu17_cpuvision_requires_same_bf16_image_case_and_real_vision_gate(self):
        case=r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_000308_843037_cpu24-noop-code-vision-predeclaration\vision-case-predeclared.json'
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--u512-cpu-layers','17','--u512-vision-cpu',
                '--vision-case',case]),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['u512_cpu17_cpuvision','control','control','u512_cpu17_cpuvision'])
        self.assertTrue(m['cpu_vision_tradeoff']['owner_approved'])
        self.assertEqual(m['task_order'],['frozen_code','predeclared_menu_hud'])
        self.assertEqual(m['visual_resolution_candidate']['minimum_actual_image_tokens'],1024)
        self.assertEqual(candidate['argv'][candidate['argv'].index('--mmproj')+1],control['argv'][control['argv'].index('--mmproj')+1])
        restored=list(candidate['argv']);restored.remove('--no-mmproj-offload')
        restored[restored.index('--override-tensor')+1]=control['argv'][control['argv'].index('--override-tensor')+1]
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model']);self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual((candidate['context_capacity'],candidate['target_kv'],candidate['draft_kv']),(131072,'q8_0','q8_0'))
        self.assertEqual(m['guard_options'],dict(action_timeout=180,extra_startup_reserve=True,
            require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True))
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):
            model.verify_artifact(copy.deepcopy(candidate))
            wrong=copy.deepcopy(candidate);wrong['argv'].remove('--no-mmproj-offload')
            with self.assertRaises(screen.guard.GuardError):model.verify_artifact(wrong)
        with patch.object(screen,'matched_arm_error',return_value=None):
            record={'arm':'u512_cpu17_cpuvision','requires_code_and_vision':True,'required_vision_backend':'CPU'}
            self.assertIn('real-image',screen.matched_rebar_arm_error(record,'id','hash','u512_cpu17_cpuvision'))
            record['code_and_vision_passed']=True
            self.assertIn('vision backend',screen.matched_rebar_arm_error(record,'id','hash','u512_cpu17_cpuvision'))
            record['vision_backend_evidence']='CPU'
            self.assertIsNone(screen.matched_rebar_arm_error(record,'id','hash','u512_cpu17_cpuvision'))

    def test_u512_cpu16_cpuvision_has_exact_extra_gpu_layer_and_no_other_change(self):
        case=r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_000308_843037_cpu24-noop-code-vision-predeclaration\vision-case-predeclared.json'
        stream=io.StringIO()
        with patch.object(sys,'argv',['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                '--pageable-cpu-ubatch256','--u512-cpu-layers','16','--u512-vision-cpu',
                '--vision-case',case]),patch('sys.stdout',stream):screen.main()
        m=json.loads(stream.getvalue());candidate,control=m['plans'][:2]
        self.assertEqual(m['matched_arm_order'],['u512_cpu16_cpuvision','control','control','u512_cpu16_cpuvision'])
        self.assertEqual(candidate['benchmark_cpu_gate_up_layers'],16)
        restored=list(candidate['argv']);restored.remove('--no-mmproj-offload')
        restored[restored.index('--override-tensor')+1]=control['argv'][control['argv'].index('--override-tensor')+1]
        self.assertEqual(restored,control['argv'])
        self.assertEqual(candidate['model'],control['model']);self.assertEqual(candidate['verified_head'],control['verified_head'])
        import cybertiel_model as model
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):model.verify_artifact(copy.deepcopy(candidate))
        mtp2=model.with_u512_cpu_layers(control,16,mtp=2,vision_cpu=True)
        restored=list(mtp2['argv']);restored[restored.index('--spec-draft-n-max')+1]='3'
        self.assertEqual(restored,candidate['argv'])
        self.assertEqual((mtp2['context_capacity'],mtp2['target_kv'],mtp2['draft_kv']),(131072,'q8_0','q8_0'))
        with patch.object(model,'verify_rebar_memory_capability',return_value={}):model.verify_artifact(copy.deepcopy(mtp2))


    def test_matched_rebar_summary_requires_all_correct_abba_pairs_and_reports_prefill(self):
        from cybertiel_domain_candidate import CANDIDATE_ID, CANDIDATE_PROMPT_SHA256
        def row(identifier,decode,prefill):
            return {'request_id':identifier,'correct':True,'ordered_retrieval_correct':True,
                'oracle':{'exit':0},'finish':'stop','prompt_sha256':CANDIDATE_PROMPT_SHA256,
                'prompt_candidate':CANDIDATE_ID,'registry_records':186,'wall_seconds':10,
                'ttft_seconds':1,'tokenized_prompt_tokens':8000,
                'usage':{'prompt_tokens':8000,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':0}},
                'timings':{'cache_n':0,'prompt_n':8000,'prompt_ms':8000/prefill*1000,
                    'predicted_n':100,'predicted_ms':100/decode*1000}}
        arms=[]
        for position,arm,rate,prefill in ((1,'control',50,250),(2,'rebar',55,260),
                                          (3,'rebar',56,270),(4,'control',51,255)):
            arms.append({'position':position,'arm':arm,'status':'bounded_inference_completed',
                'retired':True,'telemetry_worker_retired':True,'action_worker_retired':True,
                'request_matches_predeclaration':True,'measurements':[row(str(position),rate,prefill)]})
        with tempfile.TemporaryDirectory(dir=r'D:\Codex\strata\state\tmp') as directory:
            summary=screen.write_matched_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},arms)
            self.assertTrue(summary['matched_screen_complete'])
            self.assertTrue(summary['comparisons']['joint_speed_screen_met'])
            self.assertGreater(summary['comparisons']['pooled_prefill_gain'],0)
            self.assertIsNone(summary['comparisons']['correct_code_tps'])
            broken=copy.deepcopy(arms);broken[2]['arm']='control'
            failed=screen.write_matched_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},broken)
            self.assertFalse(failed['matched_screen_complete'])
            none_arms=copy.deepcopy(arms)
            for item in none_arms:
                if item['arm']=='rebar':item['arm']='rebar_none'
            none_summary=screen.write_matched_rebar_none_summary(Path(directory),
                {'installed_files_unchanged':True},none_arms)
            self.assertTrue(none_summary['matched_screen_complete'])
            self.assertTrue(none_summary['comparisons']['joint_speed_screen_met'])
            cpu25_arms=copy.deepcopy(arms)
            for item in cpu25_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu25'
            cpu25_summary=screen.write_matched_cpu25_rebar_none_summary(Path(directory),
                {'installed_files_unchanged':True},cpu25_arms)
            self.assertTrue(cpu25_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu25',cpu25_summary['comparisons']['pooled'])
            cpu26_arms=copy.deepcopy(arms)
            for item in cpu26_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu26'
            cpu26_summary=screen.write_matched_cpu26_rebar_none_summary(Path(directory),
                {'installed_files_unchanged':True},cpu26_arms)
            self.assertTrue(cpu26_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu26',cpu26_summary['comparisons']['pooled'])
            cpu26_t12_arms=copy.deepcopy(arms)
            for item in cpu26_t12_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu26_t12'
            cpu26_t12_summary=screen.write_matched_cpu26_t12_none_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},cpu26_t12_arms)
            self.assertTrue(cpu26_t12_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu26_t12',cpu26_t12_summary['comparisons']['pooled'])
            cpu26_t24_b12_arms=copy.deepcopy(arms)
            for item in cpu26_t24_b12_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu26_t24_b12'
            cpu26_t24_b12_summary=screen.write_matched_cpu26_t24_b12_none_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},cpu26_t24_b12_arms)
            self.assertTrue(cpu26_t24_b12_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu26_t24_b12',cpu26_t24_b12_summary['comparisons']['pooled'])
            cpu26_t16_b12_arms=copy.deepcopy(arms)
            for item in cpu26_t16_b12_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu26_t16_b12'
            cpu26_t16_b12_summary=screen.write_matched_cpu26_t16_b12_none_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},cpu26_t16_b12_arms)
            self.assertTrue(cpu26_t16_b12_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu26_t16_b12',cpu26_t16_b12_summary['comparisons']['pooled'])
            cpu26_t16_b16_arms=copy.deepcopy(arms)
            for item in cpu26_t16_b16_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu26_t16_b16'
            cpu26_t16_b16_summary=screen.write_matched_cpu26_t16_b16_none_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},cpu26_t16_b16_arms)
            self.assertTrue(cpu26_t16_b16_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu26_t16_b16',cpu26_t16_b16_summary['comparisons']['pooled'])
            cpu27_t16_b16_arms=copy.deepcopy(arms)
            for item in cpu27_t16_b16_arms:
                if item['arm']=='rebar':item['arm']='rebar_none_cpu27_t16_b16'
            cpu27_t16_b16_summary=screen.write_matched_cpu27_t16_b16_none_rebar_summary(Path(directory),
                {'installed_files_unchanged':True},cpu27_t16_b16_arms)
            self.assertTrue(cpu27_t16_b16_summary['matched_screen_complete'])
            self.assertIn('rebar_none_cpu27_t16_b16',cpu27_t16_b16_summary['comparisons']['pooled'])
            mmap_arms=copy.deepcopy(arms)
            for item in mmap_arms:
                if item['arm']=='rebar':item['arm']='rebar_mmap_cpu27_t16_b12'
            mmap_summary=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_cpu27_t16_b12_mmap_rebar_abba','installed_files_unchanged':True},mmap_arms)
            self.assertTrue(mmap_summary['matched_screen_complete'])
            self.assertTrue(mmap_summary['comparisons']['joint_speed_screen_met'])
            stopped=copy.deepcopy(mmap_arms);stopped[3].update(status='stopped',reason='sustained shared GPU growth')
            stopped_summary=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_cpu27_t16_b12_mmap_rebar_abba','installed_files_unchanged':True},stopped)
            self.assertFalse(stopped_summary['matched_screen_complete'])
            self.assertIsNone(stopped_summary['comparisons'])
            native_arms=copy.deepcopy(arms)
            for item in native_arms:
                if item['arm']=='rebar':item['arm']='rebar_native_moe_cache'
            native_summary=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_native_moe_cache_rebar_abba','installed_files_unchanged':True},native_arms)
            self.assertTrue(native_summary['matched_screen_complete'])
            self.assertTrue(native_summary['comparisons']['joint_speed_screen_met'])
            native_arms[0]['requires_expert_stream_upload']=True
            missing=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_native_moe_cache_rebar_abba','installed_files_unchanged':True},native_arms)
            self.assertFalse(missing['matched_screen_complete'])
            native_arms[0]['expert_stream_upload_evidence']=True
            present=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_native_moe_cache_rebar_abba','installed_files_unchanged':True},native_arms)
            self.assertTrue(present['matched_screen_complete'])
            baab=copy.deepcopy([arms[1],arms[0],arms[3],arms[2]])
            for position,item in enumerate(baab,1):
                item['position']=position
                if item['arm']=='rebar':item['arm']='mtp2'
            backwards=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_pageable_mtp2_baab','installed_files_unchanged':True},baab)
            self.assertTrue(backwards['matched_screen_complete'])
            self.assertTrue(backwards['comparisons']['decode_phase_screen_met'])
            self.assertAlmostEqual(backwards['comparisons']['pooled_decode_gain'],summary['comparisons']['pooled_decode_gain'])
            pilot=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_pageable_mtp2_baab','installed_files_unchanged':True},baab[:1])
            self.assertIsNone(pilot['comparisons']);self.assertEqual(pilot['not_attempted_positions'],[2,3,4])
            prefill_arms=copy.deepcopy(baab)
            for item in prefill_arms:
                is_candidate=item['arm']=='mtp2'
                item['arm']='prefill384' if is_candidate else 'control'
                item['required_target_ubatch']=384 if is_candidate else 256
                item['target_ubatch_evidence']=item['required_target_ubatch']
                if is_candidate:item['measurements'][0]['timings']['prompt_ms']/=1.1
            phase={'comparison_kind':'matched_pageable_prefill384_baab','installed_files_unchanged':True}
            good=screen.write_summary(Path(directory),phase,prefill_arms)
            self.assertTrue(good['comparisons']['prefill_phase_screen_met'])
            full512=copy.deepcopy(prefill_arms)
            for item in full512:
                if item['arm']=='prefill384':
                    item.update(arm='prefill512',required_target_ubatch=512,target_ubatch_evidence=512)
            full512_result=screen.write_summary(Path(directory),
                {'comparison_kind':'matched_pageable_prefill512_baab','installed_files_unchanged':True},full512)
            self.assertTrue(full512_result['comparisons']['prefill_phase_screen_met'])
            aligned=copy.deepcopy(prefill_arms)
            for item in aligned:
                is_candidate=item['arm']=='prefill384'
                if is_candidate:item['arm']='prefill_aligned384'
                item['required_target_batch']=768 if is_candidate else 512
                item['target_batch_evidence']=item['required_target_batch']
            aligned_phase={'comparison_kind':'matched_pageable_prefill_aligned384_baab','installed_files_unchanged':True}
            self.assertTrue(screen.write_summary(Path(directory),aligned_phase,aligned)['comparisons']['prefill_phase_screen_met'])
            aligned[0]['target_batch_evidence']=512
            self.assertFalse(screen.write_summary(Path(directory),aligned_phase,aligned)['matched_screen_complete'])
            u512=copy.deepcopy(prefill_arms)
            for item in u512:
                item.update(required_target_batch=512,target_batch_evidence=512,
                    required_target_ubatch=512,target_ubatch_evidence=512)
                if item['arm']=='prefill384':
                    item['arm']='u512_cpu20'
                    item['measurements'][0]['timings']['predicted_ms']=100/72*1000
            phase512={'comparison_kind':'matched_u512_cpu20_baab','installed_files_unchanged':True}
            faster=screen.write_summary(Path(directory),phase512,u512)
            self.assertTrue(faster['comparisons']['u512_speed_screen_met'])
            self.assertTrue(faster['comparisons']['target_70tps_met'])
            mtp2=copy.deepcopy(u512)
            for item in mtp2:
                if item['arm']=='u512_cpu20':item['arm']='u512_cpu20_mtp2'
            self.assertTrue(screen.write_summary(Path(directory),
                {'comparison_kind':'matched_u512_cpu20_mtp2_baab','installed_files_unchanged':True},mtp2)['comparisons']['target_70tps_met'])
            for item in u512:
                if item['arm']=='u512_cpu20':item['measurements'][0]['timings']['prompt_ms']=8000/200*1000
            self.assertFalse(screen.write_summary(Path(directory),phase512,u512)['comparisons']['target_70tps_met'])
            no_decode=copy.deepcopy(prefill_arms)
            for item in no_decode:
                if item['arm']=='prefill384':item['measurements'][0]['timings']['predicted_ms']=100/49*1000
            self.assertFalse(screen.write_summary(Path(directory),phase,no_decode)['comparisons']['prefill_phase_screen_met'])
            prefill_arms[0]['target_ubatch_evidence']=256
            missing=screen.write_summary(Path(directory),phase,prefill_arms)
            self.assertFalse(missing['matched_screen_complete']);self.assertIsNone(missing['comparisons'])

    def test_only_physical_ubatch_and_private_port_change(self):
        cfg = self.config(); before = copy.deepcopy(cfg)
        baseline = runtime_plan(cfg, NATIVE, 19082)
        for ubatch in (64, 128, 256):
            with self.subTest(ubatch=ubatch):
                plan = ubatch_benchmark_plan(cfg, ubatch)
                expected = list(baseline['argv'])
                expected[expected.index('--ubatch-size') + 1] = str(ubatch)
                expected[expected.index('--port') + 1] = str(screen.guard.PORT)
                self.assertEqual(plan['argv'], expected)
                self.assertEqual(plan['model'], baseline['model'])
                self.assertEqual(plan['verified_head'], baseline['verified_head'])
                self.assertEqual(plan['environment_overrides'], baseline['environment_overrides'])
                self.assertFalse(plan['text_only'])
        self.assertEqual(cfg, before)

    def test_candidate_does_not_relax_pinned_control_validation(self):
        cfg = self.config()
        for ubatch in (True, 32, 192, 512, '64'):
            with self.subTest(ubatch=ubatch), self.assertRaises(screen.guard.GuardError):
                ubatch_benchmark_plan(cfg, ubatch)
        for flag, value in (('--ctx-size', '65536'), ('--cache-type-k', 'q4_0'), ('--threads', '12')):
            wrong = copy.deepcopy(cfg); wrong['args'][wrong['args'].index(flag) + 1] = value
            with self.subTest(flag=flag), self.assertRaises(screen.guard.GuardError):
                ubatch_benchmark_plan(wrong, 64)
        missing = copy.deepcopy(cfg); i = missing['args'].index('--mmproj'); del missing['args'][i:i+2]
        with self.assertRaises(screen.guard.GuardError): ubatch_benchmark_plan(missing, 256)

    def test_gate_up23_moves_only_layer22_gate_up_without_combining_ubatch_changes(self):
        cfg = self.config(); before = copy.deepcopy(cfg)
        control = ubatch_benchmark_plan(cfg, 128)
        candidate = gate_up23_benchmark_plan(cfg)
        index = control['argv'].index('--override-tensor') + 1
        self.assertEqual([i for i, pair in enumerate(zip(control['argv'], candidate['argv'])) if pair[0] != pair[1]], [index])
        pattern = candidate['argv'][index].removesuffix('=CPU')
        old = control['argv'][index].removesuffix('=CPU')
        moved = []
        for layer in range(40):
            for projection in ('gate', 'up', 'down'):
                name = f'blk.{layer}.ffn_{projection}_exps.weight'
                if bool(re.fullmatch(pattern, name)) != bool(re.fullmatch(old, name)): moved.append(name)
        self.assertEqual(moved, ['blk.22.ffn_gate_exps.weight', 'blk.22.ffn_up_exps.weight'])
        self.assertEqual(candidate['benchmark_ubatch'], 128)
        self.assertEqual(candidate['model'], control['model'])
        self.assertEqual(cfg, before)
        wrong = copy.deepcopy(cfg); wrong['args'][wrong['args'].index('--ubatch-size') + 1] = '64'
        with self.assertRaises(screen.guard.GuardError): gate_up23_benchmark_plan(wrong)

    def test_failure_is_retained_without_speedup_and_unknown_retirement_stops(self):
        report = {'status': 'stopped', 'reason': 'dedicated GPU headroom early-stop limit',
                  'spawn_attempted': True, 'retired': True, 'telemetry_worker_retired': True}
        self.assertTrue(screen.can_continue(report))
        for change in ({'retired': False}, {'reason': 'New native error'},
                       {'telemetry_worker_retired': False}, {'action_worker_retired': False}):
            self.assertFalse(screen.can_continue({**report, **change}))
        with tempfile.TemporaryDirectory(dir=r'D:\Codex\strata\state\tmp') as directory:
            arm = {'ubatch': 128, **report, 'measurements': []}
            summary = screen.write_summary(Path(directory), {'order': list(screen.ORDER)}, [arm])
            saved = json.loads((Path(directory) / 'summary.json').read_text())
            self.assertEqual(saved, summary)
            self.assertEqual(saved['arms'][0]['reason'], report['reason'])
            self.assertFalse(saved['matched_screen_complete'])
            self.assertFalse(saved['eligible_for_promotion'])
            self.assertEqual(saved['comparisons'], [])
            self.assertEqual(saved['not_attempted'], [64, 256])

    def test_no_op_offload_is_one_flag_on_pinned_cpu22_ubatch128_only(self):
        cfg = self.config(); before = copy.deepcopy(cfg)
        control = ubatch_benchmark_plan(cfg, 128)
        candidate = no_op_offload_benchmark_plan(cfg)
        argv = list(candidate['argv'])
        self.assertEqual(argv.count('--no-op-offload'), 1)
        argv.remove('--no-op-offload')
        self.assertEqual(argv, control['argv'])
        self.assertEqual(candidate['model'], control['model'])
        self.assertEqual(candidate['verified_head'], control['verified_head'])
        self.assertEqual(candidate['environment_overrides'], control['environment_overrides'])
        self.assertEqual(candidate['benchmark_ubatch'], 128)
        self.assertIs(candidate['benchmark_op_offload'], False)
        self.assertEqual(cfg, before)
        for flag, value in (('--ubatch-size', '64'), ('--override-tensor', 'all=CPU')):
            wrong = copy.deepcopy(cfg); wrong['args'][wrong['args'].index(flag) + 1] = value
            with self.subTest(flag=flag), self.assertRaises(screen.guard.GuardError):
                no_op_offload_benchmark_plan(wrong)

    def test_contract_scope_rejects_other_workloads_before_network_access(self):
        from cybertiel_contract_candidate import CANDIDATE_ID
        args = dict(output=Mock(),model=NATIVE,repeats=1,occupied=8192,task='code-explicit',
                    mode='coding-thinking',port=screen.guard.PORT,prompt_candidate=CANDIDATE_ID)
        for change in ({'model':'foreign'}, {'occupied':32768}, {'repeats':2},
                       {'mode':'greedy'}, {'port':19082}, {'prompt_candidate':'unreviewed'}):
            with self.subTest(change=change), patch('http.client.HTTPConnection') as network:
                with self.assertRaisesRegex(RuntimeError,'restricted'):
                    screen.perform(**{**args,**change})
                network.assert_not_called()
        import cybertiel_domain_candidate as domain
        with patch('http.client.HTTPConnection') as network:
            with self.assertRaisesRegex(RuntimeError,'exact predeclared request'):
                screen.perform(**{**args,'prompt_candidate':domain.CANDIDATE_ID})
            network.assert_not_called()

    def test_cpu24_noop_changes_only_reviewed_gate_up_placement(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        control=no_op_offload_benchmark_plan(cfg)
        candidate=gate_up24_noop_benchmark_plan(cfg)
        index=control['argv'].index('--override-tensor')+1
        self.assertEqual([i for i,pair in enumerate(zip(control['argv'],candidate['argv'])) if pair[0]!=pair[1]],[index])
        previous=gate_up23_benchmark_plan(cfg)['argv']
        old=previous[previous.index('--override-tensor')+1].removesuffix('=CPU')
        new=candidate['argv'][index].removesuffix('=CPU')
        moved=[]
        for layer in range(40):
            for projection in ('gate','up','down'):
                name=f'blk.{layer}.ffn_{projection}_exps.weight'
                if bool(re.fullmatch(old,name))!=bool(re.fullmatch(new,name)):moved.append(name)
        self.assertEqual(moved,['blk.23.ffn_gate_exps.weight','blk.23.ffn_up_exps.weight'])
        self.assertEqual(candidate['argv'].count('--no-op-offload'),1)
        self.assertEqual(candidate['benchmark_ubatch'],128)
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['environment_overrides'],control['environment_overrides'])
        self.assertEqual(cfg,before)
        wrong=copy.deepcopy(cfg);wrong['args'][wrong['args'].index('--ubatch-size')+1]='64'
        with self.assertRaises(screen.guard.GuardError):gate_up24_noop_benchmark_plan(wrong)

    def test_rebar_candidate_preserves_qualified_plan_and_removes_disable_only_in_scope(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        control=gate_up24_noop_benchmark_plan(cfg)
        candidate=cpu24_min1024_rebar_benchmark_plan(cfg)
        expected=list(control['argv']);expected[expected.index('--host'):expected.index('--host')]=['--image-min-tokens','1024']
        self.assertEqual(candidate['argv'],expected)
        self.assertEqual(candidate['model'],control['model'])
        self.assertEqual(candidate['verified_head'],control['verified_head'])
        self.assertEqual(candidate['benchmark_ubatch'],128)
        self.assertIs(candidate['benchmark_op_offload'],False)
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertIs(candidate['benchmark_rebar_visible_memory'],True)
        self.assertNotIn(DISABLE_HOST_VISIBLE,environment_for_plan(candidate,{DISABLE_HOST_VISIBLE:'1'}))
        self.assertEqual(environment_for_plan(control,{})[DISABLE_HOST_VISIBLE],'1')
        self.assertEqual(cfg,before)
        wrong=copy.deepcopy(candidate);wrong['environment_remove']=['PATH']
        with self.assertRaises(screen.guard.GuardError):environment_for_plan(wrong,{})

        none_load=cpu24_min1024_rebar_none_load_benchmark_plan(cfg)
        expected=list(candidate['argv']);load_index=expected.index('--load-mode')
        expected[load_index+1]='none'
        self.assertEqual(none_load['argv'],expected)
        self.assertTrue(none_load['requires_rebar_visible_memory'])
        self.assertTrue(none_load['requires_rebar_none_load_mode'])
        self.assertTrue(none_load['benchmark_rebar_none_load_mode'])
        self.assertEqual(none_load['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(none_load['environment_overrides'],{})
        wrong=copy.deepcopy(none_load);wrong['argv'][wrong['argv'].index('--load-mode')+1]='mmap'
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu25_candidate_moves_only_layer24_gate_up_and_preserves_fixed_runtime(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        cpu24=gate_up24_noop_benchmark_plan(cfg)
        cpu25=cpu25_min1024_base_benchmark_plan(cfg)
        base=list(cpu24['argv'])
        override_index=base.index('--override-tensor')+1
        image_index=base.index('--host')
        expected=base[:image_index]+['--image-min-tokens','1024']+base[image_index:]
        expected[expected.index('--override-tensor')+1]=rf'^blk\.({'|'.join(map(str,range(25)))})\.ffn_(gate|up)_exps\.weight$=CPU'
        self.assertEqual(cpu25['argv'],expected)
        old=cpu24['argv'][override_index].removesuffix('=CPU')
        new=cpu25['argv'][cpu25['argv'].index('--override-tensor')+1].removesuffix('=CPU')
        moved=[]
        for layer in range(40):
            for projection in ('gate','up','down'):
                name=f'blk.{layer}.ffn_{projection}_exps.weight'
                if bool(re.fullmatch(old,name))!=bool(re.fullmatch(new,name)):moved.append(name)
        self.assertEqual(moved,['blk.24.ffn_gate_exps.weight','blk.24.ffn_up_exps.weight'])
        self.assertEqual(cpu25['benchmark_cpu_gate_up_layers'],25)
        self.assertEqual(cpu25['benchmark_ubatch'],128)
        self.assertEqual(cpu25['model'],cpu24['model'])
        self.assertEqual(cpu25['verified_head'],cpu24['verified_head'])
        self.assertEqual(cpu25['context_capacity'],cpu24['context_capacity'])
        self.assertEqual(cpu25['target_kv'],cpu24['target_kv'])
        self.assertEqual(cpu25['draft_kv'],cpu24['draft_kv'])
        self.assertEqual(cpu25['environment_overrides'],cpu24['environment_overrides'])

        candidate=cpu25_min1024_rebar_none_load_benchmark_plan(cfg)
        candidate_mode=candidate['argv'].index('--load-mode')
        expected=list(cpu25['argv']);expected[expected.index('--load-mode')+1]='none'
        self.assertEqual(candidate['argv'],expected)
        self.assertEqual(candidate['benchmark_candidate_id'],'cpu25-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['argv'][candidate_mode+1],'none')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['benchmark_cpu_gate_up_layers']=24
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu26_candidate_moves_only_layer25_gate_up_from_cpu25(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        cpu25=cpu25_min1024_base_benchmark_plan(cfg)
        cpu26=cpu26_min1024_base_benchmark_plan(cfg)
        index=cpu25['argv'].index('--override-tensor')+1
        expected=list(cpu25['argv'])
        expected[index]=rf'^blk\.({'|'.join(map(str,range(26)))})\.ffn_(gate|up)_exps\.weight$=CPU'
        self.assertEqual(cpu26['argv'],expected)
        old=cpu25['argv'][index].removesuffix('=CPU')
        new=cpu26['argv'][index].removesuffix('=CPU')
        moved=[]
        for layer in range(40):
            for projection in ('gate','up','down'):
                name=f'blk.{layer}.ffn_{projection}_exps.weight'
                if bool(re.fullmatch(old,name))!=bool(re.fullmatch(new,name)):moved.append(name)
        self.assertEqual(moved,['blk.25.ffn_gate_exps.weight','blk.25.ffn_up_exps.weight'])
        self.assertEqual(cpu26['benchmark_cpu_gate_up_layers'],26)
        self.assertEqual(cpu26['model'],cpu25['model'])
        self.assertEqual(cpu26['verified_head'],cpu25['verified_head'])
        self.assertEqual(cpu26['context_capacity'],cpu25['context_capacity'])
        self.assertEqual(cpu26['target_kv'],cpu25['target_kv'])
        self.assertEqual(cpu26['draft_kv'],cpu25['draft_kv'])
        self.assertEqual(cpu26['benchmark_ubatch'],128)
        candidate=cpu26_min1024_rebar_none_load_benchmark_plan(cfg)
        candidate_argv=list(cpu26['argv'])
        candidate_argv[candidate_argv.index('--load-mode')+1]='none'
        self.assertEqual(candidate['argv'],candidate_argv)
        self.assertEqual(candidate['benchmark_candidate_id'],'cpu26-v2-vision-min1024-rebar-none-load-v1')
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(cfg,before)

    def test_cpu26_t12_none_load_rebar_candidate_changes_only_scoped_memory_policy(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        cpu26=cpu26_min1024_base_benchmark_plan(cfg)
        threads=cpu26_t12_min1024_base_benchmark_plan(cfg)
        expected=list(cpu26['argv'])
        for flag in ('--threads','--threads-batch'):
            expected[expected.index(flag)+1]='12'
        self.assertEqual(threads['argv'],expected)
        self.assertEqual(threads['benchmark_cpu_thread_count'],12)
        control=cpu26_t12_min1024_none_load_control_plan(cfg)
        candidate=cpu26_t12_min1024_rebar_none_load_benchmark_plan(cfg)
        expected=list(control['argv'])
        self.assertEqual(candidate['argv'],expected)
        self.assertTrue(control['benchmark_none_load_control'])
        self.assertTrue(candidate['benchmark_none_load_control'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],
                         'cpu26-t12-v2-vision-min1024-rebar-none-load-v1')
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['argv'][wrong['argv'].index('--threads')+1]='8'
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu26_t24_b12_rebar_candidate_preserves_batch_threads_and_fixed_runtime(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        base=cpu26_min1024_base_benchmark_plan(cfg)
        plan=cpu26_t24_b12_min1024_base_benchmark_plan(cfg)
        expected=list(base['argv'])
        expected[expected.index('--threads')+1]='24'
        expected[expected.index('--threads-batch')+1]='12'
        self.assertEqual(plan['argv'],expected)
        self.assertEqual(plan['benchmark_cpu_thread_count'],24)
        self.assertEqual(plan['benchmark_cpu_batch_thread_count'],12)
        control=cpu26_t24_b12_min1024_none_load_control_plan(cfg)
        candidate=cpu26_t24_b12_min1024_rebar_none_load_benchmark_plan(cfg)
        expected=list(control['argv'])
        self.assertEqual(candidate['argv'],expected)
        self.assertTrue(control['benchmark_none_load_control'])
        self.assertTrue(candidate['benchmark_none_load_control'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],
                         'cpu26-t24-b12-v2-vision-min1024-rebar-none-load-v1')
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['argv'][wrong['argv'].index('--threads-batch')+1]='24'
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu26_t16_b12_rebar_candidate_preserves_batch_threads_and_fixed_runtime(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        base=cpu26_min1024_base_benchmark_plan(cfg)
        plan=cpu26_t16_b12_min1024_base_benchmark_plan(cfg)
        expected=list(base['argv'])
        expected[expected.index('--threads')+1]='16'
        expected[expected.index('--threads-batch')+1]='12'
        self.assertEqual(plan['argv'],expected)
        self.assertEqual(plan['benchmark_cpu_thread_count'],16)
        self.assertEqual(plan['benchmark_cpu_batch_thread_count'],12)
        control=cpu26_t16_b12_min1024_none_load_control_plan(cfg)
        candidate=cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan(cfg)
        self.assertEqual(candidate['argv'],control['argv'])
        self.assertTrue(control['benchmark_none_load_control'])
        self.assertTrue(candidate['benchmark_none_load_control'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],
                         'cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1')
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['argv'][wrong['argv'].index('--threads')+1]='12'
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu26_t16_b16_rebar_candidate_preserves_threads_and_fixed_runtime(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        base=cpu26_min1024_base_benchmark_plan(cfg)
        plan=cpu26_t16_b16_min1024_base_benchmark_plan(cfg)
        expected=list(base['argv'])
        expected[expected.index('--threads')+1]='16'
        expected[expected.index('--threads-batch')+1]='16'
        self.assertEqual(plan['argv'],expected)
        self.assertEqual(plan['benchmark_cpu_thread_count'],16)
        self.assertEqual(plan['benchmark_cpu_batch_thread_count'],16)
        control=cpu26_t16_b16_min1024_none_load_control_plan(cfg)
        candidate=cpu26_t16_b16_min1024_rebar_none_load_benchmark_plan(cfg)
        self.assertEqual(candidate['argv'],control['argv'])
        self.assertTrue(control['benchmark_none_load_control'])
        self.assertTrue(candidate['benchmark_none_load_control'])
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],
                         'cpu26-t16-b16-v2-vision-min1024-rebar-none-load-v1')
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['argv'][wrong['argv'].index('--threads-batch')+1]='12'
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_cpu27_t16_b16_rebar_candidate_moves_only_one_expert_layer_and_preserves_runtime(self):
        cfg=self.config();before=copy.deepcopy(cfg)
        base=cpu26_t16_b16_min1024_base_benchmark_plan(cfg)
        plan=cpu27_t16_b16_min1024_base_benchmark_plan(cfg)
        expected=list(base['argv'])
        index=expected.index('--override-tensor')+1
        expected[index]=rf'^blk\.({'|'.join(map(str,range(27)))})\.ffn_(gate|up)_exps\.weight$=CPU'
        self.assertEqual(plan['argv'],expected)
        self.assertEqual(plan['benchmark_cpu_gate_up_layers'],27)
        self.assertEqual(plan['benchmark_cpu_thread_count'],16)
        self.assertEqual(plan['benchmark_cpu_batch_thread_count'],16)
        control=cpu27_t16_b16_min1024_none_load_control_plan(cfg)
        candidate=cpu27_t16_b16_min1024_rebar_none_load_benchmark_plan(cfg)
        self.assertEqual(candidate['argv'],control['argv'])
        self.assertEqual(control['benchmark_cpu_gate_up_layers'],27)
        self.assertEqual(control['environment_overrides'],{DISABLE_HOST_VISIBLE:'1'})
        self.assertEqual(candidate['environment_overrides'],{})
        self.assertEqual(candidate['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertEqual(candidate['benchmark_candidate_id'],
                         'cpu27-t16-b16-v2-vision-min1024-rebar-none-load-v1')
        self.assertTrue(candidate['requires_rebar_visible_memory'])
        self.assertTrue(candidate['requires_rebar_none_load_mode'])
        self.assertEqual(candidate['context_capacity'],131072)
        self.assertEqual(candidate['target_kv'],candidate['draft_kv'],'q8_0')
        self.assertEqual(cfg,before)

        wrong=copy.deepcopy(candidate)
        wrong['benchmark_cpu_gate_up_layers']=26
        with self.assertRaises(screen.guard.GuardError):
            import cybertiel_model
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(wrong)

    def test_rebar_probe_requires_coherent_host_visible_memory_on_exact_local_gpu(self):
        text='''GPU0:
VkPhysicalDeviceProperties:
    deviceName = AMD Radeon RX 7900 XT
VkPhysicalDeviceMemoryProperties:
    memoryHeaps: count = 2
    memoryHeaps[0]:
        size = 4096
    memoryHeaps[1]:
        size = 17179869184
        MEMORY_HEAP_DEVICE_LOCAL_BIT
    memoryTypes: count = 3
    memoryTypes[0]:
        heapIndex = 0
        MEMORY_PROPERTY_HOST_VISIBLE_BIT
        MEMORY_PROPERTY_HOST_COHERENT_BIT
    memoryTypes[1]:
        heapIndex = 1
        MEMORY_PROPERTY_DEVICE_LOCAL_BIT
    memoryTypes[2]:
        heapIndex = 1
        MEMORY_PROPERTY_DEVICE_LOCAL_BIT
        MEMORY_PROPERTY_HOST_VISIBLE_BIT
        MEMORY_PROPERTY_HOST_COHERENT_BIT
'''
        capability=parse_rebar_memory_capability(text)
        self.assertEqual(capability['device_name'],'AMD Radeon RX 7900 XT')
        self.assertEqual(capability['device_local_heaps'],[1])
        self.assertEqual(capability['eligible_memory_types'],[{'memory_type':2,'heap_index':1}])
        rebar_type='''    memoryTypes[2]:
        heapIndex = 1
        MEMORY_PROPERTY_DEVICE_LOCAL_BIT
        MEMORY_PROPERTY_HOST_VISIBLE_BIT
        MEMORY_PROPERTY_HOST_COHERENT_BIT
'''
        for invalid in (text.replace('AMD Radeon RX 7900 XT','other GPU'),
                        text.replace(rebar_type,rebar_type.replace('        MEMORY_PROPERTY_HOST_VISIBLE_BIT\n','')),
                        text.replace(rebar_type,rebar_type.replace('        MEMORY_PROPERTY_HOST_COHERENT_BIT\n','')),
                        text.replace('        MEMORY_HEAP_DEVICE_LOCAL_BIT\n', ''),
                        text.replace('memoryTypes[2]:','memoryTypes[3]:')):
            with self.subTest(invalid=invalid),self.assertRaises(screen.guard.GuardError):
                parse_rebar_memory_capability(invalid)

    def test_visual_request_preserves_sampler_and_keeps_reference_out_of_prompt(self):
        import cybertiel_vision_case as visual
        expected_path=screen.PREDECLARED_REQUEST
        control=json.loads(expected_path.read_text());before=copy.deepcopy(control)
        body=visual.build_request(control,{'text':'generated final code'},b'private-image')
        self.assertEqual({k:v for k,v in body.items() if k!='messages'},
                         {k:v for k,v in control.items() if k!='messages'})
        self.assertEqual(body['messages'][:-2],control['messages'])
        self.assertEqual(body['messages'][-2],{'role':'assistant','content':'generated final code'})
        self.assertEqual(body['messages'][-1]['content'][0]['text'],visual.PROMPT)
        self.assertEqual(control,before)
        reference={'title':'fixture-title','selected_menu_item':'fixture-row','health_percent':32,'armor_percent':81,'ammo':21}
        self.assertTrue(visual.verify_visual(json.dumps(reference),reference))
        for change in ({'ammo':22},{'health_percent':True},{'title':'wrong title'},{'extra':'not allowed'}):
            self.assertFalse(visual.verify_visual(json.dumps({**reference,**change}),reference))
        self.assertFalse(visual.verify_visual('```json\n'+json.dumps(reference)+'\n```',reference))

    def test_visual_failure_is_retained_and_not_retried(self):
        import cybertiel_vision_case as visual
        import hashlib
        body=json.loads(screen.PREDECLARED_REQUEST.read_text())
        reference={'title':'fixture-title','selected_menu_item':'fixture-row','health_percent':32,'armor_percent':81,'ammo':21}
        case={'image_sha256':hashlib.sha256(b'fixture').hexdigest(),'expected':reference}
        for answer,status,error in (({**reference,'ammo':22},'failed_visual_assertion','visual assertion failed'),
                                    (reference,'failed_native_metadata','native request identity')):
            event={'id':'vision-fixture-id','choices':[{'delta':{'content':json.dumps(answer)},'finish_reason':'stop'}]}
            response=Mock(status=200);response.__iter__=Mock(return_value=iter([b'data: '+json.dumps(event).encode()+b'\n']))
            connection=Mock();connection.getresponse.return_value=response
            with self.subTest(status=status),tempfile.TemporaryDirectory(dir=r'D:\Codex\strata\state\tmp') as directory:
                output=Path(directory)/'vision'
                with patch.object(visual.http.client,'HTTPConnection',return_value=connection):
                    with self.assertRaisesRegex(RuntimeError,error):
                        visual.perform_vision(output,body,{'text':'generated code'},case,b'fixture',screen.guard.PORT)
                connection.request.assert_called_once()
                self.assertTrue(connection.close.called)
                row=json.loads((output/'measurement.json').read_text())
                self.assertFalse(row['correct']);self.assertEqual(row['status'],status)
                self.assertEqual(row['request_id'],'vision-fixture-id')

    def test_domain_v2_is_exact_append_only_and_cannot_mutate_v1(self):
        import hashlib
        import cybertiel_domain_candidate as domain
        request=json.loads(screen.PREDECLARED_REQUEST.read_text())
        before=copy.deepcopy(request);control=request['messages'][0]['content']
        proposed=domain.candidate_prompt(control)
        self.assertEqual(proposed,control+domain.DOMAIN_SUFFIX)
        self.assertEqual(len(domain.DOMAIN_SUFFIX.encode()),365)
        self.assertEqual(hashlib.sha256(proposed.encode()).hexdigest(),
                         'f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350')
        self.assertEqual(request,before)
        for changed in (control+'\n',control[:-1],proposed):
            with self.assertRaises(ValueError):domain.candidate_prompt(changed)

    def test_visual_token_floor_declaration_changes_only_one_runtime_option(self):
        import cybertiel_visual_resolution_candidate as resolution
        control=json.loads((screen.DOMAIN_DECLARATION/'runtime-plan-fixed.json').read_text())
        original=copy.deepcopy(control);candidate=resolution.candidate_plan(control)
        self.assertEqual(candidate['argv'].count('--image-min-tokens'),1)
        index=candidate['argv'].index('--image-min-tokens')
        self.assertEqual(candidate['argv'][index+1],'1024')
        restored=copy.deepcopy(candidate);del restored['argv'][index:index+2]
        self.assertEqual(restored,control)
        self.assertEqual(control,original)
        for changed in (candidate,{**control,'context_capacity':65536}):
            with self.assertRaises(ValueError):resolution.candidate_plan(changed)

    def test_actual_image_token_evidence_requires_complete_attributed_native_image(self):
        from cybertiel_vision_case import image_token_evidence
        encode='id  0 | task 44 | encoding mtmd batch from idx = 9000, n_chunks = 1\n'
        batches='decoding image batch 1/1, n_tokens_batch = 1024\n'
        sampler='id  0 | task 44 | init sampler, took 1 ms, tokens: text = 9000, total = 10024\n'
        valid=encode+batches+sampler
        result=image_token_evidence(valid,10024)
        self.assertTrue(result['qualified']);self.assertEqual(result['actual_image_tokens'],1024)
        for text,total in ((valid.replace('1024','220').replace('10024','9220'),9220),
                           ('warmup with image size = 1472 x 1472\n',10024),
                           (valid+sampler,10024),(valid.replace('task 44 | init','task 45 | init'),10024),
                           (valid,10025),(valid.replace('1/1','2/2'),10024)):
            with self.subTest(text=text,total=total):self.assertFalse(image_token_evidence(text,total)['qualified'])

    def test_contract_request_matches_predeclaration_without_registry_resizing(self):
        from cybertiel_contract_candidate import CANDIDATE_ID
        import hashlib
        expected_path = Path(r'D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_225136_887548_cybertiel-correctness-audit-contract-separation-v1\candidate-request-predeclared.json')
        expected = json.loads(expected_path.read_text())
        keys = json.loads((screen.guard.ROOT.parents[1]/'fixtures/intervals-v1.json').read_text())['expected_keys']
        calls = []
        # Deliberately incomplete code must still fail the real frozen oracle.
        answer = 'CONTEXT_KEYS = '+repr(tuple(keys))
        event = {'choices':[{'delta':{'content':answer},'finish_reason':'stop'}],
                 'usage':{'prompt_tokens':10000,'completion_tokens':1,'total_tokens':10001}}
        class Response:
            status = 200
            def __init__(self,path):self.path=path
            def read(self):return json.dumps({'tokens':[0]*10000}).encode()
            def __iter__(self):return iter([b'data: '+json.dumps(event).encode()+b'\n',b'data: [DONE]\n'])
        class Connection:
            def __init__(self,*args,**kwargs):pass
            def request(self,method,path,body,headers):
                self.path=path;calls.append((method,path,json.loads(body)))
            def getresponse(self):return Response(self.path)
            def close(self):pass
        import cybertiel_domain_candidate as domain
        for candidate_id,path in ((CANDIDATE_ID,expected_path),(domain.CANDIDATE_ID,screen.DOMAIN_REQUEST)):
            expected=json.loads(path.read_text());calls.clear()
            with self.subTest(candidate=candidate_id),tempfile.TemporaryDirectory(dir=r'D:\Codex\strata\state\tmp') as directory:
                with patch('http.client.HTTPConnection',Connection):
                    with self.assertRaisesRegex(RuntimeError,'Independent output assertion failed'):
                        screen.perform(Path(directory),NATIVE,1,8192,task='code-explicit',mode='coding-thinking',
                            port=screen.guard.PORT,code_verifier=screen.verify_code,prompt_candidate=candidate_id,
                            expected_request=expected)
                self.assertEqual([call[1] for call in calls],['/tokenize','/v1/chat/completions'])
                self.assertEqual(calls[1][2],expected)
                self.assertEqual(json.loads((Path(directory)/'request-1.json').read_text()),expected)
                row=json.loads((Path(directory)/'measurements.json').read_text())[0]
                self.assertEqual(row['prompt_sha256'],hashlib.sha256(expected['messages'][0]['content'].encode()).hexdigest())
                self.assertEqual(row['prompt_candidate'],candidate_id)
                self.assertEqual(row['registry_records'],186)
                self.assertEqual(row['tokenized_prompt_tokens'],10000)
                self.assertFalse(row['correct'])
                self.assertEqual(row['oracle']['exit'],1)
                calls.clear();wrong=copy.deepcopy(expected);wrong['seed']=43
                with patch('http.client.HTTPConnection',Connection):
                    with self.assertRaisesRegex(RuntimeError,'generation refused'):
                        screen.perform(Path(directory),NATIVE,1,8192,task='code-explicit',mode='coding-thinking',
                            port=screen.guard.PORT,prompt_candidate=candidate_id,expected_request=wrong)
                self.assertEqual([call[1] for call in calls],['/tokenize'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
