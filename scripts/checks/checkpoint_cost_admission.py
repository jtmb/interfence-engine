"""Read-only visible-copy planning from explicit tensor metadata, never allocation."""


def plan_visible_copies(tensors, *, tensor_limit, group_limit, verification_copies=1):
    for value in (tensor_limit, group_limit):
        if type(value) is not int or not 0 < value <= 2**63-1:
            raise ValueError('Explicit positive byte limits required')
    if type(verification_copies) is not int or not 0 <= verification_copies <= 2:
        raise ValueError('Bounded verification copy count required')
    if not isinstance(tensors, list) or not 0 < len(tensors) <= 1024:
        raise ValueError('Explicit bounded tensor metadata required')
    total = 0
    oversized = []
    for item in tensors:
        size, count = item['bytes'], item.get('count', 1)
        if type(size) is not int or type(count) is not int or not 0 < size <= 2**63-1 or not 0 < count <= 4096:
            raise ValueError('Tensor extent/count refused')
        if size * count * (1 + verification_copies) > 2**63-1 - total:
            raise ValueError('Visible payload arithmetic overflow')
        total += size * count * (1 + verification_copies)
        if size > tensor_limit:
            oversized.append({'owner': item['owner'], 'bytes': size, 'count': count})
    return {'known_tensor_visible_copy_bytes': total,
            'oversized_tensor_groups': oversized,
            'known_payload_exceeds_group_limit': total > group_limit,
            'known_tensor_copies_fit_limits': not oversized and total <= group_limit,
            'full_snapshot_admitted': False,
            'metadata_outputs_sampler_and_allocator_costs_included': False,
            'live_host_commitment_or_savings_measured': False}
