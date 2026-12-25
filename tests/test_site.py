"""The public website: honest, light, private, and never released while something still needs the owner."""
import json
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402
import check_site  # noqa: E402

CFG = json.loads((ROOT / "site/site.json").read_text())
READY = {**CFG, "domain": "https://luxe.example", "legal_name": "Test Business", "address": "1 Test Street", "email": "hello@luxe.example", "court_city": "Test City", "legal_texts_checked": True}


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    """Stands in for data/characters, which is not on GitHub."""
    d = tmp_path_factory.mktemp("art")
    for file, _, _ in build_site.PICTURES.values():
        (d / file).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (576, 1024) if file.startswith(("farm", "potta")) else (1672, 941), "#aa8866").save(d / file)
    return d


@pytest.fixture(scope="module")
def built(tmp_path_factory, art):
    top = tmp_path_factory.mktemp("built")
    return {"draft": build_site.build(top / "draft", CFG, False, art), "release": build_site.build(top / "release", READY, True, art)}


@pytest.fixture
def site(built, tmp_path):
    return shutil.copytree(built["release"], tmp_path / "site")


def change(site, old, new, page="index.html"):
    p = site / page
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new, 1))
    return check_site.check(site, READY, True)


def test_the_draft_is_sound_but_can_never_be_released(built):
    assert check_site.check(built["draft"], CFG, False) == []
    bad = "\n".join(check_site.check(built["draft"], CFG, True))
    for k in ("domain", "legal_name", "address", "email", "court_city"):
        assert f"“{k}”" in bad
    assert "drafts" in bad and "search engines" in bad
    assert "Disallow: /" in (built["draft"] / "robots.txt").read_text() and "noindex" in (built["draft"] / "index.html").read_text()


def test_a_complete_website_may_be_released(built):
    assert check_site.check(built["release"], READY, True) == []
    assert "noindex" not in (built["release"] / "index.html").read_text() and "noindex" in (built["release"] / "404.html").read_text()


@pytest.mark.parametrize("k", ["domain", "legal_name", "address", "email", "court_city", "legal_texts_checked"])
def test_one_open_point_is_enough_to_refuse(k, tmp_path, art):
    cfg = {**READY, k: CFG[k]}
    assert check_site.check(build_site.build(tmp_path / "s", cfg, True, art), cfg, True)


@pytest.mark.parametrize("new,why", [
    ("<main><script src='https://x.test/a.js'></script>", "scripts"), ("<main><iframe></iframe>", "scripts"), ("<main><a href='/nothing/'>x</a>", "leads nowhere"),
    ("<main><a href='https://x.test/'>x</a>", "another website"), ("<main><a href='/shows/#nobody'>x</a>", "not on that page"), ("<main><p>Watch now</p>", "claim"),
    ("<main><p>Trusted by 50+ brands</p>", "claim"), ("<main><a href='http://127.0.0.1:8899/'>x</a>", "private studio"), ("<main><img src='/logo.png'>", "no description"),
    ("<main><h1>Two</h1>", "one main heading")])
def test_what_does_not_belong_is_found(site, new, why):
    p = site / "index.html"
    p.write_text(p.read_text().replace('<main id="main">', new.replace("<main>", '<main id="main">'), 1))
    assert why in "\n".join(check_site.check(site, READY, True))


def test_pictures_need_their_ai_label(site):
    assert "no AI label" in "\n".join(change(site, "AI label: the pictures on this page are made with AI.", ""))


def test_answers_for_assistants_are_the_ones_on_the_page(site):
    assert "not on the page" in "\n".join(change(site, "<h3>Can I watch the shows now?</h3>", ""))


def test_a_video_appears_only_when_it_is_real(tmp_path, art):
    video = {"name": "Night security", "description": "The dog guards the house.", "cover": "/logo.png", "date": "2026-01-02", "url": "https://video.example/1", "embed": "https://video.example/e/1"}
    kinds = lambda out: [x["@type"] for x in json.loads(check_site.Page((out / "index.html").read_text()).json[0])["@graph"]]
    none = build_site.build(tmp_path / "a", READY, True, art)
    assert "VideoObject" not in kinds(none) and "Nothing has been released yet" in (none / "index.html").read_text()
    cfg = {**READY, "videos": [video]}
    one = build_site.build(tmp_path / "b", cfg, True, art)
    assert "VideoObject" in kinds(one) and check_site.check(one, cfg, True) == []
    assert "do not match" in "\n".join(check_site.check(none, cfg, True))
    later = {**READY, "videos": [{**video, "date": "2999-01-01"}]}
    assert "future" in "\n".join(check_site.check(one, later, True))


def test_without_the_characters_the_pages_still_work(tmp_path):
    out = build_site.build(tmp_path / "s", READY, True, tmp_path / "nothing")
    assert check_site.check(out, READY, True) == []
    assert "<picture>" not in (out / "shows/index.html").read_text() and 'class="cast"' not in (out / "shows/index.html").read_text()


def test_it_never_replaces_a_folder_it_did_not_make(tmp_path):
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine/film.mp4").write_text("x")
    with pytest.raises(SystemExit):
        build_site.build(tmp_path / "mine", READY, False)
    assert (tmp_path / "mine/film.mp4").exists()
