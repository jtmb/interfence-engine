"""Bounded host-only microbatch/placement/workspace screens; default is no-load."""
import argparse
import copy
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

from qwen36_performance_screen import guard, perform
from cybertiel_model import NATIVE, ubatch_benchmark_plan, gate_up23_benchmark_plan, no_op_offload_benchmark_plan, gate_up24_noop_benchmark_plan
from cybertiel_mtp_screen import verify_code
from guarded_qwen_backend import benchmark_guard_options
from cybertiel_contract_candidate import CANDIDATE_ID, CONTROL_PROMPT_SHA256, CANDIDATE_PROMPT_SHA256
import cybertiel_domain_candidate as domain

PROFILE = Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json')
PROFILE_SHA256 = '05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f'
CATALOG = Path(r'D:\Codex\strata\models.json')
ORDER = (128, 64, 256)
MATCHED_ORDER = (128, 64, 64, 128)
REBAR_MATCHED_ARMS = ('control', 'rebar', 'rebar', 'control')
REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none', 'rebar_none', 'control')
CPU25_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu25', 'rebar_none_cpu25', 'control')
CPU26_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu26', 'rebar_none_cpu26', 'control')
CPU26_T12_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu26_t12', 'rebar_none_cpu26_t12', 'control')
CPU26_T24_B12_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu26_t24_b12',
                                         'rebar_none_cpu26_t24_b12', 'control')
CPU26_T16_B12_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu26_t16_b12',
                                         'rebar_none_cpu26_t16_b12', 'control')
CPU26_T16_B16_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu26_t16_b16',
                                         'rebar_none_cpu26_t16_b16', 'control')
CPU27_T16_B16_REBAR_NONE_MATCHED_ARMS = ('control', 'rebar_none_cpu27_t16_b16',
                                         'rebar_none_cpu27_t16_b16', 'control')
CPU27_T16_B12_REBAR_MMAP_MATCHED_ARMS = ('control', 'rebar_mmap_cpu27_t16_b12',
                                         'rebar_mmap_cpu27_t16_b12', 'control')
