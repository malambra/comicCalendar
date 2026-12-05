import os
import stat
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

import fcntl


@contextmanager
def file_lock(path, *, blocking=True):
    with Path(path).open("a") as lock:
        mode = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
        fcntl.flock(lock, mode)
        yield


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@contextmanager
def atomic_write(path, mode="w"):
    path = Path(path)
    try:
        metadata = path.stat()
    except FileNotFoundError:
        metadata = None

    encoding = None if "b" in mode else "utf-8"
    with NamedTemporaryFile(
        mode=mode,
        encoding=encoding,
        dir=path.parent,
        prefix=f".{path.name}.",
        delete=False,
    ) as output:
        temporary = Path(output.name)
        try:
            yield output
            output.flush()
            descriptor = output.fileno()
            if metadata is not None:
                owner = os.fstat(descriptor)
                if (owner.st_uid, owner.st_gid) != (metadata.st_uid, metadata.st_gid):
                    os.fchown(descriptor, metadata.st_uid, metadata.st_gid)
                os.fchmod(descriptor, stat.S_IMODE(metadata.st_mode))
            os.fsync(descriptor)
            temporary.replace(path)
            sync_directory(path.parent)
        finally:
            temporary.unlink(missing_ok=True)
