"""Made-up moving pictures for the anchor check, warped out of one still. Runs in data/models/venv-talk:

    python tests/anchor_clips.py clip-with-a-face.mp4 out-folder kind [kind ...]

mouth: only the mouth moves. zoom: the same with a camera move. hands_still: head and eyes live, hands do not. alive: everything moves."""
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engines" / "talking"))
import anchor  # noqa: E402

FPS, SECONDS = 25, 14


def main(src: str, out: str, kinds: list[str]) -> None:
    ok, img = cv2.VideoCapture(src).read()
    pts = anchor.landmarks(img)
    fw = np.linalg.norm(pts[454] - pts[234])
    h, w = img.shape[:2]
    X, Y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    bump = lambda cx, cy, r: np.exp(-(((X - cx) ** 2 + (Y - cy) ** 2) / (2 * r * r))).astype(np.float32)
    nose, mouth, chin = pts[1], pts[13], pts[152]
    head, middle, lips = bump(*pts[168], fw * 1.1), bump(*nose, fw * .28), bump(*mouth, fw * .13)
    hands = bump(chin[0] + fw * .35, h * .775, fw * .8)
    chest = bump(chin[0], chin[1] + fw * 1.2, fw)
    life = anchor.Life(img.shape, pts, np.zeros(FPS * SECONDS + 1), 1)
    for kind in kinds:
        full, half = kind == "alive", kind in ("alive", "hands_still")
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                               "-pix_fmt", "yuv420p", str(Path(out) / f"{kind}.mp4")], stdin=subprocess.PIPE)
        for n in range(FPS * SECONDS):
            t = n / FPS
            f, dx, dy = img.copy(), np.zeros_like(X), lips * fw * .05 * np.sin(2 * np.pi * 3 * t)
            if half:
                if n % 80 in range(40, 46):
                    f = life.eyelids(f, [.35, .9, 1, .75, .4, .12][n % 80 - 40])
                s = np.sin(2 * np.pi * .22 * t)
                dx = dx + head * fw * .06 * s + middle * fw * .07 * s
                dy = dy + head * fw * .03 * np.sin(2 * np.pi * .4 * t) + chest * fw * .025 * np.sin(2 * np.pi * .3 * t)
            if full:                                          # two gestures: both hands come up and go down again
                g = max(0, np.sin(2 * np.pi * t / 5)) ** 2
                dy, dx = dy - hands * fw * .45 * g, dx + hands * fw * .2 * g
            f = cv2.remap(f, X - dx.astype(np.float32), Y - dy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            if kind == "zoom":
                k = 1 + .25 * t / SECONDS
                f = cv2.warpAffine(f, np.array([[k, 0, w / 2 * (1 - k)], [0, k, h / 2 * (1 - k)]]), (w, h))
            ff.stdin.write(f.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("ffmpeg")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
