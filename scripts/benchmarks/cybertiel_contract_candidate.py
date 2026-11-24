"""Predeclared prompt-only contract clarification; never loads or calls a model.

This is a new workload treatment, not a replacement for frozen prompts/oracles
or evidence of a runtime speedup. Only the explicit scoped host selector enables it.
"""
import hashlib

CANDIDATE_ID = 'interval-contract-separation-v1'
CONTROL_PROMPT_SHA256 = 'd3efa13ce665ea1b5919ecff1ab6633aa0926e06a3ae5a564fdcd33517e99ea8'
CANDIDATE_PROMPT_SHA256 = '7fb47d8f96c71d029f9d8dd57f8d71d1c1f97d7abc79dcd1f12c55665b1997c5'
CONTRACT_SUFFIX = (
    '\nContract clarification: keep the two endpoint conventions separate. '
    'merge_intervals uses CLOSED intervals with start <= end, so a single-point '
    'interval is valid and must not be discarded. subtract_intervals uses '
    'HALF-OPEN interval unions: overlapping or duplicate base/cut intervals must '
    'not produce overlapping or duplicate result pieces, and empty half-open '
    'pieces are omitted. Preserve every original requirement. Return only Python code.'
)


def candidate_prompt(control):
    if hashlib.sha256(control.encode('utf-8')).hexdigest() != CONTROL_PROMPT_SHA256:
        raise ValueError('Contract candidate requires the exact audited control prompt')
    prompt = control + CONTRACT_SUFFIX
    if hashlib.sha256(prompt.encode('utf-8')).hexdigest() != CANDIDATE_PROMPT_SHA256:
        raise ValueError('Contract candidate differs from its predeclared content')
    return prompt
