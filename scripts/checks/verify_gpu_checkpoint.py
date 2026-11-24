"""Explicit quiescent GPU transaction qualification, using the owned GPU runner."""
import math
import verify_gpu_mtp as runner


def validate_frame(frame):
    if frame.get('state')!='passed_GPU_quiescent_checkpoint_synthetic_not_server_recovery' or frame.get('absolute_tolerance')!=0.002:raise ValueError('GPU checkpoint identity/numeric gate changed')
    for name in ('inflight_Vulkan_cancellation_qualified','unknown_transfer_recovery_qualified','server_request_recovery_qualified','runtime_retry_installed','real_registered_model_loaded','default_CPU_device_support_enabled'):
        if frame.get(name) is not False:raise ValueError('Unsupported qualification claim: '+name)
    expected={'exact_GPU_continuation_components':13056,'CPU_numeric_components':13056,'candidate_components':180,'accepted_row_components':256,'resumed_draft_tokens':6,'partial_draft_tokens_removed':2,'restored_groups':3,'successful_microbatches_before_cancel':3,'owned_quiescent_cancel_returns':3,'active_cancel_restore_refusals':3,'consumed_replay_refusals':3,'wrong_owner_refusals':4,'late_capture_refusals':2,'injected_partial_transfer_poisoned_contexts':2,'poisoned_decode_refusals':2}
    for name,value in expected.items():
        if frame.get(name)!=value:raise ValueError('Incomplete device transaction evidence: '+name)
    if frame.get('boundary_accounting_changes')!=0:raise ValueError('Boundary counted unexecuted work')
    if not math.isfinite(frame.get('max_absolute_error',math.inf)) or not 0<=frame['max_absolute_error']<=0.002:raise ValueError('CPU numeric comparison failed')
    for name in ('tracked_visible_payload_bytes','checked_initial_owned_bytes'):
        if type(frame.get(name)) is not int or not 0<frame[name]<=4*2**20:raise ValueError('Unbounded observed checkpoint payload')
    for name in ('target_GPU_nodes','draft_GPU_nodes'):
        if type(frame.get(name)) is not int or frame[name]<=0:raise ValueError('Missing actual GPU execution')
    packed=0
    for name in ('target_packed_records','draft_packed_records'):
        rows=frame.get(name)
        if not isinstance(rows,list) or not 0<len(rows)<=512:raise ValueError('Missing bounded actual prequant rows')
        for row in rows:
            actual=row.get('packed')
            if not isinstance(actual,list) or any(type(v) is not int or not 0<=v<=255 for v in actual) or bytes(actual)!=runner.quantize_row(row['input']):raise ValueError('Exact actual-input Q8 gate failed')
            packed+=len(actual)
    if packed!=frame.get('exact_packed_bytes'):raise ValueError('Packed-byte evidence count changed')
    return {'exact_GPU_continuation_components':13056,'CPU_numeric_components':13056,'independent_exact_actual_input_Q8_bytes':packed,'unchanged_tolerance':0.002,'quiescent_boundary_only':True}


def main():
    runner.main(profile={'built_state':'built_GPU_quiescent_checkpoint_fixture_not_server_recovery','passed_state':'passed_owned_GPU_quiescent_checkpoint_synthetic_not_server_recovery','validate':validate_frame,'environment':{'STRATA_GPU_CHECKPOINT_FIXTURE':'1'}})


if __name__=='__main__':main()
