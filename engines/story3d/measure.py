"""Colours of a picture inside boxes, against the wanted ones. Run with data/models/image/venv/bin/python.
measure.py picture.png name=#RRGGBB@x,y,w,h ...   (box as fractions of the picture)  -> hex and distance (CIE76)"""
import sys

import numpy as np
from PIL import Image


def lab(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    xyz = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def main(path, specs):
    im = np.asarray(Image.open(path).convert("RGB"))
    H, W = im.shape[:2]
    for s in specs:
        name, rest = s.split("=")
        want, box = rest.split("@")
        x, y, w, h = (float(v) for v in box.split(","))
        px = im[int(y * H):int((y + h) * H), int(x * W):int((x + w) * W)].reshape(-1, 3)
        got = np.median(px, 0)
        t = [int(want[i:i + 2], 16) for i in (1, 3, 5)]
        a, b = lab(got), lab(t)
        hue = np.degrees(np.arctan2(a[2], a[1]) - np.arctan2(b[2], b[1]))
        print(f"{name}: #{int(got[0]):02X}{int(got[1]):02X}{int(got[2]):02X} wanted {want}  distance {np.linalg.norm(a - b):.0f}  lightness {a[0] - b[0]:+.0f}  hue {(hue + 180) % 360 - 180:+.0f} deg")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
