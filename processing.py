"""Only local preparation can be stopped. Publication never uses this runner."""
import os
import signal
import subprocess
import threading
import time

stopped = threading.Event()


class Stopped(Exception):
    pass


def check():
    if stopped.is_set():
        raise Stopped()


def run(command, *, timeout, check=False, capture_output=False, **options):
    if capture_output:
        options.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic()+timeout
    with subprocess.Popen(command, **options) as process:
        try:
            while True:
                if stopped.is_set():
                    raise Stopped()
                try:
                    out, err = process.communicate(timeout=.4)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= deadline:
                        raise
        except BaseException:
            if options.get("start_new_session"):
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.communicate()
            raise
        result = subprocess.CompletedProcess(command,process.returncode,out,err)
        if check:
            result.check_returncode()
        return result
