"""Makes maps.json from Natural Earth (public domain). Needed only once.

    python news/tables/make_maps.py <folder with the two geojson files>

Country borders come from Natural Earth's "India" edition, which draws India's borders as the Government of India does."""
import json
import sys
from pathlib import Path


def simplify(pts, tol):
    """Douglas-Peucker, without recursion."""
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        n = (dx * dx + dy * dy) ** .5
        far, at = 0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            d = abs(dy * (x - x1) - dx * (y - y1)) / n if n else ((x - x1) ** 2 + (y - y1) ** 2) ** .5
            if d > far:
                far, at = d, i
        if far > tol:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [pts[i] for i in sorted(keep)]


def rings(g, tol, small):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    out = []
    for p in polys:
        r = [tuple(c[:2]) for c in p[0]]
        xs, ys = [c[0] for c in r], [c[1] for c in r]
        if (max(xs) - min(xs)) * (max(ys) - min(ys)) < small:
            continue
        half = len(r) // 2                                    # a ring starts where it ends, so it is cut in two first
        s = simplify(r[:half + 1], tol)[:-1] + simplify(r[half:], tol)
        if len(s) > 3:
            out.append([[round(x, 2), round(y, 2)] for x, y in s])
    return out


src = Path(sys.argv[1])
out = {"source": "Natural Earth, public domain, India edition for borders", "countries": {}, "states": {}}
for f in json.loads((src / "ne_10m_admin_0_countries_ind.geojson").read_text())["features"]:
    n = f["properties"]["ADMIN"]
    fine = n in ("India", "Sri Lanka", "Bangladesh", "Nepal", "Bhutan", "Pakistan", "Myanmar")
    if n != "Antarctica" and (r := rings(f["geometry"], .03 if fine else .15, .02 if fine else .5)):
        out["countries"][n] = r
for f in json.loads((src / "ne_10m_admin_1_states_provinces.geojson").read_text())["features"]:
    p = f["properties"]
    if p["admin"] == "India" and p["name"] in ("Andhra Pradesh", "Telangana"):
        out["states"][p["name"]] = rings(f["geometry"], .012, .01)
Path(__file__).with_name("maps.json").write_text(json.dumps(out, separators=(",", ":")))
print(len(out["countries"]), {k: sum(map(len, v)) for k, v in out["states"].items()}, "India", sum(map(len, out["countries"]["India"])))
