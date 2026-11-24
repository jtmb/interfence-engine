"""Declaration only: a distinct public-domain clarification, never inference.

Existing frozen recipes and interval-contract-separation-v1 remain unchanged.
This new workload cannot establish a runtime speedup against a different prompt.
"""
import hashlib

CANDIDATE_ID = 'interval-continuous-domain-v2'
CONTROL_PROMPT_SHA256 = '7fb47d8f96c71d029f9d8dd57f8d71d1c1f97d7abc79dcd1f12c55665b1997c5'
CANDIDATE_PROMPT_SHA256 = 'f3286d42023b536b820c3434e3e893f835b610d6ffdf16f30fd8717364333350'
DOMAIN_SUFFIX = (
    '\nDomain clarification for merge_intervals: intervals are continuous spans of the real number line '
    'with integer-valued endpoints, not sets of lattice points. Touching means sharing an endpoint. '
    'Preserve every positive gap between intervals; consecutive integer endpoint values do not make '
    'separated intervals touch. Keep all previous requirements for both functions.'
)


def candidate_prompt(control):
    if hashlib.sha256(control.encode('utf-8')).hexdigest() != CONTROL_PROMPT_SHA256:
        raise ValueError('Domain candidate requires the exact audited v1 prompt')
    prompt = control + DOMAIN_SUFFIX
    if hashlib.sha256(prompt.encode('utf-8')).hexdigest() != CANDIDATE_PROMPT_SHA256:
        raise ValueError('Domain candidate differs from its predeclaration')
    return prompt
