import errno
import os
import threading
import time
from contextlib import contextmanager

from database import db


_request_condition = threading.Condition()
_active_requests = 0
_restore_in_progress = False


class RestoreAlreadyInProgress(RuntimeError):
    pass


def begin_app_request():
    global _active_requests

    with _request_condition:
        if _restore_in_progress:
            return False

        _active_requests += 1
        return True


def end_app_request():
    global _active_requests

    with _request_condition:
        _active_requests -= 1
        _request_condition.notify_all()


@contextmanager
def quiesce_app_requests():
    global _restore_in_progress

    with _request_condition:
        if _restore_in_progress:
            raise RestoreAlreadyInProgress

        _restore_in_progress = True
        while _active_requests > 1:
            _request_condition.wait()

    try:
        yield
    finally:
        with _request_condition:
            _restore_in_progress = False
            _request_condition.notify_all()


@contextmanager
def reminder_checker_lock():
    lock_path = db.DATA_DIR / ".applylog-restore.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    with lock_path.open("a+b") as lock_file:
        lock_file.seek(0, os.SEEK_END)
        if lock_file.tell() == 0:
            lock_file.write(b"\0")
            lock_file.flush()

        lock_file.seek(0)
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    msvcrt.locking(
                        lock_file.fileno(),
                        msvcrt.LK_NBLCK,
                        1
                    )
                    break
                except OSError as error:
                    if error.errno not in (errno.EACCES, errno.EDEADLK):
                        raise
                    time.sleep(0.1)

            try:
                yield
            finally:
                lock_file.seek(0)
                msvcrt.locking(
                    lock_file.fileno(),
                    msvcrt.LK_UNLCK,
                    1
                )
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
