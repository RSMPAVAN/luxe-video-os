#!/usr/bin/env python3
"""Cut a still into layers with depth. Run with data/models/image/venv/bin/python.
layers.py still.png empty_plate.png out_dir
The plate is the same still without the character (made by pictures.py). Depth: Depth Anything V2 Small, Apache 2.0."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT / "data/models/image/hf"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"


def depth(paths):
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    p, m = AutoImageProcessor.from_pretrained(MODEL), AutoModelForDepthEstimation.from_pretrained(MODEL).to("mps")
    out = []
    for f in paths:
        im = Image.open(f).convert("RGB")
        with torch.no_grad():
            d = m(**p(images=im, return_tensors="pt").to("mps")).predicted_depth[0].float().cpu().numpy()
        out.append(cv2.resize(d, im.size, interpolation=cv2.INTER_CUBIC))
    return out


def mask(path, still, plate, d_still, d_plate):
    """The body: the Mac's own subject cut-out, completed where still and plate differ (a white tail on a white wall)."""
    with tempfile.TemporaryDirectory() as t:
        r = subprocess.run(["swift", str(Path(__file__).with_name("cutout.swift")), str(path), t + "/m.png"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("no character found: " + (r.stdout + r.stderr)[-300:])
        v = cv2.imread(t + "/m.png", 0) > 127
    a, b = (cv2.GaussianBlur(cv2.cvtColor(x, cv2.COLOR_BGR2LAB).astype(np.float32), (0, 0), 1.2) for x in (still, plate))
    diff = np.linalg.norm(a - b, axis=2)
    near = d_still - d_plate
    near = near / max(1e-6, np.percentile(np.abs(near), 99.5))
    k = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))  # noqa: E731
    vis = v.astype(np.uint8)
    reach = cv2.dilate(vis, k(61)) > 0
    maybe = reach & (diff > 9) & (near > .08)
    ys = np.nonzero(v)[0]
    air = reach & (diff > 9) & (near > .05)        # above the ground there is no shadow to confuse it with
    air[int(ys.min() + .7 * (ys.max() - ys.min())):] = False
    g = np.full(v.shape, cv2.GC_BGD, np.uint8)
    g[cv2.dilate(vis, k(9)) > 0] = cv2.GC_PR_BGD
    g[maybe] = cv2.GC_PR_FGD
    g[v] = cv2.GC_PR_FGD
    g[cv2.erode(vis, k(9)) > 0] = cv2.GC_FGD
    cv2.grabCut(still, g, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    keep = (np.isin(g, (cv2.GC_FGD, cv2.GC_PR_FGD)) | v | air).astype(np.uint8)
    keep = cv2.morphologyEx(cv2.morphologyEx(keep, cv2.MORPH_OPEN, k(5)), cv2.MORPH_CLOSE, k(7))
    n, lab, st, _ = cv2.connectedComponentsWithStats(keep)
    big = st[1:, 4].max()
    keep = np.isin(lab, [i for i in range(1, n) if st[i, 4] > .1 * big]).astype(np.uint8)
    holes, tree = cv2.findContours(keep, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    for c, h in zip(holes, tree[0]):               # small holes are body; real gaps between legs stay
        if h[3] >= 0 and cv2.contourArea(c) < 250:
            cv2.drawContours(keep, [c], -1, 1, -1)
    return cv2.GaussianBlur(cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 2.2).clip(.35, .65) * 3.333 - 1.1667, (0, 0), .9)


def shadowed(still, plate, m):
    """The empty plate with the character's own shadow laid on the ground, so the feet stay on it."""
    a, b = (cv2.GaussianBlur(x.astype(np.float32), (0, 0), 2) + 4 for x in (still, plate))
    out = (cv2.dilate(m, np.ones((7, 7), np.uint8)) < .02).astype(np.uint8)
    r = np.clip((a / b).mean(2), .3, 1)
    r = np.where(r < .93, r, 1)
    ys = np.nonzero(m > .5)[0]
    y = np.arange(m.shape[0])[:, None]
    ground = np.clip((y - (ys.min() + .72 * (ys.max() - ys.min()))) / (.08 * (ys.max() - ys.min())), 0, 1)
    r = 1 - (1 - r) * ground                       # only on the ground: higher up the plate itself may differ
    r = cv2.inpaint((r * 255).astype(np.uint8), 1 - out, 9, cv2.INPAINT_TELEA).astype(np.float32) / 255
    r = cv2.GaussianBlur(r, (0, 0), 2)
    return np.clip(plate * r[..., None], 0, 255).astype(np.uint8)


def save16(path, d, lo, hi):
    cv2.imwrite(str(path), (np.clip((d - lo) / (hi - lo), 0, 1) * 65535).astype(np.uint16))


def main(still, plate, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ds, dp = depth([still, plate])
    s, b = cv2.imread(still), cv2.imread(plate)
    m = mask(still, s, b, ds, dp)
    lo, hi = min(ds.min(), dp.min()), max(ds.max(), dp.max())
    # colours of the character are grown a little past the edge, so no background shows on the rim
    solid = (m > .95).astype(np.uint8)
    grown = cv2.inpaint(s, ((m > 0.002) & (solid == 0)).astype(np.uint8), 5, cv2.INPAINT_TELEA)
    cv2.imwrite(str(out / "front.png"), np.dstack([grown, (m * 255).astype(np.uint8)]))
    dm = cv2.erode(solid, np.ones((9, 9), np.uint8))
    fill = cv2.inpaint((np.clip((ds - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8), 1 - dm, 7, cv2.INPAINT_TELEA) / 255.0
    fd = np.where(dm > 0, (ds - lo) / (hi - lo), fill)
    save16(out / "front_depth.png", cv2.GaussianBlur(fd.astype(np.float32), (0, 0), 3), 0, 1)
    save16(out / "back_depth.png", cv2.GaussianBlur(cv2.dilate(dp, np.ones((5, 5), np.uint8)), (0, 0), 2), lo, hi)
    cv2.imwrite(str(out / "back.png"), shadowed(s, b, m))
    ys, xs = np.nonzero(m > .5)
    print("character box", xs.min(), ys.min(), xs.max(), ys.max(), "covers", round(float((m > .5).mean()), 3))


if __name__ == "__main__":
    main(*sys.argv[1:4])
