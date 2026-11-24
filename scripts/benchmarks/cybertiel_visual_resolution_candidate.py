"""Declaration only: grounding image-token floor; never loads or calls a model.

Exact CPU24 control required. Prompt, original PNG, references and guards stay
unchanged; increased visual compute may cost memory/time and is not qualified.
"""
import copy
import hashlib
import json

CANDIDATE_ID = 'cpu24-v2-vision-min1024-baseguard-v2'
CONTROL_PLAN_SHA256 = 'c1977467beb00153e9f8791036ad1f3a4600403c33eaea3024fa934500545da9'
CANDIDATE_PLAN_SHA256 = '1e5189d3d86f4570dc091c78d114400e9368a5605aa0f793d674c19f7896fb73'


def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def candidate_plan(control):
    if plan_digest(control) != CONTROL_PLAN_SHA256:
        raise ValueError('Vision floor requires the exact audited CPU24/noop plan')
    plan = copy.deepcopy(control)
    args = plan['argv']
    index = args.index('--host')
    args[index:index] = ['--image-min-tokens', '1024']
    if plan_digest(plan) != CANDIDATE_PLAN_SHA256:
        raise ValueError('Vision floor differs from its predeclaration')
    return plan
