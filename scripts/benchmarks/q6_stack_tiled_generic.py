"""Force the generic four-warp table in the combined tiled fixture."""
from q6_stack_tiled import generate as base


def generate(source, bank_source, convert_source):
    text = base(source, bank_source, convert_source)
    old = "get_device_table_id(device.cc)"
    if text.count(old) != 1:
        raise ValueError("Unexpected table selection")
    return text.replace(old, "MMVQ_PARAMETERS_GENERIC")
