"""The crew as described in the design files and in the packs of the shows. Those stay the only places where roles are written."""
from __future__ import annotations

import re

import yaml

from luxe.config import ROOT


def rooms() -> list[dict]:
    text = (ROOT / "docs" / "02_CREW.md").read_text()
    out = []
    for part in re.split(r"^## Room \d+\. ", text, flags=re.M)[1:]:
        name, body = part.split("\n", 1)
        agents = []
        for a in re.split(r"^### \d+\. ", body, flags=re.M)[1:]:
            get = lambda k: (m.group(1).strip() if (m := re.search(rf"\*\*{k}:\*\* (.+?)(?:  )?$", a, re.M)) else "")
            last = re.search(r"\*\*Reviewed by:\*\* (.+?) \*\*Model:\*\* (\w+)", a)
            agents.append({"name": a.split("\n", 1)[0].strip(), "job": a.split("\n\n")[1].strip(), "delivers": get("Delivers"), "never": get("Never"),
                           "reviewed_by": last.group(1).rstrip(".") if last else "", "model": last.group(2) if last else ""})
        out.append({"name": name.strip(), "agents": agents})
    news = re.findall(r"^\| \d+ \| \*\*(.+?)\*\* \| (.+?) \| (.+?) \|$", (ROOT / "docs" / "05_NEWS_DESK.md").read_text(), re.M)
    out.append({"name": "News Desk", "agents": [{"name": n, "job": j, "delivers": "", "never": v, "reviewed_by": "Standards Editor", "model": ""} for n, j, v in news]})
    return out + shows()


def shows() -> list[dict]:
    """The crews the owner described for single shows. They are written in packs/<show>/pack.yaml, and the writing steps use the same words."""
    out = []
    for show in ("animals", "potta_man"):
        k = yaml.safe_load((ROOT / "packs" / show / "pack.yaml").read_text())
        for_ = {"research": "research", "ideas": "ideas", "script": "screenplay", "check": "check of the screenplay"}
        agents = []
        for a in k["crew"]:
            where = [for_[s] for s, who in k["steps"].items() if a["name"] in who]
            agents.append({"name": a["name"], "job": a["job"], "delivers": f"Works in: {', '.join(where)}" if where else "Part of making the film, after the screenplay is approved",
                           "never": a.get("never") or "", "reviewed_by": "The owner", "model": ""})
        out.append({"name": "Potta Man" if show == "potta_man" else "Animal stories", "agents": agents})
    return out
