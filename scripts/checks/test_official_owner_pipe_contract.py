"""Windows owner-pipe contract for the official controller's ``--owner-fd``.

The official server (``serve/server.py`` of the installed Strata candidate)
turns an inherited pipe on descriptor 0 into a parent-loss guard: a daemon
thread reads until EOF and then interrupts the main thread.  On Windows the
runtime host passes the pipe as the server's standard input and keeps the only
write handle (``strata_control/runtime.py``: ``--owner-fd 0``), because Windows
``subprocess`` has no ``pass_fds``.

This check pins the operating-system contract that guard depends on, without
importing or launching the installed server, binding a port or touching a
model:

* descriptor 0 of a child started with ``stdin=PIPE`` is a FIFO, and a read
  returns EOF as soon as the last write handle closes;
* with ``close_fds=True`` (the default) an unrelated inheritable handle is NOT
  inherited - only the standard handles are;
* a detached broker can hold the only writer (``DuplicateHandle``), so the app
  can drop its copy and a restarted app can later ask the broker to close it;
  the owned server then sees EOF, and a bystander process is unaffected.

Every child is this same file run with a role argument, is started with a
hidden console, and is ended only through its exact ``Popen`` object.

Run: ``python -B scripts/checks/test_official_owner_pipe_contract.py``
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import threading
import time
import unittest

WINDOWS = os.name == "nt"
HERE = os.path.abspath(__file__)
INTERPRETER = [sys.executable, "-B", HERE]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CHILD_KW = {"creationflags": NO_WINDOW} if WINDOWS else {}

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    KERNEL32.GetCurrentProcess.restype = wintypes.HANDLE
    KERNEL32.GetCurrentProcess.argtypes = ()
    KERNEL32.OpenProcess.restype = wintypes.HANDLE
    KERNEL32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    KERNEL32.DuplicateHandle.argtypes = (
        wintypes.HANDLE,
        wintypes.HANDLE,
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.HANDLE),
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    )
    KERNEL32.DuplicateHandle.restype = wintypes.BOOL
    KERNEL32.CloseHandle.argtypes = (wintypes.HANDLE,)
    PROCESS_DUP_HANDLE = 0x0040
    DUPLICATE_SAME_ACCESS = 0x0002


# --- child roles -----------------------------------------------------------
# The test file re-runs itself; only the parent process runs unittest.


def _child_server() -> int:
    mode = os.fstat(0).st_mode
    print(
        json.dumps({"role": "server", "pid": os.getpid(), "fifo": stat.S_ISFIFO(mode)}),
        flush=True,
    )
    while os.read(0, 1):
        pass
    print(json.dumps({"role": "server", "pid": os.getpid(), "eof": True}), flush=True)
    return 0


def _child_broker() -> int:
    """Hold a duplicated writer and close it only when asked.

    stdin is the app's control channel and stdout is the acknowledgement
    channel.  ``adopt H`` takes ownership of an already duplicated OS handle;
    ``close`` is the owned, scoped stop - it closes that one handle and nothing
    else.
    """
    held = None
    for line in sys.stdin.buffer:
        command = line.strip().decode("ascii")
        if command.startswith("adopt "):
            held = msvcrt.open_osfhandle(int(command.split()[1]), os.O_WRONLY)
            print(
                json.dumps({"role": "broker", "pid": os.getpid(), "adopted": True}),
                flush=True,
            )
        elif command == "close":
            if held is not None:
                os.close(held)
                held = None
            print(
                json.dumps({"role": "broker", "pid": os.getpid(), "closed": True}),
                flush=True,
            )
            break
    if held is not None:
        os.close(held)
    return 0


def _child_sleeper(seconds: float) -> int:
    time.sleep(seconds)
    return 0


def _child_app() -> int:
    """The restarted app: it only has the handed-off control writer (stdout)."""
    os.write(1, b"close\n")
    return 0


def _child_main(role: str) -> int:
    if role == "server":
        return _child_server()
    if role == "broker":
        return _child_broker()
    if role == "sleeper":
        return _child_sleeper(float(sys.argv[2]))
    if role == "app":
        return _child_app()
    raise SystemExit(f"unknown child role {role}")


# --- bounded reads and exact cleanup ---------------------------------------


def _spawn(role: str, *extra: str, **kwargs) -> subprocess.Popen:
    kwargs.setdefault("close_fds", True)
    return subprocess.Popen(
        [*INTERPRETER, role, *extra],
        **CHILD_KW,
        **kwargs,
    )


def _readline(stream, timeout: float = 15.0) -> bytes:
    """One line from a child, bounded: a wedged child must not hang the suite."""
    result: dict = {}

    def read() -> None:
        try:
            result["line"] = stream.readline()
        except BaseException as exc:  # noqa: BLE001 - handed to the caller below
            result["error"] = exc

    thread = threading.Thread(target=read, name="owner-pipe-read", daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise AssertionError(f"a child did not answer within {timeout:.0f} s")
    if "error" in result:
        raise result["error"]
    line = result.get("line", b"")
    if not line:
        raise AssertionError("a child closed its output before answering")
    return line


def _read_json(stream, timeout: float = 15.0) -> dict:
    """The next JSON object, skipping any plain-text noise around it."""
    noise = []
    while True:
        line = _readline(stream, timeout)
        try:
            value = json.loads(line)
        except ValueError:
            noise.append(line.decode("utf-8", "replace").rstrip())
            continue
        if isinstance(value, dict):
            return value
        noise.append(repr(value))
        if len(noise) > 20:
            raise AssertionError(
                "a child never printed a JSON object: " + " | ".join(noise)
            )


def _wait(proc: subprocess.Popen, timeout: float = 15.0) -> int:
    return proc.wait(timeout)


def _reap(*procs) -> None:
    """End only these exact children - never a process found by name."""
    for proc in procs:
        if proc is None:
            continue
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass


def _duplicate_into(pid: int, source_fd: int) -> int:
    process = KERNEL32.OpenProcess(PROCESS_DUP_HANDLE, False, pid)
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    target = wintypes.HANDLE()
    try:
        if not KERNEL32.DuplicateHandle(
            KERNEL32.GetCurrentProcess(),
            msvcrt.get_osfhandle(source_fd),
            process,
            ctypes.byref(target),
            0,
            False,
            DUPLICATE_SAME_ACCESS,
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return target.value
    finally:
        KERNEL32.CloseHandle(process)


# --- tests -----------------------------------------------------------------


@unittest.skipUnless(WINDOWS, "the official owner pipe uses Windows handle inheritance")
class OwnerPipeContract(unittest.TestCase):
    def test_stdin_pipe_is_a_fifo_and_writer_close_is_eof(self):
        server = _spawn(
            "server",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            first = _read_json(server.stdout)
            self.assertTrue(
                first["fifo"],
                "the inherited stdin must be a pipe, not a console or a file",
            )
            self.assertIsNone(
                server.poll(), "the guard must still be waiting while a writer exists"
            )
            server.stdin.close()
            tail = _read_json(server.stdout)
            self.assertTrue(tail["eof"])
            self.assertEqual(_wait(server), 0)
        finally:
            _reap(server)

        # The POSIX branch starts the server with stdin=DEVNULL and a separate
        # pipe descriptor. On Windows --owner-fd is 0, so DEVNULL is not a pipe
        # and owner_guard.start refuses it. The child reports the shape and
        # exits because NUL reads as EOF.
        devnull = _spawn(
            "server",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            shape = _read_json(devnull.stdout)
            self.assertFalse(
                shape["fifo"], "NUL is a character device; --owner-fd 0 needs a pipe"
            )
            self.assertEqual(_wait(devnull), 0)
        finally:
            _reap(devnull)

    def test_close_fds_limits_inheritance_to_standard_handles(self):
        # Handle values are process-local and can collide, so inheritance is
        # observed through object lifetime: the parent closes its writer and the
        # read end reaches EOF at once only when the child did not inherit it.
        def observe(close_fds: bool) -> tuple[bool, bool]:
            reader, writer = os.pipe()
            os.set_inheritable(writer, True)  # deliberately inheritable
            sleeper = _spawn(
                "sleeper",
                "1.5",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=close_fds,
            )
            try:
                os.close(writer)
                outcome = {}

                def read() -> None:
                    outcome["data"] = os.read(reader, 1)

                thread = threading.Thread(target=read, daemon=True)
                thread.start()
                thread.join(0.5)
                early_eof = not thread.is_alive()
                still_running = sleeper.poll() is None
                thread.join(10)
                return early_eof, still_running
            finally:
                os.close(reader)
                _reap(sleeper)

        early_eof, running = observe(True)
        self.assertTrue(
            early_eof, "close_fds=True must not inherit an unrelated handle"
        )
        self.assertTrue(running)
        early_eof, running = observe(False)
        self.assertFalse(
            early_eof, "close_fds=False is the broad inheritance this avoids"
        )
        self.assertTrue(running)

    def test_detached_broker_can_hold_the_only_writer(self):
        # The owner pipe: the server reads it; the app starts as its only writer.
        reader, writer = os.pipe()
        # Broker control channel: app -> broker, and broker -> app acks.
        control_r, control_w = os.pipe()
        ack_r, ack_w = os.pipe()
        server = broker = restarted = bystander = None
        ack = None
        try:
            server = subprocess.Popen(
                [*INTERPRETER, "server"],
                stdin=reader,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                close_fds=True,
                **CHILD_KW,
            )
            broker = subprocess.Popen(
                [*INTERPRETER, "broker"],
                stdin=control_r,
                stdout=ack_w,
                stderr=subprocess.STDOUT,
                close_fds=True,
                **CHILD_KW,
            )
            bystander = subprocess.Popen(
                [sys.executable, "-B", "-c", "import time; time.sleep(60)"],
                close_fds=True,
                **CHILD_KW,
            )
            os.close(reader)
            reader = None
            os.close(control_r)
            control_r = None
            os.close(ack_w)
            ack_w = None
            ack = os.fdopen(ack_r, "rb")
            ack_r = None

            first = _read_json(server.stdout)
            self.assertTrue(first["fifo"])

            # The app duplicates its writer into the broker, then drops its own
            # copy. The broker is now the only holder of the write handle.
            handle = _duplicate_into(broker.pid, writer)
            os.close(writer)
            writer = None
            os.write(control_w, f"adopt {handle}\n".encode())
            self.assertTrue(_read_json(ack)["adopted"])
            time.sleep(0.3)
            self.assertIsNone(
                server.poll(),
                "the server must keep running while the broker holds the writer",
            )

            # A restarted app gets the control writer handed to it; the old app
            # copy goes away. The broker survives that hand-off.
            restarted = subprocess.Popen(
                [*INTERPRETER, "app"],
                stdout=control_w,
                stderr=subprocess.STDOUT,
                close_fds=True,
                **CHILD_KW,
            )
            os.close(control_w)
            control_w = None
            self.assertEqual(_wait(restarted), 0)

            self.assertTrue(_read_json(ack)["closed"])
            self.assertTrue(_read_json(server.stdout)["eof"])
            self.assertEqual(_wait(server), 0)
            self.assertEqual(_wait(broker), 0)
            self.assertIsNone(
                bystander.poll(),
                "closing the owned writer must not touch another process",
            )
        finally:
            for descriptor in (reader, writer, control_r, control_w, ack_r, ack_w):
                if descriptor is not None:
                    os.close(descriptor)
            if ack is not None:
                ack.close()
            _reap(server, broker, restarted, bystander)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("server", "broker", "sleeper", "app"):
        raise SystemExit(_child_main(sys.argv[1]))
    unittest.main()
