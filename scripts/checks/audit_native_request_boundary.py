"""Read native source status handling; no server launch or runtime mutation."""
import hashlib


def window(text,anchor,extent):
    if text.count(anchor)!=1:raise ValueError('Exact native request-boundary source anchor differs')
    at=text.index(anchor);return text[at:at+extent],text[:at].count('\n')+1


def analyze(context_raw,server_raw):
    context=context_raw.decode();server=server_raw.decode()
    core,core_line=window(context,'const auto * res = process_ubatch(ubatch, ctx_type_to_graph_type(cparams.ctx_type), mctx.get(), status);',1800)
    http,http_line=window(server,'if (ret < -1) {',1800)
    for fragment in ('memory->seq_rm(s, pos_min[s], -1);', 'case GGML_STATUS_ABORTED:      return  2;', 'case GGML_STATUS_ALLOC_FAILED: return -2;'):
        if fragment not in core:raise ValueError('Native decode cleanup/status mapping changed: '+fragment)
    for fragment in ('err = "Compute error.";','TODO: handle ret == 2 (abort)', 'send_error(slot, err);','slot.release();','slot.prompt_clear();','throw std::runtime_error(err);'):
        if fragment not in http:raise ValueError('Native server failure handling changed: '+fragment)
    return dict(state='source_gate_refused_not_live_HTTP_qualification',context_source_sha256=hashlib.sha256(context_raw).hexdigest(),server_source_sha256=hashlib.sha256(server_raw).hexdigest(),
        context_line=core_line,server_line=http_line,context_excerpt=core,server_excerpt=http,
        allocation_status_maps_to_decode_minus2=True,server_negative_compute_error_clears_processing_prompt_state=True,
        native_abort_code2_server_handling_implemented=False,pressure_can_be_promoted_as_safe_backpressure=False,
        limits='Read-only source evidence, not execution of deployed HTTP/server behavior or attribution of original ejections. Require request-scoped error/retry/lease/state qualification before routing a sparse model; do not map transient admission refusal to this fatal compute path.')