NATIVE_MOE_CACHE_MATCHED_ARMS = ('control','rebar_native_moe_cache','rebar_native_moe_cache','control')
PREDECLARED_REQUEST = Path(r'D:\Codex\strata\benchmarks\2026-11-07\2026-11-07_225136_887548_cybertiel-correctness-audit-contract-separation-v1\candidate-request-predeclared.json')
DOMAIN_DECLARATION = Path(r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_001258_130086_cpu24-merge-audit-domain-v2-predeclaration')
DOMAIN_REQUEST = DOMAIN_DECLARATION / 'v2-candidate-request-predeclared.json'
VISION_FLOOR_DECLARATION = Path(r'D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_012458_000000_cpu24-v2-vision-min1024-baseguard-predeclaration')
PREFILL384_ARMS = ('prefill384','control','control','prefill384')
PREFILL512_ARMS = ('prefill512','control','control','prefill512')
QUALIFIED_DECODE_TPS = 56.00038848736656
QUALIFIED_PREFILL_TPS = 400.44310450622316
U512_DECODE_TPS = 59.845399472904
U512_PREFILL_TPS = 542.5652201459334
RESOURCE_STOPS = {
    'physical RAM admission/early-stop limit', 'commit headroom admission/early-stop limit',
    'dedicated GPU headroom early-stop limit', 'shared GPU growth hard limit',
    'sustained shared GPU growth', 'sustained hard-fault/write pressure'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def can_continue(report):
    """Only a verified retirement permits the next distinct predeclared arm."""
    if (report.get('retirement_error') or report.get('telemetry_errors')
            or report.get('telemetry_worker_retired') is not True
            or report.get('action_worker_retired', True) is not True):
        return False
    # No process executed if resource admission failed before spawn.
    retired = report.get('retired') is True or report.get('spawn_attempted') is False
    return retired and (report.get('status') == 'bounded_inference_completed'
                        or report.get('reason') in RESOURCE_STOPS)


def write_summary(output, manifest, arms):
    if manifest.get('comparison_kind') in tuple(f'matched_u512_cpu{n}_baab' for n in (20,21,22))+('matched_u512_cpu20_mtp2_baab','matched_u512_cpu17_cpuvision_baab','matched_u512_cpu16_cpuvision_baab','matched_u512_cpu16_mtp2_cpuvision_baab'):
        candidate_arm=manifest['comparison_kind'].removeprefix('matched_').removesuffix('_baab')
        result=write_matched_memory_summary(output,manifest,arms,
            (candidate_arm,'control','control',candidate_arm),candidate_arm)
        result['decision']='70TPS target against qualified512 winner: >=5% pooled/paired decode with no pooled/paired prefill regression; no automatic promotion'
        if result.get('comparisons'):
            c=result['comparisons']
            c['u512_speed_screen_met']=(c['decode_screen_threshold_met'] and
                c['pooled_prefill_gain']>=0 and c['paired_geometric_prefill_gain']>=0)
            c['target_70tps_met']=(c['u512_speed_screen_met'] and
                c['pooled'][candidate_arm]['reasoning_inclusive_decode_tps']>=70)
        (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        return result
    if manifest.get('comparison_kind') in ('matched_pageable_prefill384_baab','matched_pageable_prefill512_baab',
                                         'matched_pageable_prefill_aligned384_baab'):
        candidate_arm=manifest['comparison_kind'].removeprefix('matched_pageable_').removesuffix('_baab')
        arm_order=(candidate_arm,'control','control',candidate_arm)
        result=write_matched_memory_summary(output,manifest,arms,arm_order,candidate_arm)
        result['decision']='Prefill phase: >=5% pooled/paired prefill, both pairs faster, no pooled/paired-geometric decode regression; no automatic promotion'
        if result.get('comparisons'):
            c=result['comparisons']
            c['prefill_phase_screen_met']=(c['pooled_prefill_gain']>=.05 and
                c['paired_geometric_prefill_gain']>=.05 and c['prefill_faster_in_both_pairs'] and
                c['pooled_decode_gain']>=0 and c['paired_geometric_decode_gain']>=0)
        (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        return result
    if manifest.get('comparison_kind') in ('matched_pageable_mtp6_abba','matched_pageable_full17_abba','matched_pageable_mtp2_baab','matched_pageable_mtp2_threads24_baab','matched_pageable_pmin50_baab'):
        treatment=manifest['comparison_kind'].removeprefix('matched_pageable_').rsplit('_',1)[0]
        arm_order=(treatment,'control','control',treatment) if manifest['comparison_kind'].endswith('_baab') else ('control',treatment,treatment,'control')
        result=write_matched_memory_summary(output,manifest,arms,arm_order,treatment)
        result['decision']='TPS phase first; prefill recorded but deferred by owner; no automatic installed promotion'
        if result.get('comparisons'):
            result['comparisons']['decode_phase_screen_met']=result['comparisons']['decode_screen_threshold_met']
        (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        return result
    if manifest.get('comparison_kind') == 'matched_native_moe_cache_rebar_abba':
        return write_matched_memory_summary(output,manifest,arms,NATIVE_MOE_CACHE_MATCHED_ARMS,'rebar_native_moe_cache')
    if manifest.get('comparison_kind') == 'matched_cpu27_t16_b12_mmap_rebar_abba':
        return write_matched_memory_summary(output,manifest,arms,CPU27_T16_B12_REBAR_MMAP_MATCHED_ARMS,
                                           'rebar_mmap_cpu27_t16_b12')
    if manifest.get('comparison_kind') == 'matched_contract_abba':
        return write_matched_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_rebar_abba':
        return write_matched_rebar_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_rebar_none_abba':
        return write_matched_rebar_none_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu25_rebar_none_abba':
        return write_matched_cpu25_rebar_none_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu26_rebar_none_abba':
        return write_matched_cpu26_rebar_none_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu26_t12_none_rebar_abba':
        return write_matched_cpu26_t12_none_rebar_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu26_t24_b12_none_rebar_abba':
        return write_matched_cpu26_t24_b12_none_rebar_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu26_t16_b12_none_rebar_abba':
        return write_matched_cpu26_t16_b12_none_rebar_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu26_t16_b16_none_rebar_abba':
        return write_matched_cpu26_t16_b16_none_rebar_summary(output, manifest, arms)
    if manifest.get('comparison_kind') == 'matched_cpu27_t16_b16_none_rebar_abba':
        return write_matched_cpu27_t16_b16_none_rebar_summary(output, manifest, arms)
    eligible = manifest.get('comparison_kind') == 'matched_screen_attempt' and len(arms) == len(ORDER) and all(
        arm.get('status') == 'bounded_inference_completed' and arm.get('retired') is True
        and not arm.get('retirement_error') and len(arm.get('measurements', [])) == 1
        and arm['measurements'][0].get('correct') is True for arm in arms)
    comparisons = []
    comparison_error = None
    if eligible:
        rows = [arm['measurements'][0] for arm in arms]
        if len({row['prompt_sha256'] for row in rows}) != 1:
            comparison_error = 'Matched prompt hashes differ'
        elif len({row['request_id'] for row in rows}) != len(rows) or any(not row['request_id'] for row in rows):
            comparison_error = 'Native request IDs missing/duplicated'
        elif any(not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0
                 for row in rows for value in (row['timings'].get('predicted_per_second'), row.get('wall_seconds'))):
            comparison_error = 'Missing or invalid native timings'
        else:
            for arm, row in zip(arms[1:], rows[1:]):
                comparisons.append({'ubatch': arm['ubatch'],
                    'decode_ratio': row['timings']['predicted_per_second'] / rows[0]['timings']['predicted_per_second'],
                    'wall_ratio': row['wall_seconds'] / rows[0]['wall_seconds']})
        eligible = comparison_error is None
    summary = {'manifest': manifest, 'arms': arms,
               'matched_screen_complete': eligible, 'eligible_for_promotion': False,
               'comparisons': comparisons, 'comparison_error': comparison_error,
               'not_attempted': [ubatch for ubatch in manifest['order'] if ubatch not in {arm['ubatch'] for arm in arms}],
               'decision': 'Exploratory host-only screen; no native-provider, sustained or Doom acceptance'}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    return summary


def matched_arm_error(arm, candidate_id=CANDIDATE_ID, prompt_sha256=CANDIDATE_PROMPT_SHA256):
    if (arm.get('status') != 'bounded_inference_completed' or arm.get('retired') is not True
            or arm.get('telemetry_worker_retired') is not True or arm.get('action_worker_retired') is not True
            or arm.get('retirement_error') or arm.get('telemetry_errors')):
        return 'Incomplete/failed inference, guard or retirement'
    if arm.get('request_matches_predeclaration') is not True:
        return 'Request does not match predeclaration'
    rows = arm.get('measurements', [])
    if len(rows) != 1:
        return 'Exactly one fresh request required'
    row = rows[0]
    return coding_measurement_error(row, candidate_id, prompt_sha256)


def matched_rebar_arm_error(arm, candidate_id, prompt_sha256, candidate_arm='rebar'):
    if arm.get('arm') not in ('control', candidate_arm):
        return 'Unrecognized matched arm'
    problem=matched_arm_error(arm, candidate_id, prompt_sha256)
    if problem:return problem
    if arm.get('requires_expert_stream_upload') and arm.get('expert_stream_upload_evidence') is not True:
        return 'Native expert streaming activation evidence missing'
    if arm.get('requires_pageable_cpu_workspace') and arm.get('pageable_cpu_workspace_evidence') is not True:
        return 'Native pageable CPU workspace evidence missing'
    if arm.get('required_target_ubatch') is not None and arm.get('target_ubatch_evidence')!=arm['required_target_ubatch']:
        return 'Native target microbatch evidence missing or different'
    if arm.get('required_target_batch') is not None and arm.get('target_batch_evidence')!=arm['required_target_batch']:
        return 'Native target logical batch evidence missing or different'
    if arm.get('requires_code_and_vision') and arm.get('code_and_vision_passed') is not True:
        return 'Required real-image/code qualification failed or missing'
    if arm.get('required_vision_backend') and arm.get('vision_backend_evidence')!=arm['required_vision_backend']:
        return 'Native vision backend evidence missing or different'
    return None


def prefill384_rejection(arms,candidate_arm='prefill384'):
    """Only called after quality/retirement gates; a pilot filters, never accepts."""
    rows={arm['arm']:arm['measurements'][0]['timings'] for arm in arms}
    candidate=rows[candidate_arm]
    prefill=candidate['prompt_n']/(candidate['prompt_ms']/1000)
    decode=candidate['predicted_n']/(candidate['predicted_ms']/1000)
    if len(arms)==1:
        if prefill<1.05*QUALIFIED_PREFILL_TPS:
            return 'Prefill below420.465TPS pilot floor; no fresh control spent'
        if decode<QUALIFIED_DECODE_TPS:
            return 'Decode below qualified56.000TPS pilot floor; no fresh control spent'
    elif len(arms)==2:
        control=rows['control']
        if prefill<1.05*control['prompt_n']/(control['prompt_ms']/1000):
            return 'Fresh first-pair prefill gain below5%; no second pair spent'
        if decode<control['predicted_n']/(control['predicted_ms']/1000):
            return 'Fresh first-pair decode regression; no second pair spent'
    return None


def u512_speed_rejection(arms,candidate_arm):
    """Do not spend controls on weak/incomplete pilots or sacrifice the latest prefill win."""
    rows={a['arm']:a['measurements'][0]['timings'] for a in arms}
    candidate=rows[candidate_arm]
    decode=candidate['predicted_n']/(candidate['predicted_ms']/1000)
    prefill=candidate['prompt_n']/(candidate['prompt_ms']/1000)
    if len(arms)==1:
        if decode<1.05*U512_DECODE_TPS:return 'Decode below62.838TPS pilot floor; no fresh control spent'
        if prefill<U512_PREFILL_TPS:return 'Prefill below542.565TPS pilot floor; no fresh control spent'
    elif len(arms)==2:
        control=rows['control']
        if decode<1.05*control['predicted_n']/(control['predicted_ms']/1000):
            return 'Fresh first-pair decode gain below5%; no second pair spent'
        if prefill<control['prompt_n']/(control['prompt_ms']/1000):
            return 'Fresh first-pair prefill regression; no second pair spent'
    return None


def coding_measurement_error(row, candidate_id=CANDIDATE_ID, prompt_sha256=CANDIDATE_PROMPT_SHA256):
    if (row.get('correct') is not True or row.get('ordered_retrieval_correct') is not True
            or row.get('oracle', {}).get('exit') != 0 or row.get('finish') != 'stop'):
        return 'Oracle, retrieval or natural-stop failure'
    if (row.get('prompt_sha256') != prompt_sha256 or row.get('registry_records') != 186
            or row.get('prompt_candidate') != candidate_id or not row.get('request_id')):
        return 'Workload identity mismatch'
    usage = row.get('usage', {}); timing = row.get('timings', {})
    if (usage.get('prompt_tokens') != timing.get('prompt_n') or usage.get('completion_tokens') != timing.get('predicted_n')
            or timing.get('cache_n') != 0 or usage.get('prompt_tokens_details', {}).get('cached_tokens') != 0):
        return 'Native/client token mismatch or nonfresh cache'
    values = [timing.get(k) for k in ('prompt_n', 'prompt_ms', 'predicted_n', 'predicted_ms')]
    values += [row.get(k) for k in ('wall_seconds', 'ttft_seconds', 'tokenized_prompt_tokens')]
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0 for value in values):
        return 'Missing/invalid timing or token count'
    return None


def write_matched_summary(output, manifest, arms):
    scheduled = [{'position': i, 'arm': 'A' if ubatch == 128 else 'B', 'ubatch': ubatch,
                  'status': 'not_attempted', 'measurements': []}
                 for i, ubatch in enumerate(MATCHED_ORDER, 1)]
    valid_positions = len({arm['position'] for arm in arms}) == len(arms)
    for arm in arms:
        index = arm['position'] - 1
        if not 0 <= index < 4 or arm['ubatch'] != MATCHED_ORDER[index]:
            valid_positions = False
        else:
            scheduled[index].update(arm)
    error = None
    if not valid_positions or len(arms) != 4:
        error = 'Incomplete/invalid positional set'
    else:
        error = next((f"Position {arm['position']}: {problem}" for arm in scheduled
                      if (problem := matched_arm_error(arm))), None)
    comparisons = None
    if error is None:
        rows = [arm['measurements'][0] for arm in scheduled]
        if len({row['request_id'] for row in rows}) != 4:
            error = 'Duplicate native request IDs'
        elif len({(row['usage']['prompt_tokens'], row['tokenized_prompt_tokens']) for row in rows}) != 1:
            error = 'Input token counts differ'
        elif manifest.get('installed_files_unchanged') is not True:
            error = 'Installed-file preservation not verified'
        else:
            rate = lambda row: row['timings']['predicted_n'] / (row['timings']['predicted_ms']/1000)
            pair_ratios = [rate(rows[1])/rate(rows[0]), rate(rows[2])/rate(rows[3])]
            pooled = {}
            for label, indices in (('A', (0, 3)), ('B', (1, 2))):
                tokens = sum(rows[i]['timings']['predicted_n'] for i in indices)
                seconds = sum(rows[i]['timings']['predicted_ms']/1000 for i in indices)
                pooled[label] = {'generated_tokens_including_reasoning': tokens, 'decode_seconds': seconds,
                                 'reasoning_inclusive_decode_tps': tokens/seconds,
                                 'mean_wall_seconds': sum(rows[i]['wall_seconds'] for i in indices)/2,
                                 'pooled_prompt_tps': sum(rows[i]['timings']['prompt_n'] for i in indices) /
                                     sum(rows[i]['timings']['prompt_ms']/1000 for i in indices)}
            pooled_gain = pooled['B']['reasoning_inclusive_decode_tps']/pooled['A']['reasoning_inclusive_decode_tps']-1
            geometric_gain = math.sqrt(math.prod(pair_ratios))-1
            comparisons = {'rate_scope': 'Generated tokens including reasoning; not correct-code TPS',
                'pooled': pooled, 'paired_B_over_A_decode_ratios': pair_ratios,
                'paired_B_over_A_wall_ratios': [rows[1]['wall_seconds']/rows[0]['wall_seconds'],
                                               rows[2]['wall_seconds']/rows[3]['wall_seconds']],
                'pooled_decode_gain': pooled_gain, 'paired_geometric_decode_gain': geometric_gain,
                'decode_screen_threshold_met': pooled_gain >= .05 and geometric_gain >= .05,
                'correct_code_tps': None}
    summary = {'manifest': manifest, 'arms': scheduled, 'matched_screen_complete': error is None,
        'comparison_error': error, 'comparisons': comparisons, 'eligible_for_promotion': False,
        'not_attempted_positions': [arm['position'] for arm in scheduled if arm['status'] == 'not_attempted'],
        'decision': 'Retain all positions; host-only short workload, no automatic promotion or Doom acceptance'}
    (output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n', encoding='utf-8')
    return summary


def write_matched_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,REBAR_MATCHED_ARMS,'rebar')


def write_matched_rebar_none_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,REBAR_NONE_MATCHED_ARMS,'rebar_none')


def write_matched_cpu25_rebar_none_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU25_REBAR_NONE_MATCHED_ARMS,'rebar_none_cpu25')


def write_matched_cpu26_rebar_none_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU26_REBAR_NONE_MATCHED_ARMS,'rebar_none_cpu26')


def write_matched_cpu26_t12_none_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU26_T12_REBAR_NONE_MATCHED_ARMS,
                                        'rebar_none_cpu26_t12')


def write_matched_cpu26_t24_b12_none_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU26_T24_B12_REBAR_NONE_MATCHED_ARMS,
                                        'rebar_none_cpu26_t24_b12')


def write_matched_cpu26_t16_b12_none_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU26_T16_B12_REBAR_NONE_MATCHED_ARMS,
                                        'rebar_none_cpu26_t16_b12')


def write_matched_cpu26_t16_b16_none_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU26_T16_B16_REBAR_NONE_MATCHED_ARMS,
                                        'rebar_none_cpu26_t16_b16')


def write_matched_cpu27_t16_b16_none_rebar_summary(output, manifest, arms):
    return write_matched_memory_summary(output,manifest,arms,CPU27_T16_B16_REBAR_NONE_MATCHED_ARMS,
                                        'rebar_none_cpu27_t16_b16')


