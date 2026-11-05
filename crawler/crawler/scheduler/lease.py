"""One scheduler per data directory, including across API worker processes."""

import os
from contextlib import contextmanager


@contextmanager
def scheduler_lease(path):
    handle = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError(
                    "此数据目录已有调度器运行，请使用单个 API worker"
                ) from exc
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError(
                    "此数据目录已有调度器运行，请使用单个 API worker"
                ) from exc
        yield
    finally:
        handle.close()
