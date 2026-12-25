"""How a person in a clip moves, in numbers. Runs in data/models/venv-talk, which has OpenCV and MediaPipe. news/anchor.py starts it and decides.

    python news/anchor_measure.py clip.mp4 face_landmarker.task      prints one line of JSON

All lengths are parts of the face's width, so a near and a far anchor are measured alike. The camera's own movement is taken out first:
a still picture that is slowly zoomed must not look like a person who moves."""
from __future__ import annotations

import json
import sys

RATE, WINDOW, LAG = 12.5, 20.0, 5                             # looks per second; seconds of each part looked at; looks between two compared pictures (0.4 s)
FAST = .05                                                    # a hand that goes this far in 0.4 s moves


def windows(seconds: float) -> list[tuple[float, float]]:
    """The whole clip when it is short, else its start, middle and end."""
    if seconds <= 3 * WINDOW:
        return [(0.0, seconds)]
    return [(0.0, WINDOW), ((seconds - WINDOW) / 2, (seconds + WINDOW) / 2), (seconds - WINDOW, seconds)]


def blinks(closed: list[float]) -> int:
    """Short closings of both eyes. Eyes that stay shut for longer than half a second are not a blink."""
    s = sorted(closed)
    line, n, run = max(.28, (s[len(s) // 2] if s else 0) + .18), 0, 0
    for v in [*closed, 0]:
        if v > line:
            run += 1
        else:
            n += 1 <= run <= RATE / 2
            run = 0
    return n


def main(clip: str, model: str) -> dict:
    import cv2
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python as tasks
    from mediapipe.tasks.python import vision
    det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=tasks.BaseOptions(model_asset_path=model), num_faces=2, output_face_blendshapes=True))
    cap = cv2.VideoCapture(clip)
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 25, cap.get(cv2.CAP_PROP_FRAME_COUNT)
    seconds = total / fps
    spread = lambda v: float(np.percentile(v, 95) - np.percentile(v, 5)) if len(v) > 4 else 0.0
    parts, looks, faces, crowd, closed_n = [], 0, 0, 0, 0
    for t0, t1 in windows(seconds):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t0 * fps))
        step, i, small, rows = max(1, round(fps / RATE)), -1, [], []
        while i + 1 < (t1 - t0) * fps:
            ok, img = cap.read()
            if not ok:
                break
            i += 1
            if i % step:
                continue
            looks += 1
            r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img[..., ::-1])))
            crowd += len(r.face_landmarks) > 1
            if not r.face_landmarks:
                rows.append(None)
                small.append(None)
                continue
            faces += 1
            p = np.array([[q.x * img.shape[1], q.y * img.shape[0]] for q in r.face_landmarks[0]])
            b = {x.category_name: x.score for x in r.face_blendshapes[0]}
            rows.append((p, (b["eyeBlinkLeft"] + b["eyeBlinkRight"]) / 2, max(b["browInnerUp"], (b["browOuterUpLeft"] + b["browOuterUpRight"]) / 2, (b["browDownLeft"] + b["browDownRight"]) / 2), b["jawOpen"]))
            small.append(img)
        good = [k for k, r in enumerate(rows) if r]
        if len(good) < 10:
            continue
        fw = float(np.median([np.linalg.norm(rows[k][0][454] - rows[k][0][234]) for k in good]))
        k_ = 60 / fw                                          # every clip is looked at with a face 60 dots wide
        first = rows[good[0]][0] * k_
        gray = {k: cv2.cvtColor(cv2.resize(small[k], None, fx=k_, fy=k_, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for k in good}
        h, w = gray[good[0]].shape
        # the room around the person: points there show what the camera does
        room, (cx, cy) = np.full((h, w), 255, np.uint8), first[1]
        room[max(0, int(cy - 75)):, max(0, int(cx - 130)):int(cx + 130)] = 0
        pts = cv2.goodFeaturesToTrack(gray[good[0]], 120, .02, 8, mask=room)
        flat, head, turn, tilt = {}, [], [], []
        for k in good:
            m = None
            if pts is not None and len(pts) >= 8:
                q, st, _ = cv2.calcOpticalFlowPyrLK(gray[good[0]], gray[k], pts, None, winSize=(21, 21), maxLevel=3)
                on = st.ravel() == 1
                if on.sum() >= 6:
                    m, _ = cv2.estimateAffinePartial2D(q[on], pts[on], method=cv2.RANSAC, ransacReprojThreshold=1.0)
            m = np.array([[1, 0, 0], [0, 1, 0]], float) if m is None else m
            p = (rows[k][0] * k_) @ m[:, :2].T + m[:, 2]
            flat[k] = cv2.warpAffine(gray[k], m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            ear = (p[234] + p[454]) / 2
            head.append(p[168] / 60)
            turn.append((p[1][0] - ear[0]) / 60)              # sideways only: an opening mouth alone already lifts the measured nose
            tilt.append(np.degrees(np.arctan2(*(p[263] - p[33])[::-1])))
        head = np.array(head)
        # skin has the colour of this person's cheeks. Below the neck, skin is arms and hands
        chin = first[152]
        ref = cv2.cvtColor(cv2.resize(small[good[0]], (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2YCrCb).astype(np.float32)
        cheek = np.median([ref[int(first[n][1]) - 1:int(first[n][1]) + 2, int(first[n][0]) - 1:int(first[n][0]) + 2].reshape(-1, 3).mean(0) for n in (50, 280, 205, 425, 151)], axis=0)
        speeds, moving, seen = [], [], []
        for a, b in zip(good, good[LAG:]):
            if b - a != LAG:
                continue
            f = cv2.calcOpticalFlowFarneback(flat[a], flat[b], None, .5, 4, 17, 3, 5, 1.1, 0) / 60
            y0, y1, x0, x1 = int(chin[1] + 18), int(min(h, chin[1] + 75)), int(max(0, cx - 55)), int(min(w, cx + 55))
            torso = np.median(f[y0:y1, x0:x1].reshape(-1, 2), axis=0) if y1 > y0 else np.zeros(2)
            speeds.append(float(np.linalg.norm(torso)))
            img = cv2.cvtColor(cv2.resize(small[b], (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2YCrCb).astype(np.float32)
            skin = (np.abs(img[..., 1] - cheek[1]) < 11) & (np.abs(img[..., 2] - cheek[2]) < 13) & (img[..., 0] > cheek[0] * .35)
            skin[:int(min(h, chin[1] + 34))] = False
            skin[:, :max(0, int(cx - 150))] = False
            skin[:, int(cx + 150):] = False
            seen.append(float(skin.sum()) / 3600)
            moving.append(float((skin & (np.linalg.norm(f - torso, axis=2) > FAST)).sum()) / 3600)
        eyes = [rows[k][1] for k in good]
        closed_n += blinks(eyes)
        on = [m > .05 for m in moving]
        parts.append({"seconds": t1 - t0, "travel": max(spread(head[:, 0]), spread(head[:, 1])), "turn": spread(turn), "tilt": spread(tilt), "brows": spread([rows[k][2] for k in good]),
                      "mouth": spread([rows[k][3] for k in good]), "body": float(np.percentile(speeds, 90)) if speeds else 0.0, "hands_seen": float(np.median(seen)) if seen else 0.0,
                      "hands_share": sum(on) / len(on) if on else 0.0, "gestures": sum(b and not a for a, b in zip([False, *on], on))})
    looked = sum(p["seconds"] for p in parts)
    mean = lambda k: round(sum(p[k] * p["seconds"] for p in parts) / looked, 4) if looked else 0.0
    return {"seconds": round(seconds, 2), "looked_at": round(looked, 1), "face_seen": round(faces / max(1, looks), 3), "two_faces": round(crowd / max(1, looks), 3), "blinks": closed_n,
            "blinks_per_minute": round(closed_n * 60 / looked, 1) if looked else 0.0, **{k: mean(k) for k in ("travel", "turn", "tilt", "brows", "mouth", "body", "hands_seen", "hands_share")},
            "gestures": sum(p["gestures"] for p in parts)}


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:3])))
