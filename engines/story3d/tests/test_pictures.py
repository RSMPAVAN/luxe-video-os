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

    def run(prompt, paths, seeds, w, h, folder):
        for s in seeds:
            calls.append((prompt, s))
            png(folder / f"{s}.png")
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

    def broken(prompt, paths, seeds, w, h, folder):
        (folder / f"{seeds[0]}.png").write_bytes(b"\x89PNG\r\n\x1a\nhalf")
    with pytest.raises(RuntimeError):
        P.picture("x", (), run=broken)
    assert not list(P.CACHE.glob("*.png"))
    assert P.whole(P.picture("x", (), run=run))


def test_references_keep_their_order():
    text, refs = P.compose(dict(id="s", who=["dog", "cat"], place="yard", text="They sit."))
    assert "dog from image 1" in text and "cat from image 2" in text and "in image 3" in text and len(refs) == 3


def verdict(n, score=9, bad=None, **over):
    checks = [dict(what=m, result="no" if i == bad else "yes") for i, m in enumerate(P.CAST["characters"]["dog"]["must"])]
    return {**dict(number=n, characters=[dict(name="dog", checks=checks, counts=dict(tails=1, legs=3, ears=2, horns=0, eyes=2))], only_these=True, bodies_right=True, same_cartoon_style=True, shows_the_shot=True, score=score, faults="none"), **over}


@pytest.fixture
def shot(monkeypatch, tmp_path):
    r = tmp_path / "ref.png"
    png(r)
    monkeypatch.setattr(P, "reference", lambda x: r)
    return dict(id="s", who=["dog"], text="The dog sits.", seed=1)


def test_gate_keeps_the_best_right_one(fake, shot):
    p, v = P.best(shot, run=fake[1], ask=lambda _: dict(pictures=[verdict(1, 8), verdict(2, 9), verdict(3, 10, bad=0)]))
    assert p == v[1]["file"] and not v[2]["passed"]


def test_gate_says_none_good(fake, shot):
    shot["repair"] = False
    p, v = P.best(shot, run=fake[1], ask=lambda _: dict(pictures=[verdict(1, 9, same_cartoon_style=False), verdict(2, 9, bodies_right=False), verdict(3, 6)]))
    assert p is None and len(v) == 3


def test_no_verdict_is_not_a_pass(fake, shot):
    with pytest.raises(P.NotChecked):
        P.best(shot, run=fake[1], ask=lambda _: dict(pictures=[verdict(1)]))
    short = verdict(1)
    short["characters"][0]["checks"].pop()
    assert not P.passed(short, ["dog"])


def test_a_second_tail_fails_even_with_a_kind_judge():
    v = verdict(1, 10)
    assert P.passed(v, ["dog"])
    v["characters"][0]["counts"]["tails"] = 2
    assert not P.passed(v, ["dog"])
    v["characters"][0]["counts"] = {}
    assert not P.passed(v, ["dog"])


def test_one_repair_and_it_is_checked_too(fake, shot):
    asked = []

    def ask(prompt):
        asked.append(prompt)
        if len(asked) == 1:
            return dict(pictures=[verdict(i, 6, bad=0, fix="fold the right ear") for i in (1, 2, 3)])
        return dict(pictures=[verdict(1, 5, bad=0), verdict(2, 9)])
    p, v = P.best(shot, run=fake[1], ask=ask)
    assert len(asked) == 2 and len(v) == 5 and p == v[4]["file"] and "fold the right ear" in fake[0][-1][0]


def test_a_repair_keeps_the_drawing_and_the_other_view(tmp_path, monkeypatch):
    seen = []
    pic = tmp_path / "bare.png"
    pic.write_bytes(b"x")
    monkeypatch.setattr(P, "pictures", lambda text, refs, seeds, size, run=None: seen.append((text, refs)) or [pic] * len(seeds))
    monkeypatch.setattr(P, "judge", lambda files, shot, ask=None: [dict(number=i + 1, passed=False, score=6, fix="Close the mouth.", file=str(f)) for i, f in enumerate(files)])
    drawing = {"image": "d.png", "height": 512}
    p, v = P.best({"text": "He laughs.", "who": ["potta_man"], "refs": [drawing], "refs_first": True, "stand_in": {"potta_man": ["bare"]}, "look": {"potta_man": "no glasses on his eyes"}}, {"bare": pic})
    assert p is None and len(v) == 5
    assert seen[0][1] == [drawing, str(pic)] and seen[1][1] == [str(pic), drawing, str(pic)]
    assert all("no glasses on his eyes" in t for t, _ in seen)
