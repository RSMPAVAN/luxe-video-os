#!/usr/bin/env python3
"""Cut a still into layers with depth. Run with data/models/image/venv/bin/python.
layers.py still.png empty_plate.png out_dir
The plate is the same still without the character (made by pictures.py). Depth: Depth Anything V2 Small, Apache 2.0."""
import os
import sys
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


def mask(still, plate, d_still, d_plate):
    """The character is where the two pictures differ, tightened to the picture's own edges."""
    a, b = (cv2.GaussianBlur(cv2.cvtColor(x, cv2.COLOR_BGR2LAB).astype(np.float32), (0, 0), 1.5) for x in (still, plate))
    diff = np.linalg.norm(a - b, axis=2)
    near = d_still - d_plate
    near = near / max(1e-6, np.percentile(np.abs(near), 99.5))
    # what stands in front of the plate, plus the paws and the shadow joined to it: on the ground depth alone cannot tell
    body = ((diff > 9) & (near > .05)) | ((diff > 14) & (near > .02))
    low = np.zeros_like(body)
    low[int(np.percentile(np.nonzero(body)[0], 60)):] = True
    seed = (body | (low & (diff > 11))).astype(np.uint8)
    seed = cv2.morphologyEx(seed, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(seed)
    if n < 2:
        raise RuntimeError("the still and the plate do not differ: no character found")
    big = 1 + np.argmax(st[1:, 4])
    keep = np.isin(lab, [i for i in range(1, n) if st[i, 4] > .02 * st[big, 4]]).astype(np.uint8)
    keep = cv2.morphologyEx(keep, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    holes, _ = cv2.findContours(keep, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    for c in holes:                                # small holes inside the body are body; real gaps between legs stay
        if cv2.contourArea(c) < 400:
            cv2.drawContours(keep, [c], -1, 1, -1)
    m = cv2.morphologyEx(keep, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    return cv2.GaussianBlur(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.2).clip(.35, .65) * 3.333 - 1.1667, (0, 0), .9)


def save16(path, d, lo, hi):
    cv2.imwrite(str(path), (np.clip((d - lo) / (hi - lo), 0, 1) * 65535).astype(np.uint16))


def main(still, plate, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ds, dp = depth([still, plate])
    s, b = cv2.imread(still), cv2.imread(plate)
    m = mask(s, b, ds, dp)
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
    cv2.imwrite(str(out / "back.png"), b)
    ys, xs = np.nonzero(m > .5)
    print("character box", xs.min(), ys.min(), xs.max(), ys.max(), "covers", round(float((m > .5).mean()), 3))


if __name__ == "__main__":
    main(*sys.argv[1:4])
