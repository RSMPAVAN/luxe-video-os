"""Quick tests: the picture maker itself is replaced, so nothing heavy runs."""
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pictures as P  # noqa: E402


def png(path):
    def ch(k, d):
        return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(b"\0\0\0\0")) + ch(b"IEND", b""))


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "CACHE", tmp_path / "cache")
    calls = []

    def run(prompt, paths, seed, w, h, out):
        calls.append((prompt, seed))
        png(out)
    return calls, run


def test_same_inputs_are_made_once(fake):
    calls, run = fake
    a = P.picture("a dog", (), 1, run=run)
    assert P.picture("a dog", (), 1, run=run) == a and len(calls) == 1
    assert P.picture("a dog", (), 2, run=run) != a and len(calls) == 2


def test_changed_reference_makes_a_new_picture(fake, tmp_path):
    calls, run = fake
    r = tmp_path / "r.png"
    png(r)
    a = P.picture("x", (r,), run=run)
    r.write_bytes(r.read_bytes() + b"more")
    assert P.picture("x", (r,), run=run) != a


def test_a_crash_leaves_no_half_picture(fake):
    calls, run = fake

    def broken(prompt, paths, seed, w, h, out):
        out.write_bytes(b"\x89PNG\r\n\x1a\nhalf")
    with pytest.raises(RuntimeError):
        P.picture("x", (), run=broken)
    assert not list(P.CACHE.glob("*.png"))
    assert P.whole(P.picture("x", (), run=run))


def test_references_keep_their_order():
    text, refs = P.compose(dict(id="s", who=["dog", "cat"], place="yard", text="They sit."))
    assert "dog from image 1" in text and "cat from image 2" in text and "in image 3" in text and len(refs) == 3
