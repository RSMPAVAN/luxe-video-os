"""The news anchor: one still picture and a voice file become a talking picture. Free, on this Mac.

    anchor(picture, voice, out, seconds=None)      -> {"file", "seconds", "frames", "work_seconds", ...}

1. The face is measured once on the still.
2. MuseTalk 1.5 (MLX) draws the lower face for every frame, always on the still, so the edge never shakes.
3. The finished still is then moved by code: slow head sway, small nods on loud words, breathing and blinks.
A clear "AI anchor" label is always drawn. There is no switch to turn it off.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODELS = ROOT / "data" / "models"
FPS, W, H = 25, 1920, 1080
LOT = 4            # frames drawn together


def anchor(picture: Path | str, voice: Path | str, out: Path | str, seconds: float | None = None, seed: int = 1) -> dict:
    job = {"picture": str(Path(picture).resolve()), "voice": str(Path(voice).resolve()), "out": str(Path(out).resolve()), "seconds": seconds, "seed": seed}
    py = MODELS / "venv-talk" / "bin" / "python"
    if not py.exists():
        raise RuntimeError("the anchor models are not installed: run engines/talking/setup.sh")
    p = subprocess.run([ROOT / "scripts" / "heavy.sh", py, HERE / "anchor.py", json.dumps(job)], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("anchor: " + " ".join(p.stderr.splitlines()[-4:]))
    return json.loads(p.stdout.splitlines()[-1])


# ---- everything below runs in data/models/venv-talk ----

def landmarks(img):
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python as tasks
    from mediapipe.tasks.python import vision
    det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=tasks.BaseOptions(model_asset_path=str(MODELS / "face" / "face_landmarker.task")), num_faces=2))
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img[..., ::-1])))
    if len(r.face_landmarks) != 1:
        raise ValueError(f"the picture must show exactly one face, found {len(r.face_landmarks)}")
    return np.array([[p.x * img.shape[1], p.y * img.shape[0]] for p in r.face_landmarks[0]])


OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132,
        93, 234, 127, 162, 21, 54, 103, 67, 109]
EYES = [([33, 246, 161, 160, 159, 158, 157, 173, 133], [33, 7, 163, 144, 145, 153, 154, 155, 133], [70, 63, 105, 66, 107]),
        ([362, 398, 384, 385, 386, 387, 388, 466, 263], [362, 382, 381, 380, 374, 373, 390, 249, 263], [336, 296, 334, 293, 300])]


def lips(img, pts, wav16, frames):
    """The lower face for every frame, with the crop rule of MuseTalk 1.5: middle at the nose bridge, down to the chin plus a margin."""
    import cv2
    import mlx.core as mx
    import numpy as np
    from musetalk_mlx.pipeline_mlx import MuseTalkPipeline
    from musetalk_mlx.whisper.audio2feature import get_whisper_chunk
    from musetalk_mlx.whisper.log_mel import N_SAMPLES, log_mel_spectrogram
    mx.set_cache_limit(256 << 20)          # a shared 16 GB Mac: give memory back after every lot
    pipe = MuseTalkPipeline.from_pretrained_mlx(MODELS / "musetalk-q4")
    face = pts[OVAL]; mid, chin = pts[195][1], face[:, 1].max()
    x1, x2 = int(face[:, 0].min()), int(face[:, 0].max()); y1, y2 = int(max(0, 2 * mid - chin)), int(chin + 10)
    crop = cv2.resize(img[y1:y2, x1:x2], (256, 256), interpolation=cv2.INTER_LANCZOS4)
    latent = pipe.get_latents_for_unet(crop)
    feats = [pipe.whisper_encoder(log_mel_spectrogram(mx.array(wav16[i:i + N_SAMPLES]))) for i in range(0, len(wav16), N_SAMPLES)]
    chunks = get_whisper_chunk(mx.concatenate(feats, axis=1), len(wav16), fps=FPS)[:frames]
    for i in range(0, len(chunks), LOT):
        c = chunks[i:i + LOT].astype(mx.float16)
        yield (x1, y1, x2, y2), pipe.generate_faces(mx.repeat(latent, len(c), axis=0).astype(mx.float16), c)


def blend_mask(shape, pts, box):
    """Soft area of lower cheeks, mouth and chin. It stays inside the face, so hair and earrings are never touched."""
    import cv2
    import numpy as np
    x1, y1, x2, y2 = box
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(m, [pts[OVAL].astype(np.int32)], 255)
    nose = int(pts[2][1] - .02 * (y2 - y1)); m[:nose] = 0
    k = max(3, int((x2 - x1) * .05))
    m = cv2.erode(m, np.ones((k, k), np.uint8)); m[y2 - 2:] = 0
    b = k * 2 + 1
    return (cv2.GaussianBlur(m, (b, b), 0) / 255.0).astype(np.float32)[..., None]


class Life:
    """Moves a still a little: turns, nods, breath, blinks. All of it is one smooth warp of the finished picture."""

    def __init__(self, shape, pts, loud, seed):
        import cv2
        import numpy as np
        self.np, self.cv2, self.h, self.w, self.pts = np, cv2, *shape[:2], pts
        self.rng, n = np.random.default_rng(seed), len(loud)
        self.X, self.Y = np.meshgrid(np.arange(self.w, dtype=np.float32), np.arange(self.h, dtype=np.float32))
        face = pts[OVAL]; self.fw, top, self.chin = np.ptp(face[:, 0]), face[:, 1].min(), face[:, 1].max()
        self.cx, self.fh = pts[1][0], self.chin - top
        self.pivot = (self.cx, self.chin + .35 * self.fh)
        # 1 on the head, fading to 0 at the shoulders and in the room around the hair
        dx, dy = (self.X - self.cx) / (1.55 * self.fw), (self.Y - (top + .35 * self.fh)) / (1.35 * self.fh)
        r = np.sqrt(dx ** 2 + dy ** 2)
        s = np.clip((1.25 - r) / .75, 0, 1); self.head = (s * s * (3 - 2 * s)).astype(np.float32)
        bx = np.clip(1 - np.abs(self.X - self.cx) / (3.0 * self.fw), 0, 1); by = np.clip(1 - np.abs(self.Y - (self.chin + .9 * self.fh)) / (1.5 * self.fh), 0, 1)
        self.chest = (bx * bx * (3 - 2 * bx) * by * by * (3 - 2 * by)).astype(np.float32)
        t = np.arange(n) / FPS
        slow = lambda a, f: a * sum(np.sin(2 * np.pi * f * k * t + self.rng.uniform(0, 6)) / k for k in (1, 1.7, 2.9)) / 1.6
        env = np.convolve(np.pad(loud, 12, mode="edge"), np.hanning(17) / np.hanning(17).sum(), "same")[12:-12]
        self.angle, self.dx = slow(.011, .11), slow(.010 * self.fw, .09)
        self.dy = slow(.006 * self.fh, .13) + .020 * self.fh * (env - env.mean())
        self.breath = .008 * self.fh * np.sin(2 * np.pi * .24 * t)
        self.blink, at = np.zeros(n), int(self.rng.uniform(1, 2.5) * FPS)
        shape_ = [.35, .9, 1, .75, .4, .12]
        while at + 6 < n:
            self.blink[at:at + 6] = shape_; at += int(self.rng.uniform(2.2, 5.0) * FPS)

    def eyelids(self, frame, k):
        """Slides the upper lid down over the eye and stretches the skin above it."""
        np, cv2 = self.np, self.cv2
        for up, low, brow in EYES:
            U, L, B = (self.pts[i][np.argsort(self.pts[i][:, 0])] for i in (up, low, brow))
            x0, x1 = int(U[0, 0]), int(U[-1, 0]) + 1; xs = np.arange(x0, x1 + 1)
            u, l, b = (np.interp(xs, q[:, 0], q[:, 1]) for q in (U, L, B))
            b = np.minimum(b + .35 * (u - b), u - 6)      # start below the eyebrow, so the brow does not move
            y0, y1 = int(b.min()) - 1, int(l.max()) + 6
            Y = np.arange(y0, y1)[:, None].astype(np.float32)
            edge = np.clip(np.minimum(xs - x0, x1 - xs) / 5, 0, 1)
            lid = u + k * (l + 2.5 * edge - u)            # past the lower lid, so no white of the eye is left
            lash = u - .18 * (l - u).max()                # the lashes slide down as they are; only the skin above stretches
            top = lid - (u - lash)
            src = np.where(Y <= b, Y, np.where(Y < top, b + (Y - b) * (lash - b) / np.maximum(top - b, 1), np.where(Y < lid, Y - lid + u, Y)))
            part = cv2.remap(frame, np.broadcast_to(xs.astype(np.float32), src.shape).copy(), src.astype(np.float32), cv2.INTER_CUBIC)
            frame[y0:y1, x0:x1 + 1] = part
        return frame

    def move(self, frame, n):
        np = self.np
        if self.blink[n] > 0:
            frame = self.eyelids(frame.copy(), self.blink[n])
        a = self.angle[n]; x, y = self.X - self.pivot[0], self.Y - self.pivot[1]
        mx = self.X + self.head * (a * y - self.dx[n]); my = self.Y + self.head * (-a * x - self.dy[n]) + self.chest * self.breath[n]
        return self.cv2.remap(frame, mx.astype(np.float32), my.astype(np.float32), self.cv2.INTER_CUBIC, borderMode=self.cv2.BORDER_REPLICATE)


def label(frame):
    import cv2
    x, y, w, h = 48, 44, 184, 54
    frame[y:y + h, x:x + w] = (frame[y:y + h, x:x + w] * .18 + 12).astype(frame.dtype)
    cv2.rectangle(frame, (x, y), (x + 6, y + h - 1), (170, 180, 55), -1)
    cv2.putText(frame, "AI anchor", (x + 24, y + 37), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 255, 255), 1, cv2.LINE_AA)
    return frame


def main(job: dict) -> None:
    import resource

    import cv2
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    start = time.time()
    img = cv2.imread(job["picture"], cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("cannot open the picture")
    s = max(W / img.shape[1], H / img.shape[0]); img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4)
    y, x = (img.shape[0] - H) // 2, (img.shape[1] - W) // 2; img = img[y:y + H, x:x + W].copy()
    wav, rate = sf.read(job["voice"], always_2d=True); wav = wav.mean(1)
    if job.get("seconds"):
        wav = wav[:int(job["seconds"] * rate)]
    g = np.gcd(rate, 16000); w16 = resample_poly(wav, 16000 // g, rate // g).astype(np.float32)
    total = int(len(w16) / 16000 * FPS); step = 16000 // FPS
    loud = np.sqrt([np.mean(w16[i * step:(i + 1) * step] ** 2) for i in range(total)]); loud = np.clip(loud / (np.percentile(loud, 95) + 1e-6), 0, 1)
    pts = landmarks(img); size = int(np.ptp(pts[OVAL][:, 0])); life = Life(img.shape, pts, loud, job.get("seed", 1))
    out = Path(job["out"]); tmp = out.with_suffix(".part.mp4")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", job["voice"],
                           "-map", "0:v", "-map", "1:a", "-t", f"{total / FPS:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
    n, mask, lip_s, t0 = 0, None, 0.0, time.time()
    for box, faces in lips(img, pts, w16, total):
        lip_s += time.time() - t0
        x1, y1, x2, y2 = box
        if mask is None:
            mask = blend_mask(img.shape, pts, box)[y1:y2, x1:x2]; old = img[y1:y2, x1:x2].astype(np.float32)
            ring = (mask[..., 0] > .05) & (mask[..., 0] < .5)
        for f in faces:
            new = cv2.resize(f, (x2 - x1, y2 - y1), interpolation=cv2.INTER_AREA if x2 - x1 < 256 else cv2.INTER_CUBIC).astype(np.float32)
            new += (old[ring] - new[ring]).mean(0)          # same skin tone at the edge, so nothing flickers
            frame = img.copy(); frame[y1:y2, x1:x2] = np.clip(old * (1 - mask) + new * mask, 0, 255)
            ff.stdin.write(label(life.move(frame, n)).tobytes()); n += 1
        t0 = time.time()
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg could not write the anchor")
    tmp.replace(out)
    work = time.time() - start
    import mlx.core as mx
    print(json.dumps({"file": str(out), "seconds": round(n / FPS, 2), "frames": n, "face_pixels": size, "work_seconds": round(work, 1), "lip_seconds": round(lip_s, 1),
                      "work_minutes_per_minute": round(work / (n / FPS), 2), "memory_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6),
                      "gpu_memory_mb": round(mx.get_peak_memory() / 1e6)}))


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))