def write_matched_memory_summary(output, manifest, arms, arm_order, candidate_arm):
    scheduled=[{'position':i,'arm':role,'status':'not_attempted','measurements':[]}
               for i,role in enumerate(arm_order,1)]
    valid_positions=len({arm.get('position') for arm in arms})==len(arms)
    for arm in arms:
        index=arm.get('position',0)-1
        if not 0<=index<4 or arm.get('arm')!=arm_order[index]:
            valid_positions=False
        else:
            scheduled[index].update(arm)
    error=None
    candidate_id=domain.CANDIDATE_ID
    candidate_hash=domain.CANDIDATE_PROMPT_SHA256
    if not valid_positions or len(arms)!=4:
        error='Incomplete/invalid positional set'
    else:
        error=next((f"Position {arm['position']}: {problem}" for arm in scheduled
                    if (problem:=matched_rebar_arm_error(arm,candidate_id,candidate_hash,candidate_arm))),None)
    comparisons=None
    if error is None:
        rows=[arm['measurements'][0] for arm in scheduled]
        if len({row['request_id'] for row in rows})!=4:
            error='Duplicate native request IDs'
        elif len({(row['usage']['prompt_tokens'],row['tokenized_prompt_tokens']) for row in rows})!=1:
            error='Input token counts differ'
        elif manifest.get('installed_files_unchanged') is not True:
            error='Installed-file preservation not verified'
        else:
            decode=lambda row: row['timings']['predicted_n']/(row['timings']['predicted_ms']/1000)
            prefill=lambda row: row['timings']['prompt_n']/(row['timings']['prompt_ms']/1000)
            decode_pairs=[];prefill_pairs=[]
            for pair in (scheduled[:2],scheduled[2:]):
                reference=next(arm['measurements'][0] for arm in pair if arm['arm']=='control')
                treatment=next(arm['measurements'][0] for arm in pair if arm['arm']==candidate_arm)
                decode_pairs.append(decode(treatment)/decode(reference))
                prefill_pairs.append(prefill(treatment)/prefill(reference))
            pooled={}
            for label in ('control',candidate_arm):
                indices=tuple(i for i,arm in enumerate(scheduled) if arm['arm']==label)
                tokens=sum(rows[i]['timings']['predicted_n'] for i in indices)
                seconds=sum(rows[i]['timings']['predicted_ms']/1000 for i in indices)
                prompt_tokens=sum(rows[i]['timings']['prompt_n'] for i in indices)
                prompt_seconds=sum(rows[i]['timings']['prompt_ms']/1000 for i in indices)
                pooled[label]={'generated_tokens_including_reasoning':tokens,'decode_seconds':seconds,
                    'reasoning_inclusive_decode_tps':tokens/seconds,'prompt_tokens':prompt_tokens,
                    'prefill_seconds':prompt_seconds,'pooled_prefill_tps':prompt_tokens/prompt_seconds,
                    'mean_wall_seconds':sum(rows[i]['wall_seconds'] for i in indices)/2}
            decode_gain=pooled[candidate_arm]['reasoning_inclusive_decode_tps']/pooled['control']['reasoning_inclusive_decode_tps']-1
            prefill_gain=pooled[candidate_arm]['pooled_prefill_tps']/pooled['control']['pooled_prefill_tps']-1
            decode_geometric=math.sqrt(math.prod(decode_pairs))-1
            prefill_geometric=math.sqrt(math.prod(prefill_pairs))-1
            comparisons={'rate_scope':'Reasoning-inclusive decode TPS and native prefill TPS; not correct-code TPS',
                'pooled':pooled,'paired_rebar_over_control_decode_ratios':decode_pairs,
                'paired_rebar_over_control_prefill_ratios':prefill_pairs,
                'pooled_decode_gain':decode_gain,'paired_geometric_decode_gain':decode_geometric,
                'pooled_prefill_gain':prefill_gain,'paired_geometric_prefill_gain':prefill_geometric,
                'decode_screen_threshold_met':decode_gain>=.05 and decode_geometric>=.05,
                'prefill_faster_in_both_pairs':all(ratio>1 for ratio in prefill_pairs),
                'joint_speed_screen_met':decode_gain>=.05 and decode_geometric>=.05
                    and prefill_gain>0 and all(ratio>1 for ratio in prefill_pairs),
                'correct_code_tps':None}
    summary={'manifest':manifest,'arms':scheduled,'matched_screen_complete':error is None,
        'comparison_error':error,'comparisons':comparisons,'eligible_for_promotion':False,
        'not_attempted_positions':[arm['position'] for arm in scheduled if arm['status']=='not_attempted'],
        'decision':f'Two fresh AB/BA pairs with {candidate_arm}; report correctness/resource outcomes; no automatic profile promotion'}
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', help='Run the selected predeclared guarded arm(s) once')
    parser.add_argument('--physical-ram-floor-gib',type=int,choices=(3,4,5),default=5,
                        help='Explicit owner-authorized physical RAM early-stop; commit/startup/GPU guards remain unchanged')
    parser.add_argument('--mapped-expert-cache-mib',type=int,choices=(0,4096),default=0,
                        help='Private mapped expert LRU CPU runtime; reviewed CPU27 mmap schedule only')
    parser.add_argument('--native-moe-cache-mib',type=int,choices=(5120,6144,10240),default=10240,
                        help='Native expert cache bank budget;6144 is distinct from the retained10240 Vulkan allocation stop')
    parser.add_argument('--expert-stream-upload',action='store_true',
                        help='Private loader, original CPU/Vulkan:16MiB expert upload page release and2048 prefill; native5120MiB cache only')
    parser.add_argument('--pageable-cpu-ubatch256',action='store_true',
                        help='CPU26 t16/b12 none-load only: pageable CPU workspace and target ubatch256 in both arms')
    decode_selection=parser.add_mutually_exclusive_group()
    decode_selection.add_argument('--decode-mtp6',action='store_true',
                        help='TPS phase: qualified ReBAR/pageable256/MTP3 control versus CPU27/MTP6; first pair filters weak candidates')
    decode_selection.add_argument('--decode-full17',action='store_true',
                        help='TPS phase: qualified CPU26 gate/up control versus17 complete expert layers on CPU; MTP3 retained')
    decode_selection.add_argument('--decode-mtp2',action='store_true',
                        help='TPS phase: candidate-first MTP2 versus qualified MTP3; reject weak candidate before spending controls')
    decode_selection.add_argument('--decode-mtp2-threads24',action='store_true',
                        help='TPS phase: promising MTP2 plus24 decode threads; fixed12-thread prefill, candidate-first')
    decode_selection.add_argument('--decode-pmin50',action='store_true',
                        help='TPS phase: native MTP3 confidence cutoff0.5, target sampler unchanged; candidate-first')
    decode_selection.add_argument('--prefill-ubatch384',action='store_true',
                        help='Prefill phase: qualified ReBAR/pageable256 control, only candidate target ubatch384; candidate-first guarded admission')
    decode_selection.add_argument('--prefill-ubatch512',action='store_true',
                        help='Prefill phase: ubatch512 eliminates the384+128 split of a512-token logical batch; unchanged guards, candidate-first')
    decode_selection.add_argument('--prefill-aligned384',action='store_true',
                        help='Prefill phase: align logical batch768 to the admitted384 microbatch; avoid128-token tails without512 workspace')
    decode_selection.add_argument('--u512-cpu-layers',type=int,choices=(16,17,20,21,22),
                        help='70TPS target: qualified512 control; move more gate/up experts to GPU, unchanged guards; candidate-first')
    parser.add_argument('--u512-mtp',type=int,choices=(2,3),default=3,
                        help='Reviewed CPU20 or CPU16/CPU-vision MTP2 treatment; unchanged context/cache precision and real MTP')
    parser.add_argument('--u512-vision-cpu',action='store_true',
                        help='Owner-approved CPU16/17 experiment: same BF16 vision encoder on CPU to free VRAM; mandatory actual image check')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--candidate-only', type=int, choices=(64, 256),
                        help='Unpaired remaining candidate only; never replay a failed control or claim a matched comparison')
    selection.add_argument('--cpu-gate-up23', action='store_true',
                           help='One unpaired placement: layer22 gate/up to CPU, ubatch128 unchanged')
    selection.add_argument('--no-op-offload', action='store_true',
                           help='One unpaired workspace arm: CPUgate/up22, ubatch128, disable host-operation offload only')
    selection.add_argument('--contract-separation', action='store_true',
                           help='Exact predeclared prompt-only treatment on unchanged CPUgate/up22 ubatch128 no-op-offload')
    selection.add_argument('--matched-contract-ubatch64', action='store_true',
                           help='Fresh A/B/B/A: no-op-offload ubatch128/64, identical clarified requests; stop on any failure')
    selection.add_argument('--matched-cpu24-min1024-rebar', action='store_true',
                           help='Two fresh AB/BA code pairs: compare CPU24/min1024 with host-visible local Vulkan memory disabled/enabled')
    selection.add_argument('--matched-cpu24-min1024-rebar-none', action='store_true',
                           help='Two fresh AB/BA pairs: test capability-gated ReBAR plus --load-mode none against the unchanged mmap control')
    selection.add_argument('--matched-cpu25-min1024-rebar-none', action='store_true',
                           help='Two guarded AB/BA pairs: CPU25 GPU-headroom relief plus capability-gated ReBAR and --load-mode none')
    selection.add_argument('--matched-cpu26-min1024-rebar-none', action='store_true',
                           help='Two guarded AB/BA pairs: measured CPU26 GPU-buffer relief plus capability-gated ReBAR and --load-mode none')
    selection.add_argument('--matched-cpu26-t12-min1024-none-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU26 on 12 physical cores with --load-mode none in both arms; only candidate enables ReBAR')
    selection.add_argument('--matched-cpu26-t24-b12-min1024-none-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU26 with 24 decode threads/12 batch threads and --load-mode none; only candidate enables ReBAR')
    selection.add_argument('--matched-cpu26-t16-b12-min1024-none-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU26 with 16 decode threads/12 batch threads and --load-mode none; only candidate enables ReBAR')
    selection.add_argument('--matched-cpu26-t16-b16-min1024-none-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU26 with 16 decode/16 batch threads and --load-mode none; only candidate enables ReBAR')
    selection.add_argument('--matched-cpu27-t16-b16-min1024-none-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU27 with 16 decode/16 batch threads and --load-mode none; only candidate enables ReBAR')
    selection.add_argument('--matched-cpu27-t16-b12-min1024-mmap-rebar', action='store_true',
                           help='Two guarded AB/BA pairs: CPU27, 16 decode/12 batch threads, reclaimable mmap in both arms; candidate-only ReBAR')
    selection.add_argument('--matched-native-moe-cache-rebar',action='store_true',
                           help='All expert projections host-backed with native10240MiB GPU expert cache; original CPU/runtime; candidate-only ReBAR')
    selection.add_argument('--cpu-gate-up24-noop', action='store_true',
                            help='One CPU24/noop load: frozen clarified code then predeclared image, strict180s total callback')
    selection.add_argument('--cpu-gate-up24-noop-domain-v2', action='store_true',
                            help='Exact predeclared continuous-domain v2 on unchanged CPU24/noop; code before vision, one load')
    selection.add_argument('--cpu24-v2-vision-min1024', action='store_true',
                           help='Exact predeclared1024 image-token floor on base-guarded CPU24/v2; verify actual allocation')
    selection.add_argument('--cpu24-v2-vision-min1024-rebar', action='store_true',
                           help='One bounded CPU24/min1024 screen; enable host-visible device-local Vulkan memory only after exact-GPU verification')
    parser.add_argument('--vision-case', type=Path, help='Private inspected image/hash/reference declaration; CPU24/noop only')
    args = parser.parse_args()
    matched_rebar = args.matched_cpu24_min1024_rebar
    matched_rebar_none = args.matched_cpu24_min1024_rebar_none
    matched_cpu25 = args.matched_cpu25_min1024_rebar_none
    matched_cpu26 = args.matched_cpu26_min1024_rebar_none
    matched_cpu26_t12 = args.matched_cpu26_t12_min1024_none_rebar
    matched_cpu26_t24_b12 = args.matched_cpu26_t24_b12_min1024_none_rebar
    matched_cpu26_t16_b12 = args.matched_cpu26_t16_b12_min1024_none_rebar
    matched_cpu26_t16_b16 = args.matched_cpu26_t16_b16_min1024_none_rebar
    matched_cpu27_t16_b16 = args.matched_cpu27_t16_b16_min1024_none_rebar
    matched_cpu27_mmap = args.matched_cpu27_t16_b12_min1024_mmap_rebar
    matched_native_cache = args.matched_native_moe_cache_rebar
    candidate_first=args.decode_mtp2 or args.decode_mtp2_threads24 or args.decode_pmin50
    decode_tuning=args.decode_mtp6 or args.decode_full17 or candidate_first
    decode_key='pmin50' if args.decode_pmin50 else 'mtp2_threads24' if args.decode_mtp2_threads24 else 'mtp2' if args.decode_mtp2 else 'full17' if args.decode_full17 else 'mtp6'
    decode_arm_order=(decode_key,'control','control',decode_key) if candidate_first else ('control',decode_key,decode_key,'control')
    prefill_tuning=args.prefill_ubatch384 or args.prefill_ubatch512 or args.prefill_aligned384
    prefill_ubatch=512 if args.prefill_ubatch512 else 384
    prefill_batch=768 if args.prefill_aligned384 else 512
    prefill_key='prefill_aligned384' if args.prefill_aligned384 else f'prefill{prefill_ubatch}'
    prefill_arm_order=(prefill_key,'control','control',prefill_key)
    u512_tuning=args.u512_cpu_layers is not None
    u512_key=f'u512_cpu{args.u512_cpu_layers}'+('_mtp2' if args.u512_mtp==2 else '')
    if args.u512_vision_cpu:u512_key+='_cpuvision'
    u512_arm_order=(u512_key,'control','control',u512_key)
    if args.pageable_cpu_ubatch256 and (not matched_cpu26_t16_b12 or args.expert_stream_upload or args.mapped_expert_cache_mib):
        parser.error('Pageable CPU ubatch256 requires only the CPU26 t16/b12 none-load comparison')
    if decode_tuning and not args.pageable_cpu_ubatch256:
        parser.error('Decode tuning requires the pageable CPU26/u256 comparison')
    if prefill_tuning and (not args.pageable_cpu_ubatch256 or args.physical_ram_floor_gib!=5):
        parser.error('Prefill tuning requires the pageable CPU26/u256 comparison and unchanged default5GiB physical floor')
    if u512_tuning and (not args.pageable_cpu_ubatch256 or args.physical_ram_floor_gib!=5):
        parser.error('U512 placement requires the reviewed pageable comparison and unchanged default5GiB physical floor')
    if args.u512_mtp!=3 and args.u512_cpu_layers not in (16,20):
        parser.error('U512 MTP2 is reviewed only for CPU20 or CPU16/CPU-vision')
    if args.u512_vision_cpu != (args.u512_cpu_layers in (16,17)):
        parser.error('CPU16/17 requires explicit CPU-vision selection; CPU-vision is reviewed only with these placements')
    if args.native_moe_cache_mib != 10240 and not matched_native_cache:
        parser.error('Native cache size requires the native MoE comparison')
    if args.expert_stream_upload and (not matched_native_cache or args.native_moe_cache_mib!=5120):
        parser.error('Expert streaming requires the native5120MiB cache comparison')
    if args.mapped_expert_cache_mib and not matched_cpu27_mmap:
        parser.error('Mapped expert cache requires the reviewed CPU27 t16/b12 mmap comparison')
    matched_none_load = (matched_rebar_none or matched_cpu25 or matched_cpu26 or
                         matched_cpu26_t12 or matched_cpu26_t24_b12 or matched_cpu26_t16_b12 or
                         matched_cpu26_t16_b16 or matched_cpu27_t16_b16)
    matched_memory_candidate = matched_rebar or matched_none_load or matched_cpu27_mmap or matched_native_cache
    if args.physical_ram_floor_gib != 5 and not matched_memory_candidate:
        parser.error('The owner-authorized RAM floor applies only to a predeclared matched memory comparison')
    rebar = args.cpu24_v2_vision_min1024_rebar or matched_memory_candidate
    image_floor = args.cpu24_v2_vision_min1024 or rebar
    vision_floor = args.cpu24_v2_vision_min1024 or args.cpu24_v2_vision_min1024_rebar or args.u512_vision_cpu
    v2 = args.cpu_gate_up24_noop_domain_v2 or image_floor
    cpu24 = args.cpu_gate_up24_noop or args.cpu_gate_up24_noop_domain_v2 or args.cpu24_v2_vision_min1024 or args.cpu24_v2_vision_min1024_rebar
    run_vision=cpu24 or args.u512_vision_cpu
    if bool(args.vision_case) != bool(run_vision):
        parser.error('--vision-case is required only with a CPU24/noop or CPU16/17 CPU-vision selector')
    if digest(PROFILE) != PROFILE_SHA256:
        raise guard.GuardError('Installed vision control differs; no candidate launched')
    original = {str(path): digest(path) for path in (PROFILE, CATALOG)}
    config = json.loads(PROFILE.read_text(encoding='utf-8-sig'))
    clarified = args.contract_separation or args.matched_contract_ubatch64 or matched_memory_candidate or cpu24
    candidate_id = domain.CANDIDATE_ID if v2 else CANDIDATE_ID
    candidate_hash = domain.CANDIDATE_PROMPT_SHA256 if v2 else CANDIDATE_PROMPT_SHA256
    if matched_native_cache:
        order=(128,128,128,128);plans=[gate_up24_noop_benchmark_plan(config)]
        comparison_kind='matched_native_moe_cache_rebar_abba'
        suffix=f'_cybertiel-native-moe-cache{args.native_moe_cache_mib}-rebar-abba-host-screen'
    elif matched_cpu27_mmap:
        order = (128,128,128,128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu27_t16_b12_mmap_rebar_abba'
        suffix = '_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen'
    elif matched_rebar:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_rebar_abba'
        suffix = '_cybertiel-cpu24-min1024-rebar-abba-host-screen'
    elif matched_rebar_none:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_rebar_none_abba'
        suffix = '_cybertiel-cpu24-min1024-rebar-none-abba-host-screen'
    elif matched_cpu25:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu25_rebar_none_abba'
        suffix = '_cybertiel-cpu25-min1024-rebar-none-abba-host-screen'
    elif matched_cpu26:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu26_rebar_none_abba'
        suffix = '_cybertiel-cpu26-min1024-rebar-none-abba-host-screen'
    elif matched_cpu26_t12:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu26_t12_none_rebar_abba'
        suffix = '_cybertiel-cpu26-t12-min1024-none-rebar-abba-host-screen'
    elif matched_cpu26_t24_b12:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu26_t24_b12_none_rebar_abba'
        suffix = '_cybertiel-cpu26-t24-b12-min1024-none-rebar-abba-host-screen'
    elif matched_cpu26_t16_b12:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu26_t16_b12_none_rebar_abba'
        suffix = '_cybertiel-cpu26-t16-b12-min1024-none-rebar-abba-host-screen'
    elif matched_cpu26_t16_b16:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu26_t16_b16_none_rebar_abba'
        suffix = '_cybertiel-cpu26-t16-b16-min1024-none-rebar-abba-host-screen'
    elif matched_cpu27_t16_b16:
        order = (128, 128, 128, 128)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'matched_cpu27_t16_b16_none_rebar_abba'
        suffix = '_cybertiel-cpu27-t16-b16-min1024-none-rebar-abba-host-screen'
    elif cpu24:
        order = (128,)
        plans = [gate_up24_noop_benchmark_plan(config)]
        comparison_kind = 'unpaired_code_and_vision'
        suffix = '_cybertiel-cpu24-noop-code-vision-host-screen'
        if v2:suffix = '_cybertiel-cpu24-noop-domain-v2-code-vision-host-screen'
        if vision_floor:suffix = '_cybertiel-cpu24-v2-vision-min1024-baseguard-code-vision-host-screen'
        if rebar:suffix = '_cybertiel-cpu24-v2-vision-min1024-rebar-code-vision-host-screen'
    elif args.matched_contract_ubatch64:
        order = MATCHED_ORDER
        plans = [no_op_offload_benchmark_plan(config, ubatch) for ubatch in order]
        comparison_kind = 'matched_contract_abba'
        suffix = '_cybertiel-noop-contract-ub128-64-abba-host-screen'
    elif args.no_op_offload or args.cpu_gate_up23 or args.contract_separation:
        order = (128,)
        builder = no_op_offload_benchmark_plan if args.no_op_offload or args.contract_separation else gate_up23_benchmark_plan
        plans = [builder(config)]
        comparison_kind = 'unpaired_workspace' if args.no_op_offload else 'unpaired_placement'
        if args.contract_separation:
            comparison_kind = 'unpaired_prompt'
            plans[0].update(benchmark_label='cpu22-ub128-noop-contract-v1',
                            purpose='Exact predeclared contract prompt screen; runtime unchanged, no promotion')
        suffix = '_cybertiel-' + plans[0]['benchmark_label'] + '-unpaired-host-screen'
    else:
        order = (args.candidate_only,) if args.candidate_only is not None else ORDER
        plans = [ubatch_benchmark_plan(config, ubatch) for ubatch in order]
        comparison_kind = 'unpaired_candidate' if args.candidate_only is not None else 'matched_screen_attempt'
        suffix = (f'_cybertiel-ubatch{args.candidate_only}-unpaired-host-screen' if args.candidate_only is not None
                  else '_cybertiel-ubatch128-64-256-host-screen')
    options = benchmark_guard_options(180)
    if args.physical_ram_floor_gib != 5:
        options['physical_ram_floor_gib'] = args.physical_ram_floor_gib
        suffix += f'-ram{args.physical_ram_floor_gib}-owner-authorized'
    # Never use a private screen to bypass an interrupted/unknown managed load.
    marker = guard.ROOT / 'cybertiel-managed-admission.json'
    if marker.exists():
        raise guard.GuardError('Managed CyberTiel admission requires review; preserved')
    hold = Path(r'D:\Codex\strata\gpu-hold.json')
    if hold.exists() and json.loads(hold.read_text(encoding='utf-8-sig')).get('active'):
        raise guard.GuardError('Active GPU hold preserved')
    backend_env = {k: v for k, v in os.environ.items() if k.startswith(('GGML_VK_', 'GGML_VULKAN_'))}
    if 'GGML_CPU_EXPERT_RESIDENT_MIB' in os.environ:
        raise guard.GuardError('Inherited mapped-expert cache setting is unreviewed')
    if 'CYBERTIEL_STREAM_EXPERT_RELEASE' in os.environ:
        raise guard.GuardError('Inherited expert streaming setting is unreviewed')
    if any(k != 'GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM' or v != '1' for k, v in backend_env.items()):
        raise guard.GuardError('Unreviewed inherited Vulkan override')
    sources = [Path(__file__), Path(guard.__file__), Path(sys.modules['cybertiel_model'].__file__),
               Path(sys.modules['qwen36_performance_screen'].__file__),
               Path(sys.modules['cybertiel_mtp_screen'].__file__),
                Path(sys.modules['guarded_qwen_backend'].__file__),
                Path(__file__).parent / 'verifiers/verify_intervals_v2.py']
    if clarified:
        sources += [Path(__file__).with_name(name) for name in
                    ('cybertiel_contract_candidate.py', 'experiment.py', 'compare_models.py')]
        sources += [Path(__file__).parent/'verifiers/check_context_keys.py',
                    guard.ROOT.parents[1]/'fixtures/intervals-v1.json']
    if run_vision:
        from cybertiel_vision_case import load_case, perform_vision
        visual_case, visual_image = load_case(args.vision_case)
        sources += [Path(__file__).with_name('cybertiel_vision_case.py'), args.vision_case,
                     Path(visual_case['image_path'])]
    if v2:
        fixed_plan = DOMAIN_DECLARATION / 'runtime-plan-fixed.json'
        declared_plan = json.loads(fixed_plan.read_text(encoding='utf-8'))
        # The retained run includes this observation added by guard.preflight,
        # not a launch setting. Actual preflight still runs before this load.
        observed_device = declared_plan.pop('device_preflight', None)
        if (digest(DOMAIN_REQUEST) != '454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab'
                or digest(fixed_plan) != '5c68302005129dcb5268f65503e93fd2e037698247f414f8bf41921f786e2793'
                or observed_device != 'Vulkan0: AMD Radeon RX 7900 XT (enumeration only)'
                or plans[0] != declared_plan):
            raise guard.GuardError('Domain v2 request/runtime differs from predeclaration')
        sources += [Path(domain.__file__), DOMAIN_REQUEST, fixed_plan]
    if image_floor:
        import cybertiel_visual_resolution_candidate as resolution
        if vision_floor:
            from cybertiel_vision_case import PROMPT
        declaration_path = VISION_FLOOR_DECLARATION/'candidate-predeclared.json'
        plan_path = VISION_FLOOR_DECLARATION/'runtime-plan-candidate-predeclared.json'
        if (digest(declaration_path) != '745cc29b408987e6d0f692c5cd019fe728a73ee93ec6af0313ffcffa52c8d4f7'
                or digest(plan_path) != '0fef3558101c96741c6a6dfe00c551b2b20917de6c97b6617fa6fe39b15aa4c5'):
            raise guard.GuardError('Visual floor predeclaration differs')
        floor_declaration = json.loads(declaration_path.read_text(encoding='utf-8'))
        proposed = resolution.candidate_plan(json.loads(fixed_plan.read_text(encoding='utf-8')))
        control_plan = proposed
        if rebar:
            from cybertiel_model import (cpu24_min1024_rebar_benchmark_plan,
                cpu24_min1024_rebar_none_load_benchmark_plan, cpu25_min1024_base_benchmark_plan,
                cpu25_min1024_rebar_none_load_benchmark_plan, cpu26_min1024_base_benchmark_plan,
                cpu26_min1024_rebar_none_load_benchmark_plan,
                cpu26_t12_min1024_none_load_control_plan,
                cpu26_t12_min1024_rebar_none_load_benchmark_plan,
                cpu26_t24_b12_min1024_none_load_control_plan,
                cpu26_t24_b12_min1024_rebar_none_load_benchmark_plan,
                cpu26_t16_b12_min1024_none_load_control_plan,
                cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan,
                cpu26_t16_b16_min1024_none_load_control_plan,
                cpu26_t16_b16_min1024_rebar_none_load_benchmark_plan,
                cpu27_t16_b16_min1024_none_load_control_plan,
                cpu27_t16_b16_min1024_rebar_none_load_benchmark_plan,
                cpu27_t16_b12_min1024_mmap_control_plan,
                cpu27_t16_b12_min1024_rebar_mmap_benchmark_plan,
                native_moe_cache10240_control_plan,native_moe_cache10240_rebar_plan)
            if matched_native_cache:
                control_plan=native_moe_cache10240_control_plan(config,args.native_moe_cache_mib)
                candidate=native_moe_cache10240_rebar_plan(config,args.native_moe_cache_mib)
            elif matched_cpu27_mmap:
                control_plan = cpu27_t16_b12_min1024_mmap_control_plan(config)
                candidate = cpu27_t16_b12_min1024_rebar_mmap_benchmark_plan(config)
            elif matched_cpu27_t16_b16:
                control_plan = cpu27_t16_b16_min1024_none_load_control_plan(config)
                candidate = cpu27_t16_b16_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu26_t16_b16:
                control_plan = cpu26_t16_b16_min1024_none_load_control_plan(config)
                candidate = cpu26_t16_b16_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu26_t16_b12:
                control_plan = cpu26_t16_b12_min1024_none_load_control_plan(config)
                candidate = cpu26_t16_b12_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu26_t24_b12:
                control_plan = cpu26_t24_b12_min1024_none_load_control_plan(config)
                candidate = cpu26_t24_b12_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu26_t12:
                control_plan = cpu26_t12_min1024_none_load_control_plan(config)
                candidate = cpu26_t12_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu26:
                control_plan = cpu26_min1024_base_benchmark_plan(config)
                candidate = cpu26_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_cpu25:
                control_plan = cpu25_min1024_base_benchmark_plan(config)
                candidate = cpu25_min1024_rebar_none_load_benchmark_plan(config)
            elif matched_rebar_none:
                candidate = cpu24_min1024_rebar_none_load_benchmark_plan(config)
            else:
                candidate = cpu24_min1024_rebar_benchmark_plan(config)
            candidate['argv'][candidate['argv'].index('--port')+1] = str(guard.PORT)
            normalized = copy.deepcopy(candidate)
            normalized['environment_overrides'] = control_plan['environment_overrides']
            for key in ('environment_remove', 'requires_rebar_visible_memory',
                        'benchmark_rebar_visible_memory', 'requires_rebar_none_load_mode',
                        'benchmark_rebar_none_load_mode', 'benchmark_candidate_id'):
                normalized.pop(key, None)
            if matched_none_load:
                load_mode_index = normalized['argv'].index('--load-mode')
                normalized['argv'][load_mode_index+1] = control_plan['argv'][
                    control_plan['argv'].index('--load-mode')+1]
            if (candidate.get('benchmark_rebar_visible_memory') is not True
                    or candidate.get('requires_rebar_visible_memory') is not True
                    or candidate.get('benchmark_rebar_none_load_mode',False) is not matched_none_load
                    or candidate.get('requires_rebar_none_load_mode',False) is not matched_none_load):
                raise guard.GuardError('ReBAR candidate identity or placement declaration differs')
            for key in ('benchmark_label', 'purpose', 'placement_source', 'load_mode_requested'):
                normalized[key] = control_plan[key]
            expected_rebar_base = copy.deepcopy(control_plan)
            expected_rebar_base.pop('device_preflight', None)
            if normalized != expected_rebar_base:
                raise guard.GuardError('ReBAR candidate changes more than its declared process memory policy')
            candidate['text_only'] = control_plan['text_only']
        else:
            candidate = proposed
        if (proposed != json.loads(plan_path.read_text(encoding='utf-8'))
                or {k:v for k,v in options.items() if k != 'physical_ram_floor_gib'} != floor_declaration['guard_options']
                or floor_declaration.get('candidate_id') != resolution.CANDIDATE_ID
                or digest(DOMAIN_REQUEST) != floor_declaration['fixed_code_request_sha256']):
            raise guard.GuardError('Visual floor inputs/settings differ from predeclaration')
        if vision_floor and (digest(args.vision_case) != floor_declaration['fixed_visual_case_sha256']
                or visual_case['image_sha256'] != floor_declaration['fixed_png_sha256']
                or hashlib.sha256(PROMPT.encode()).hexdigest() != floor_declaration['fixed_visual_prompt_sha256']):
            raise guard.GuardError('Visual floor image/case differs from predeclaration')
        candidate.pop('device_preflight', None)  # actual preflight rechecks before use
        if matched_memory_candidate:
            control = copy.deepcopy(control_plan)
            control.pop('device_preflight', None)
            arm_order = (NATIVE_MOE_CACHE_MATCHED_ARMS if matched_native_cache else
                         CPU27_T16_B12_REBAR_MMAP_MATCHED_ARMS if matched_cpu27_mmap else
                         CPU27_T16_B16_REBAR_NONE_MATCHED_ARMS if matched_cpu27_t16_b16 else
                         CPU26_T16_B16_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t16_b16 else
                         CPU26_T16_B12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t16_b12 else
                         CPU26_T24_B12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t24_b12 else
                         CPU26_T12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t12 else
                         CPU26_REBAR_NONE_MATCHED_ARMS if matched_cpu26 else
                         CPU25_REBAR_NONE_MATCHED_ARMS if matched_cpu25 else
                         REBAR_NONE_MATCHED_ARMS if matched_rebar_none else REBAR_MATCHED_ARMS)
            plans = [copy.deepcopy(control) if arm == 'control' else copy.deepcopy(candidate)
                     for arm in arm_order]
        else:
            plans = [candidate]
        sources += [Path(resolution.__file__), declaration_path, plan_path]
    if args.mapped_expert_cache_mib:
        from cybertiel_model import with_mapped_expert_cache, EXPERT_CACHE_ROOT
        plans = [with_mapped_expert_cache(plan) for plan in plans]
        suffix += '-cache4096-clang-omp'
        sources += [Path(__file__).parents[1]/'runtime/build_cybertiel_expert_cache.py',
                    Path(__file__).parents[1]/'runtime/patches/cybertiel_mapped_expert_cache.hpp',
                    EXPERT_CACHE_ROOT/'build-receipt.json']
    if args.expert_stream_upload:
        from cybertiel_model import with_expert_stream_upload, EXPERT_STREAM_ROOT
        plans=[with_expert_stream_upload(plan) for plan in plans];order=tuple(plan['benchmark_ubatch'] for plan in plans)
        suffix+='-stream16m-u2048-pageable'
        sources += [Path(__file__).parents[1]/'runtime/build_cybertiel_expert_stream.py',
                    Path(__file__).parents[1]/'runtime/patches/cybertiel_stream_expert_upload.hpp',
                    EXPERT_STREAM_ROOT/'build-receipt.json']
    if args.pageable_cpu_ubatch256:
        from cybertiel_model import with_pageable_cpu_ubatch256, EXPERT_STREAM_ROOT
        plans=[with_pageable_cpu_ubatch256(plan) for plan in plans];order=(256,)*4
        suffix+='-pageable-u256'
        sources += [Path(__file__).parents[1]/'runtime/build_cybertiel_expert_stream.py',
                    EXPERT_STREAM_ROOT/'build-receipt.json']
    if decode_tuning:
        from cybertiel_model import with_decode_mtp6,with_decode_full17,with_decode_mtp2,with_decode_threads24,with_decode_pmin50
        control=copy.deepcopy(plans[1]);control['benchmark_label']+='-mtp3-control'
        candidate=(with_decode_pmin50 if args.decode_pmin50 else with_decode_mtp2 if candidate_first else with_decode_full17 if args.decode_full17 else with_decode_mtp6)(plans[1])
        if args.decode_mtp2_threads24:candidate=with_decode_threads24(candidate)
        plans=[copy.deepcopy(control if arm=='control' else candidate) for arm in decode_arm_order]
        comparison_kind=f'matched_pageable_{decode_key}_'+('baab' if candidate_first else 'abba');suffix+='-decode-'+decode_key
    if prefill_tuning:
        from cybertiel_model import with_prefill_ubatch
        control=copy.deepcopy(plans[1])
        candidate=with_prefill_ubatch(control,prefill_ubatch,batch=prefill_batch)
        plans=[copy.deepcopy(control if arm=='control' else candidate) for arm in prefill_arm_order]
        order=tuple(plan['benchmark_ubatch'] for plan in plans)
        comparison_kind=f'matched_pageable_{prefill_key}_baab';suffix+='-'+prefill_key
    if u512_tuning:
        from cybertiel_model import with_prefill_ubatch,with_u512_cpu_layers
        control=with_prefill_ubatch(plans[1],512)
        candidate=with_u512_cpu_layers(control,args.u512_cpu_layers,mtp=args.u512_mtp,vision_cpu=args.u512_vision_cpu)
        plans=[copy.deepcopy(control if arm=='control' else candidate) for arm in u512_arm_order]
        order=(512,)*4
        comparison_kind=f'matched_{u512_key}_baab';suffix+='-'+u512_key
    manifest = {'mode': 'execute' if args.execute else 'plan_only_no_process_started',
        'order': list(order), 'repeat_count': 1, 'occupied_prompt_depth_requested': 8192,
        'comparison_kind': comparison_kind,
        'task': 'code-explicit', 'mode_sampling': 'coding-thinking',
        'guard_options': options, 'control_sha256': original,
        'source_sha256': {str(path): digest(path) for path in sources},
        'plans': plans, 'decision_rule': 'No promotion from one cold matched host-only screen'}
    if args.pageable_cpu_ubatch256:
        manifest['pageable_cpu_workspace']={'prefill_ubatch':256,'batch':512,
            'scope':'Both arms: allocated CPU26 experts, pageable CPU workspace; candidate-only ReBAR',
            'runtime':'Existing fixture-verified private llama.dll; original CPU/Vulkan DLLs',
            'native_evidence_required':'CPU compute buffer with no Vulkan_Host compute buffer',
            'disk_expert_streaming':False}
    if args.expert_stream_upload:
        manifest['expert_stream_upload']={'chunk_mib':16,'prefill_ubatch':2048,'batch':2048,
            'scope':'Both arms, expert CPU-to-GPU uploads only; original CPU/Vulkan numerical kernels',
            'cpu_workspace':'Pageable CPU instead of pinned Vulkan_Host; no shared-GPU guard changes',
            'release':'Synchronize GPU before hinting read-only mapped source pages reclaimable',
            'native_trace_required':True,'fixture_bytes_preserved':33619968}
    if args.mapped_expert_cache_mib:
        manifest['mapped_expert_cache'] = {'budget_mib':4096,'scope':'Both arms, completed read-only mapped CPU expert slices only',
            'runtime':'Private Clang/LLVM OpenMP CPU build; installed runtime unchanged',
            'arithmetic':'Unchanged numerical kernel source; real-model correctness still required',
            'evidence_required':'Native backend path and cache trim trace; full correctness and retirement per arm'}
    if args.physical_ram_floor_gib != 5:
        manifest['owner_authorized_policy_change'] = {
            'authorization':'Owner explicitly allowed lowering the RAM floor after the retained CPU27 RAM stops',
            'physical_ram_early_stop_gib':{'before':5,'now':args.physical_ram_floor_gib},
            'unchanged':'8GiB startup RAM/commit, 5GiB live commit, GPU reserve/shared/paging/error/ownership/timeout guards',
            'physical_ram_stop_gib':args.physical_ram_floor_gib,
            'scope':'Both arms of this explicit matched benchmark only; installed interactive policy unchanged'}
    if clarified:
        manifest['prompt_candidate'] = {'id': candidate_id,
            'control_sha256': domain.CONTROL_PROMPT_SHA256 if v2 else CONTROL_PROMPT_SHA256,
            'candidate_sha256': candidate_hash, 'registry_records': 186,
            'size_policy': 'Append exact contract without resizing registry; record new input counts'}
    expected_request = None
    if args.matched_contract_ubatch64 or matched_memory_candidate or cpu24:
        request_path = DOMAIN_REQUEST if v2 else PREDECLARED_REQUEST
        expected_request = json.loads(request_path.read_text(encoding='utf-8'))
        if hashlib.sha256(expected_request['messages'][0]['content'].encode()).hexdigest() != candidate_hash:
            raise guard.GuardError('Predeclared request identity changed')
        manifest.update(predeclared_request_sha256=digest(request_path))
    if args.matched_contract_ubatch64 or matched_memory_candidate:
        manifest.update(
            decision_rule=('Stop on ANY failed arm; require >=5% pooled and paired-geometric reasoning-inclusive decode plus faster prefill in both pairs; no automatic promotion'
                           if matched_memory_candidate else
                           'Stop on ANY failed arm; >=5% pooled AND paired-geometric reasoning-inclusive decode for screening only; no automatic promotion'),
            failure_policy='No retry/resume/replacement arms; retain unattempted positions',
            fresh_load_per_position=True)
    if matched_memory_candidate:
        arm_order = (NATIVE_MOE_CACHE_MATCHED_ARMS if matched_native_cache else
                     CPU27_T16_B12_REBAR_MMAP_MATCHED_ARMS if matched_cpu27_mmap else
                     CPU27_T16_B16_REBAR_NONE_MATCHED_ARMS if matched_cpu27_t16_b16 else
                     CPU26_T16_B16_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t16_b16 else
                     CPU26_T16_B12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t16_b12 else
                     CPU26_T24_B12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t24_b12 else
                     CPU26_T12_REBAR_NONE_MATCHED_ARMS if matched_cpu26_t12 else
                     CPU26_REBAR_NONE_MATCHED_ARMS if matched_cpu26 else
                     CPU25_REBAR_NONE_MATCHED_ARMS if matched_cpu25 else
                     REBAR_NONE_MATCHED_ARMS if matched_rebar_none else REBAR_MATCHED_ARMS)
        manifest['matched_arm_order'] = list(arm_order)
        if decode_tuning:
            manifest.update(matched_arm_order=list(decode_arm_order),
                optimization_phase='1 TPS;2 prefill deferred by owner',
                first_pair_filter='Stop after first clean pair unless candidate decode exceeds control by5%; preserve all outcomes',
                decision_rule='TPS-first: >=5% pooled and paired-geometric decode; correctness, natural stop, guards and retirement required; prefill reported, not a rejection')
        if prefill_tuning:
            manifest.update(matched_arm_order=list(prefill_arm_order),optimization_phase='2 prefill; preserve qualified decode gain',
                initial_candidate_prefill_floor_tps=1.05*QUALIFIED_PREFILL_TPS,
                initial_candidate_decode_floor_tps=QUALIFIED_DECODE_TPS,
                initial_candidate_filter='Candidate first: complete correct >=420.465prefillTPS and >=56.000decodeTPS before fresh controls; unpaired pilot is not acceptance',
                first_pair_filter='Require >=5% faster prefill and no decode regression before spending the second pair',
                decision_rule='>=5% pooled and paired-geometric prefill; faster prefill in both pairs; no pooled or paired-geometric decode regression; correctness, guards, exact request and retirement mandatory')
    if run_vision:
        manifest.update(vision_case=visual_case, task_order=['frozen_code', 'predeclared_menu_hud'],
            decision_rule='Both assertions, natural stops and clean guarded retirement required; no promotion',
            failure_policy='Stop on first failure; retain unattempted phase; no retries',
            vision_request_recipe='Exact coding request + generated final code answer + fixed image/PROMPT; same sampler/template/output cap')
    if vision_floor:
        manifest['visual_resolution_candidate'] = {'id': resolution.CANDIDATE_ID,
            'canonical_plan_sha256': resolution.CANDIDATE_PLAN_SHA256,
            'minimum_actual_image_tokens': 1024, 'native_request_evidence_required': True}
    if rebar:
        manifest['rebar_memory_candidate'] = {'id':(
                f'native-moe-cache{args.native_moe_cache_mib}-v2-vision-min1024-rebar-v1' if matched_native_cache else
                'cpu27-t16-b12-v2-vision-min1024-rebar-mmap-v1' if matched_cpu27_mmap else
                'cpu26-t12-v2-vision-min1024-rebar-none-load-v1' if matched_cpu26_t12 else
                'cpu26-t16-b12-v2-vision-min1024-rebar-none-load-v1' if matched_cpu26_t16_b12 else
                'cpu26-t16-b16-v2-vision-min1024-rebar-none-load-v1' if matched_cpu26_t16_b16 else
                'cpu27-t16-b16-v2-vision-min1024-rebar-none-load-v1' if matched_cpu27_t16_b16 else
                'cpu26-t24-b12-v2-vision-min1024-rebar-none-load-v1' if matched_cpu26_t24_b12 else
                'cpu26-v2-vision-min1024-rebar-none-load-v1' if matched_cpu26 else
                'cpu25-v2-vision-min1024-rebar-none-load-v1' if matched_cpu25 else
                'cpu24-v2-vision-min1024-rebar-none-load-v1' if matched_rebar_none else
                'cpu24-v2-vision-min1024-rebar-visible-memory-v1'),
            'capability_probe':'C:\\Windows\\system32\\vulkaninfo.exe --text',
            'required_memory_properties':['DEVICE_LOCAL','HOST_VISIBLE','HOST_COHERENT'],
            'scope':'remove GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM only from this owned candidate process',
            'cpu_gate_up_layers':27 if (matched_cpu27_t16_b16 or matched_cpu27_mmap) else 26 if (matched_cpu26 or matched_cpu26_t12 or matched_cpu26_t24_b12 or matched_cpu26_t16_b12 or matched_cpu26_t16_b16) else 25 if matched_cpu25 else 24,
            'cpu_threads':16 if (matched_cpu26_t16_b12 or matched_cpu26_t16_b16 or matched_cpu27_t16_b16 or matched_cpu27_mmap) else 24 if matched_cpu26_t24_b12 else 12 if matched_cpu26_t12 else 8,
            'cpu_batch_threads':16 if (matched_cpu26_t16_b16 or matched_cpu27_t16_b16) else 12 if (matched_cpu26_t16_b12 or matched_cpu26_t24_b12 or matched_cpu26_t12 or matched_cpu27_mmap) else 8,
            'load_mode':'none' if matched_none_load else 'mmap',
            'load_mode_hypothesis':'pinned llama.cpp warns mmap with CPU tensor overrides may be slower'
                if matched_none_load else None,
            'resource_guards_unchanged':args.physical_ram_floor_gib == 5}
        if matched_native_cache:
            manifest['rebar_memory_candidate'].update(cpu_gate_up_layers=40,cpu_threads=16,cpu_batch_threads=12,
                native_gpu_expert_cache_mib=args.native_moe_cache_mib,operation_offload=True,
                cache_eligibility='Main layers0-39 gate/up/down host-backed; MTP40 stays GPU; native SLRU GPU cache')
    if args.decode_mtp6:
        manifest['decode_candidate']={'id':'cpu27-t16-b12-pageable-u256-rebar-mtp6-v1',
            'control':'Qualified CPU26/MTP3/ReBAR/pageable256',
            'candidate':'CPU27/MTP6/ReBAR/pageable256',
            'memory_tradeoff':'Move layer26 gate/up301989888bytes GPU->CPU to offset extra recurrent states',
            'unchanged':'Quantization, all experts, context131072, Q8 target/draft, sampler, V2 request, batch512/ubatch256, threads16/12 and all guards'}
        manifest['rebar_memory_candidate']['scope']='Capability-verified ReBAR enabled in BOTH arms; no memory-policy difference'
        manifest['pageable_cpu_workspace']['scope']='Both arms pageable256/ReBAR; candidate-only CPU27 placement and MTP6'
    if args.decode_full17:
        manifest['decode_candidate']={'id':'cpu17-full-t16-b12-pageable-u256-rebar-mtp3-v1',
            'control':'Qualified CPU26 gate/up/MTP3/ReBAR/pageable256',
            'candidate':'CPU17 gate/up/down/MTP3/ReBAR/pageable256',
            'memory_tradeoff':'434MiB additional expert weights CPU-resident, same reduction in GPU model weights',
            'mechanism':'Fewer CPU/GPU layer boundaries and smaller intermediate transfers; no experts removed',
            'unchanged':'Quantization, all experts, context131072, Q8 target/draft, sampler, V2 request, MTP3, batch512/ubatch256, threads16/12 and all guards'}
        manifest['rebar_memory_candidate']['scope']='Capability-verified ReBAR enabled in BOTH arms; no memory-policy difference'
        manifest['pageable_cpu_workspace']['scope']='Both arms pageable256/ReBAR/MTP3; candidate-only complete-expert CPU17 placement'
    if candidate_first:
        manifest['decode_candidate']={'id':'cpu26-t16-b12-pageable-u256-rebar-mtp2-v1',
            'control':'Qualified CPU26/MTP3/ReBAR/pageable256',
            'candidate':'Same exact plan, MTP maximum draft length2 instead of3',
            'unchanged':'Quantization, every expert/placement, context131072, Q8 target/draft, sampler, V2 request/output cap, batch512/ubatch256, threads16/12 and all guards'}
        manifest['initial_candidate_floor_tps']=58.8
        manifest['initial_candidate_filter']='Candidate first; require >=58.8TPS (5% over qualified56TPS) before spending a fresh control; unpaired result is not acceptance'
        manifest['rebar_memory_candidate']['scope']='Capability-verified ReBAR enabled in BOTH arms'
        manifest['pageable_cpu_workspace']['scope']='Both arms CPU26/pageable256/ReBAR; only MTP max2 versus3 differs'
        if args.decode_mtp2_threads24:
            manifest['decode_candidate'].update(id='cpu26-t24-b12-pageable-u256-rebar-mtp2-v1',
                candidate='MTP max2 plus24 decode workers;12 prefill workers retained',
                unchanged='Quantization, all experts/placement, context131072, Q8 target/draft, sampler, V2 request/output allowance, batch512/ubatch256,12 prefill workers and all guards')
            manifest['pageable_cpu_workspace']['scope']='Both arms CPU26/pageable256/ReBAR; candidate-only MTP2/24 decode workers'
        if args.decode_pmin50:
            manifest['decode_candidate'].update(id='cpu26-t16-b12-pageable-u256-rebar-mtp3-pmin50-v1',
                candidate='Native MTP3 draft confidence floor0.5 instead of0.0; target sampler unchanged',
                unchanged='Quantization, all experts/placement, context131072, Q8 target/draft, target sampler, V2 request/output allowance, MTP max3, batch512/ubatch256,16/12 workers and all guards')
            manifest['pageable_cpu_workspace']['scope']='Both arms CPU26/pageable256/ReBAR/MTP3; candidate-only draft confidence floor0.5'
    if prefill_tuning:
        manifest['prefill_candidate']={'id':candidate['benchmark_candidate_id'],
            'control':'Qualified CPU26/t16-b12/MTP3/ReBAR/pageable256',
            'candidate':f'Target ubatch256->{prefill_ubatch}; logical batch512->{prefill_batch}',
            'admission':'Actual guarded startup and prompt allocations; historical headroom is not admission',
            'unchanged':'UD-Q4_K_XL, every expert/placement, context131072, Q8 target/draft caches, MTP3, sampler, fixed request/output cap,16/12 workers, runtime files and all resource guards'}
        manifest['rebar_memory_candidate']['scope']='Capability-verified ReBAR enabled in BOTH arms; no memory-policy difference'
        manifest['pageable_cpu_workspace'].update(prefill_ubatch=list(order),
            scope=f'Both arms allocated CPU26/pageable/ReBAR/MTP3; candidate-only target ubatch{prefill_ubatch}')
        if args.prefill_aligned384:
            manifest['prefill_candidate']['mechanism']='Batch768 is two full384 microbatches instead of batch512 split384+128; keep the admitted384 workspace, not the RAM-stopped512 workspace'
            manifest['pageable_cpu_workspace']['batch']=[768,512,512,768]
    if u512_tuning:
        manifest.update(matched_arm_order=list(u512_arm_order),objective_decode_tps=70,
            optimization_phase='Further TPS from the qualified59.845/542.565 winner; preserve prefill',
            initial_candidate_decode_floor_tps=1.05*U512_DECODE_TPS,
            initial_candidate_prefill_floor_tps=U512_PREFILL_TPS,
            initial_candidate_filter='Complete correct candidate>=62.838decodeTPS and>=542.565prefillTPS before spending fresh controls',
            first_pair_filter='Require5% faster decode and no prefill regression before the second pair',
            decision_rule='>=5% pooled/paired-geometric decode and no pooled/paired-geometric prefill regression;70TPS target recorded separately; all quality/resource/retirement gates unchanged')
        manifest['decode_candidate']={'id':candidate['benchmark_candidate_id'],
            'control':'Qualified CPU26/t16-b12/MTP3/ReBAR/pageable512',
            'candidate':f'CPU gate/up layers0-{args.u512_cpu_layers-1}; layers{args.u512_cpu_layers}-25 move to GPU; MTP max{args.u512_mtp}',
            'weight_movement_bytes':(26-args.u512_cpu_layers)*301989888,
            'unchanged':'UD-Q4_K_XL, every expert, real integrated MTP, context131072, Q8 target/draft, batch512/ubatch512,16/12 workers, fixed sampler/request/output cap, runtime files and all guards'}
        manifest['rebar_memory_candidate']['scope']='ReBAR enabled in BOTH arms; candidate-only expert placement'
        manifest['pageable_cpu_workspace'].update(prefill_ubatch=512,
            scope=f'Both arms pageable512/ReBAR; candidate CPU-to-GPU expert movement and MTP max{args.u512_mtp}')
        if args.u512_vision_cpu:
            manifest['cpu_vision_tradeoff']={'owner_approved':True,'precision':'Same BF16 projector, not quantized or disabled',
                'placement':'Candidate CPU; control Vulkan0','expected_cost':'Potentially slower image encoding; report measured latency',
                'required':'Existing real-image assertion and >=1024 actual native image tokens in every arm'}
    if not args.execute:
        print(json.dumps(manifest, indent=2)); return
    # No build/download, new weights, profile edits or service shutdowns.
    for drive in ('C:\\', 'D:\\'):
        reserve = 15*guard.GIB + (128*2**20 if drive.startswith('D') else 0)
        if guard.psutil.disk_usage(drive).free < reserve:
            raise guard.GuardError('Storage floor unavailable on '+drive)
    from run import toronto_stamp
    stamp = toronto_stamp()
    output = guard.ROOT.parents[1] / stamp[:10] / (stamp+'_'+datetime.datetime.now().strftime('%f')+suffix)
    output.mkdir(parents=True, exist_ok=False)
    arms = []
    try:
        (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        if expected_request is not None:
            (output/'request-predeclared.json').write_text(json.dumps(expected_request, indent=2)+'\n', encoding='utf-8')
        write_summary(output, manifest, arms)
        print('Host-only bounded screen: '+str(output), flush=True)
        for position, plan in enumerate(plans, 1):
            ubatch = plan['benchmark_ubatch']
            label = plan.get('benchmark_label', f'ubatch{ubatch}')
            arm_output = output / f'{position:02d}-{label}'
            arm_output.mkdir()
            record = {'ubatch': ubatch, 'label': label, 'position': position, 'status': 'preflight',
                      'output': str(arm_output), 'measurements': []}
            if args.expert_stream_upload:record['requires_expert_stream_upload']=True
            if args.pageable_cpu_ubatch256:record['requires_pageable_cpu_workspace']=True
            if prefill_tuning or u512_tuning:
                record['required_target_ubatch']=ubatch
                record['required_target_batch']=int(plan['argv'][plan['argv'].index('--batch-size')+1])
            if matched_memory_candidate:
                candidate_arm = ('rebar_native_moe_cache' if matched_native_cache else
                                 'rebar_mmap_cpu27_t16_b12' if matched_cpu27_mmap else
                                 'rebar_none_cpu27_t16_b16' if matched_cpu27_t16_b16 else
                                 'rebar_none_cpu26_t16_b16' if matched_cpu26_t16_b16 else
                                 'rebar_none_cpu26_t16_b12' if matched_cpu26_t16_b12 else
                                 'rebar_none_cpu26_t24_b12' if matched_cpu26_t24_b12 else
                                 'rebar_none_cpu26_t12' if matched_cpu26_t12 else
                                 'rebar_none_cpu26' if matched_cpu26 else
                                 'rebar_none_cpu25' if matched_cpu25 else
                                 'rebar_none' if matched_rebar_none else 'rebar')
                record['arm'] = candidate_arm if (
                    plan.get('requires_rebar_visible_memory') is True and
                    plan.get('requires_rebar_none_load_mode',False) is matched_none_load
                ) else 'control'
                if decode_tuning:record['arm']=decode_arm_order[position-1]
                if prefill_tuning:record['arm']=prefill_arm_order[position-1]
                if u512_tuning:record['arm']=u512_arm_order[position-1]
            if run_vision:
                record['vision'] = {'status': 'not_attempted', 'correct': False}
                if args.u512_vision_cpu:
                    record['requires_code_and_vision']=True
                    record['required_vision_backend']='CPU' if plan.get('benchmark_u512_vision_cpu') else 'Vulkan0'
            if vision_floor:
                record['image_token_allocation'] = {'status': 'not_attempted', 'qualified': False}
            arms.append(record)
            write_summary(output, manifest, arms)
            try:
                guard.preflight(plan)
                if v2 and plan.get('device_preflight') != observed_device:
                    raise guard.GuardError('Domain v2 device differs from predeclaration')
                if plan.get('requires_rebar_visible_memory'):
                    record['rebar_memory_capability'] = plan['rebar_memory_capability']
            except BaseException as error:
                record.update(status='preflight_blocked', reason=str(error), spawn_attempted=False)
                raise

            def run_case():
                rows = perform(arm_output, NATIVE, 1, 8192, task='code-explicit', mode='coding-thinking',
                                port=guard.PORT, code_verifier=verify_code,
                                prompt_candidate=candidate_id if clarified else None, expected_request=expected_request)
                if v2:
                    problem = coding_measurement_error(rows[0], candidate_id, candidate_hash)
                    if problem:raise RuntimeError('Coding qualification failed before vision: '+problem)
                if run_vision:
                    code_request = json.loads((arm_output/'request-1.json').read_text(encoding='utf-8'))
                    native_log = arm_output/'stderr.log'
                    log_offset = native_log.stat().st_size if vision_floor else None
                    try:
                        perform_vision(arm_output/'vision', code_request, rows[0], visual_case, visual_image, guard.PORT)
                    finally:
                        if vision_floor:
                            from cybertiel_vision_case import image_token_evidence
                            visual_measurement = arm_output/'vision/measurement.json'
                            visual_row = json.loads(visual_measurement.read_text(encoding='utf-8')) if visual_measurement.exists() else {}
                            with native_log.open('rb') as stream:
                                stream.seek(log_offset);tail = stream.read(8*2**20+1)
                            if len(tail) > 8*2**20:raise guard.GuardError('Bounded visual evidence log limit')
                            evidence = image_token_evidence(tail.decode(errors='replace'), visual_row.get('timings', {}).get('prompt_n'))
                            evidence['log_offset_bytes'] = log_offset
                            (arm_output/'vision/image-token-evidence.json').write_text(json.dumps(evidence, indent=2)+'\n', encoding='utf-8')
                    if vision_floor and not evidence['qualified']:
                        raise RuntimeError('Actual image-token allocation unqualified; no retry')
                return rows

            from cybertiel_model import environment_for_plan
            environment = environment_for_plan(plan)
            report = guard.run_guard(plan, arm_output, ready_action=run_case,
                                     environment=environment, sample_limit=4096, **options)
            for key in ('status', 'reason', 'spawn_attempted', 'retired', 'retirement_error',
                        'telemetry_worker_retired', 'action_worker_retired', 'host_extrema',
                         'ready_seconds', 'allocations', 'telemetry_errors'):
                if key in report: record[key] = report[key]
            measurement = arm_output / 'measurements.json'
            if measurement.exists(): record['measurements'] = json.loads(measurement.read_text())
            if args.expert_stream_upload:
                record['expert_stream_upload_evidence']='cybertiel expert streaming:16MiB chunks, synchronize then release read-only mapped source pages' in (arm_output/'stderr.log').read_text(errors='replace')
            if args.pageable_cpu_ubatch256:
                native=(arm_output/'stderr.log').read_text(errors='replace')
                record['pageable_cpu_workspace_evidence']=bool(re.search(r'I sched_reserve:\s+CPU compute buffer size',native)) and not bool(re.search(r'I sched_reserve:\s+Vulkan_Host compute buffer size',native))
                if prefill_tuning or u512_tuning:
                    observed=re.search(r'I llama_context:\s+n_ubatch\s+=\s+(\d+)',native)
                    record['target_ubatch_evidence']=int(observed.group(1)) if observed else None
                    observed=re.search(r'I llama_context:\s+n_batch\s+=\s+(\d+)',native)
                    record['target_batch_evidence']=int(observed.group(1)) if observed else None
            if run_vision:
                visual_result = arm_output/'vision/measurement.json'
                if visual_result.exists(): record['vision'] = json.loads(visual_result.read_text(encoding='utf-8'))
                if vision_floor:
                    allocation_path = arm_output/'vision/image-token-evidence.json'
                    if allocation_path.exists():record['image_token_allocation'] = json.loads(allocation_path.read_text(encoding='utf-8'))
                record['code_and_vision_passed'] = (report.get('status') == 'bounded_inference_completed'
                    and report.get('retired') is True and not report.get('retirement_error')
                    and not report.get('telemetry_errors')
                    and report.get('telemetry_worker_retired') is True and report.get('action_worker_retired') is True
                    and len(record['measurements']) == 1 and record['measurements'][0].get('correct') is True
                    and record['vision'].get('correct') is True
                    and (not vision_floor or record['image_token_allocation'].get('qualified') is True))
                if args.u512_vision_cpu:
                    observed=re.search(r'I clip_ctx:\s+CLIP using (\S+) backend',native)
                    record['vision_backend_evidence']=observed.group(1) if observed else None
            if args.matched_contract_ubatch64 or v2:
                saved_request = arm_output/'request-1.json'
                record['request_matches_predeclaration'] = (saved_request.exists() and
                    json.loads(saved_request.read_text(encoding='utf-8')) == expected_request)
                manifest['installed_files_unchanged'] = all(digest(Path(path)) == value for path, value in original.items())
            write_summary(output, manifest, arms)
            print(json.dumps({**{key: value for key, value in record.items()
                                if key not in ('measurements', 'allocations', 'vision')},
                'vision_outcome': {key: record.get('vision', {}).get(key) for key in
                    ('status', 'correct', 'request_id', 'wall_seconds', 'timings', 'error')},
                'measurement_outcomes': [{key: row.get(key) for key in
                    ('request_id', 'correct', 'ordered_retrieval_correct', 'wall_seconds', 'timings')}
                    for row in record['measurements']]}), flush=True)
            candidate_arm = ('rebar_native_moe_cache' if matched_native_cache else
                             'rebar_mmap_cpu27_t16_b12' if matched_cpu27_mmap else
                             'rebar_none_cpu27_t16_b16' if matched_cpu27_t16_b16 else
                             'rebar_none_cpu26_t16_b16' if matched_cpu26_t16_b16 else
                             'rebar_none_cpu26_t16_b12' if matched_cpu26_t16_b12 else
                             'rebar_none_cpu26_t24_b12' if matched_cpu26_t24_b12 else
                             'rebar_none_cpu26_t12' if matched_cpu26_t12 else
                             'rebar_none_cpu26' if matched_cpu26 else
                             'rebar_none_cpu25' if matched_cpu25 else
                              'rebar_none' if matched_rebar_none else 'rebar')
            if decode_tuning:candidate_arm=decode_key
            if prefill_tuning:candidate_arm=prefill_key
            if u512_tuning:candidate_arm=u512_key
            arm_error = (matched_rebar_arm_error(record,candidate_id,candidate_hash,candidate_arm)
                         if matched_memory_candidate else
                         matched_arm_error(record,candidate_id,candidate_hash) if args.matched_contract_ubatch64 else None)
            if ((args.matched_contract_ubatch64 or matched_memory_candidate) and
                    (arm_error is not None or not manifest['installed_files_unchanged'])) or not can_continue(report):
                break  # Unknown/native/ownership failures are never replayed.
            if u512_tuning and len(arms) in (1,2):
                rejection=u512_speed_rejection(arms,u512_key)
                if rejection:
                    manifest['u512_candidate_rejection']=rejection
                    break
            if prefill_tuning and len(arms) in (1,2):
                rejection=prefill384_rejection(arms,prefill_key)
                if rejection:
                    manifest['prefill_candidate_rejection']=rejection
                    break
            if candidate_first and len(arms)==1 and record['measurements'][0]['timings']['predicted_per_second']<manifest['initial_candidate_floor_tps']:
                manifest['initial_candidate_rejection']='Below58.8TPS screen floor; no fresh control spent; not a matched performance verdict'
                break
            if decode_tuning and len(arms)==2:
                rates={arm['arm']:arm['measurements'][0]['timings']['predicted_per_second'] for arm in arms}
                if rates[decode_key]<1.05*rates['control']:
                    manifest['first_pair_rejection']='Decode gain below5%; no second pair spent'
                    break
    finally:
        after = {path: digest(Path(path)) for path in original}
        manifest['installed_files_unchanged'] = after == original
        # Preserve earlier arms even on preflight, measurement or finalization failure.
        write_summary(output, manifest, arms)
        if after != original:
            raise guard.GuardError('Installed configuration changed during screen; preserved, not restored')
        print('Retained results: '+str(output / 'summary.json'), flush=True)


if __name__ == '__main__':
    main()
