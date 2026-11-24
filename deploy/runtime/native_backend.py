"""Run the pinned upstream server with the reviewed Windows telemetry backport."""
import os
import sys

from amd_windows import _AmdWindows
from serve import telemetry

original_reader = telemetry.gpu_reader


def gpu_reader(index=0, amd=False):
    return _AmdWindows(index) if os.name == 'nt' and amd else original_reader(index, amd)


telemetry.gpu_reader = gpu_reader

if __name__ == '__main__':
    from serve.server import main
    sys.exit(main())
