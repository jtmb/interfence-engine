"""Common generation condition for the still-disabled Host-RAM comparison."""

REASONING_BUDGET = 6144
REASONING_FLAG = "--reasoning-budget"


def comparison_argv(argv):
    """Add the reviewed common condition without changing the frozen request."""
    if any(
        arg == REASONING_FLAG or arg.startswith(REASONING_FLAG + "=") for arg in argv
    ):
        raise ValueError("Comparison base recipe already sets a reasoning budget")
    return [*argv, REASONING_FLAG, str(REASONING_BUDGET)]


def verify_comparison_argv(argv):
    if argv.count(REASONING_FLAG) != 1 or argv[argv.index(REASONING_FLAG) + 1 :] != [
        str(REASONING_BUDGET)
    ]:
        raise ValueError("Comparison plan does not carry the pinned reasoning budget")
