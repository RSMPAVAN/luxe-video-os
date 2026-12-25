"""Where finished files live. One small interface, so the files can move to a bucket later without changing who uses them.

Today: a folder on this Mac. Later: a class with the same five functions over a Google Cloud Storage bucket.
There is no delete on purpose: nothing is deleted without the owner's yes, and that is his decision, not a function call.
Nothing in the running app uses this yet. docs/07_CLOUD.md lists what must be connected."""
from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Protocol

from luxe.config import DATA
from luxe.core import Refused


def name(key: str) -> str:
    """One spelling for each file, and never a way out of the store."""
    parts = PurePosixPath(key).parts
    if not key or key.startswith("/") or "\\" in key or "\0" in key or ".." in parts or not parts or str(PurePosixPath(key)) != key:
        raise Refused("This is not a valid file name for the store.")
    return key


class Store(Protocol):
    def put(self, key: str, source: Path | bytes) -> str: ...
    def has(self, key: str) -> bool: ...
    def size(self, key: str) -> int: ...
    def names(self, start: str = "") -> list[str]: ...
    def local(self, key: str): ...
    """`with store.local(key) as path:` gives a real file to read. ffmpeg needs one. With a bucket it is a temporary copy."""


class Folder:
    """A store in a folder. Writing is all or nothing: a stopped copy never looks like a finished file."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / name(key)).resolve()
        if not p.is_relative_to(self.root):                   # a link inside the folder may not lead out of it
            raise Refused("This is not a valid file name for the store.")
        return p

    def _need(self, key: str) -> Path:
        p = self._path(key)
        if not p.is_file():
            raise Refused(f"The file {key} is not in the store.")
        return p

    def put(self, key: str, source: Path | bytes) -> str:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, part = tempfile.mkstemp(dir=p.parent, prefix=".part-")
        try:
            with os.fdopen(fd, "wb") as out:
                if isinstance(source, bytes):
                    out.write(source)
                else:
                    with open(source, "rb") as src:
                        shutil.copyfileobj(src, out, 1 << 20)
                out.flush()
                os.fsync(out.fileno())
            os.replace(part, p)
        except BaseException:
            Path(part).unlink(missing_ok=True)
            raise
        return key

    def has(self, key: str) -> bool:
        return self._path(key).is_file()

    def size(self, key: str) -> int:
        return self._need(key).stat().st_size

    def names(self, start: str = "") -> list[str]:
        """Every file whose name begins with these letters, like the listing of a bucket."""
        found = (p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file() and not p.name.startswith(".part-"))
        return sorted(n for n in found if n.startswith(start))

    @contextmanager
    def local(self, key: str) -> Iterator[Path]:
        yield self._need(key)


def store() -> Store:
    kind = os.environ.get("LUXE_STORAGE", "folder")
    if kind != "folder":
        raise Refused("Only the folder on this machine is built. The bucket is stage 3 in docs/07_CLOUD.md.")
    return Folder(DATA)
