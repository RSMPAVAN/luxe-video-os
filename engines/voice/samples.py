"""Makes the listening page data/voicetest/index.html: every voice reads the same four lines, names hidden.
Run in the voice environment. The real names go to key.json, which the page does not show."""
from __future__ import annotations

import html
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pyloudnorm
import soundfile as sf

import speak

OUT = speak.ROOT / "data" / "voicetest"
LINES = {
    "te": ["వెయ్యేళ్ల క్రితం, సముద్రాన్ని శాసించిన ఒక రాజ్యం ఉండేది. దాని పేరు శ్రీవిజయ.",
           "తంజావూరు నుంచి, రాజేంద్ర చోళుడు తన నౌకాదళాన్ని తూర్పు సముద్రం వైపు పంపాడు.",
           "ఆ యుద్ధంలో, రత్నాలతో మెరిసే విద్యాధర తోరణం అతని చేతికి చిక్కింది.",
           "మరి ఇంత గొప్ప విజయం, మన పాఠాల్లో ఎందుకు కనిపించదు?"],
    "en": ["A thousand years ago, one kingdom ruled the sea. Its name was Srivijaya.",
           "From Thanjavur, Rajendra Chola sent his fleet across the eastern ocean.",
           "In that war, the jewelled gate called Vidyadhara Torana fell into his hands.",
           "So why is such a great victory missing from our school books?"],
    "tale": [{"text": "ఆ రాత్రి, ఊరి చివరి ఇంట్లో దీపం, తనంతట తానే వెలిగింది.", "delivery": {"pace": .93, "lively": .9}},
             {"text": "లోపల ఎవరూ లేరు. కానీ తలుపు, మెల్లగా తెరుచుకుంది.", "delivery": {"pace": .88, "lively": .7, "gain": -2}},
             {"text": "రాజు ఒక అడుగు లోపలికి వేశాడు. అప్పుడే, వెనక నుంచి ఎవరో అతని పేరు పిలిచారు!", "delivery": {"pace": 1.06, "lively": 1.2, "gain": 1}},
             {"text": "ఆ గొంతు ఎవరిదో తెలుసా? పదేళ్ల క్రితం మాయమైన, అతని అన్నది!", "delivery": {"pace": .95, "lively": 1.2, "gain": 1}}],
    "sacred": ["విషం అన్ని వైపులా పాకుతోంది. శివయ్య మాత్రం ముందు భవానీ అమ్మవారి వైపు తిరిగారు.",
               "విషం తాగే ముందు ఆమెతో మాట్లాడారు. మరి అమ్మవారు ఏమంటారు?",
               "భాగవత పురాణం చెప్పే కథ ఇది. దేవతలు, రాక్షసులు అమృతం కోసం పాలసముద్రం చిలికారు.",
               "కానీ ముందు వచ్చింది అమృతం కాదు. హాలాహలం, ప్రాణాలు తీసే విషం!"],
    "potta": ["డైట్ రేపటి నుంచి బ్రో!", "ఒక్క వడ కదా!", "జిమ్ ఎందుకు బ్రో? నడక చాలు!"]}
CAST = {        # short lines in character
    "movie": ["Movie reviewer", "Big, warm, excitable film lover.", "బాబోయ్! ఇంటర్వెల్ సీన్ చూసి కుర్చీలోంచి లేచిపోయాను! పాప్ కార్న్ మొత్తం పక్కాయన మీద పడింది! కానీ సెకండాఫ్, అక్కడే ఉంది అసలు కథ!",
              "Oh my god! I jumped out of my chair at the interval! My popcorn landed on the man beside me! But the second half, that is the real story!"],
    "dog": ["Dog", "Young, excited, believes everything.", "ఏంటి! గడ్డివాము కింద నిధి ఉందా? నేను ఇప్పుడే తవ్వేస్తా! అందరూ రండి!",
            "What! There is treasure under the haystack? I am digging right now! Everybody come!"],
    "cat": ["Cat", "Dry, slow, unimpressed.", "నిధా. నిన్న చందమామ మన బావిలో పడిందని కూడా నమ్మావు. నేను పడుకుంటున్నాను.",
            "Treasure. Yesterday you believed the moon fell into our well. I am going to sleep."],
    "cow": ["Cow", "Warm, worried, kind.", "అయ్యో, నెమ్మదిగా తవ్వు. కాళ్లకు దెబ్బ తగులుతుంది. ముందు కాస్త తిను.",
            "Oh dear, dig slowly. You will hurt your paws. Eat a little first."],
    "buffalo": ["Buffalo", "Very deep, very slow, few words.", "తవ్వనీ. నా గడ్డి మాత్రం, ముట్టుకోవద్దు.", "Let him dig. Just do not touch my grass."]}
# language, role, file name, lines, title, note
GROUPS = [("te", "tale", "story", "tale", "Story series: the narrator", "Pulls you in, lively, full of suspense."),
          ("te", "POTTA MAN", "potta", "potta", "POTTA MAN", "Lazy, warm, sure of himself."),
          ("te", "news anchor", "news", "te", "News anchor",
           "Calm and clear. Two of these are tuned to the feel of Nithya's short recording. This group and the next two read the same four lines."),
          ("te", "storyteller", "telugu", "te", "Telugu storyteller", "For the history films. Deep, clear, true accent."),
          ("en", None, "english", "en", "English", "For the English version of the films."),
          ("te", "narrator", "shiva", "sacred", "Lord Shiva: the narrator (film on hold)", "Lines 1 to 4 of the script. Kept for later.")]
SPECIAL = ("character", "narrator", "tale", "POTTA MAN")


def pitch(x, rate):
    """Middle voice pitch in Hz, by self-similarity of short pieces."""
    n, step, got = int(rate * .05), int(rate * .02), []
    lo, hi = int(rate / 400), int(rate / 65)
    for i in range(0, len(x) - n - hi, step):
        a = x[i:i + n + hi]
        if np.sqrt(np.mean(a ** 2)) < .02:
            continue
        a = a - a.mean(); f = np.fft.rfft(a, 2 * len(a)); r = np.fft.irfft(np.abs(f) ** 2)[:hi]
        k = lo + int(np.argmax(r[lo:hi]))
        if r[k] > .45 * r[0]:
            got.append(rate / k)
    return round(float(np.median(got))) if got else 0


def sample(k, v, lines, f):
    """One sample file from one voice, and what was measured."""
    made = speak.speak(lines, k, OUT / "lines")
    gap = np.zeros(int(48000 * .55))
    x = np.concatenate([p for r in made for p in (sf.read(r["file"])[0], gap)][:-1])
    x *= 10 ** ((-18 - pyloudnorm.Meter(48000).integrated_loudness(x)) / 20)
    sf.write(f, x, 48000, subtype="PCM_16")
    warm = made[1:] or made
    return {"name": k, **v, "seconds": round(len(x) / 48000, 1), "pitch_hz": pitch(x, 48000),
            "work_seconds_per_minute": round(60 * sum(r["work_seconds"] for r in warm) / sum(r["seconds"] for r in warm), 1),
            "memory_mb": max(r["memory_mb"] for r in made), "match": min(r["match"] for r in made)}, made


def listen(jobs):
    """Local Whisper writes down every new line. Line by line, because it stops after about 450 Telugu tokens."""
    new = [j for j in jobs if not Path(j["file"] + ".heard.json").exists()]
    for i in range(0, len(new), 8):          # small lots, so other heavy work gets its turn
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as t:
            json.dump(new[i:i + 8], t); t.flush()
            p = subprocess.run([speak.ROOT / "scripts/heavy.sh", speak.PYTHON, speak.HERE / "check.py", t.name], capture_output=True, text=True, check=True)
        for r in json.loads(p.stdout.splitlines()[-1]):
            Path(r["file"] + ".heard.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
    return [json.loads(Path(j["file"] + ".heard.json").read_text(encoding="utf-8")) for j in jobs]


def card(group, name):
    return (f'<label class="card"><input type="radio" name="{group}" value="{name}"><b>{name}</b>'
            f'<audio controls preload="none" src="{name}.wav"></audio></label>')


def sounds():
    files = sorted((OUT / "animals").glob("*.wav"))
    row = "".join(f'<div class="card"><b>{f.stem.replace("_", " ")}</b><audio controls preload="none" src="animals/{f.name}"></audio></div>' for f in files)
    return f"<details><summary>Animal sounds ({len(files)})</summary><div class=\"row\">{row}</div></details>" if files else ""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    key, jobs, blocks, rng, all_ = {}, [], [], random.Random(1025), speak.voices()

    def add(k, v, lines, name):
        key[f"{name}.wav"], made = sample(k, v, lines, OUT / f"{name}.wav")
        jobs.extend({"file": r["file"], "sample": f"{name}.wav", "lang": v["lang"], "text": t if isinstance(t, str) else t["text"]} for r, t in zip(made, lines))

    for lang, role, name, text, title, note in GROUPS:
        chosen = [(k, v) for k, v in all_.items() if v["lang"] == lang and (v["role"] == role or role is None and v["role"] not in (*CAST, *SPECIAL))]
        rng.shuffle(chosen); cards = []
        for i, (k, v) in enumerate(chosen, 1):
            add(k, v, LINES[text], f"{name}_{i}"); cards.append(card(name, f"{name}_{i}"))
        blocks.append(f"<section><h2>{html.escape(title)}</h2><p>{html.escape(note)}</p>{''.join(cards)}</section>")
    farm = {"movie": [], "farm": []}
    for role, (title, note, te, en) in CAST.items():
        chosen = [(k, v) for k, v in all_.items() if v["role"] == role and v["lang"] == "te"]; rng.shuffle(chosen); cards = []
        for i, (k, v) in enumerate(chosen, 1):
            add(k, v, [te], f"{role}_{i}"); cards.append(card(role, f"{role}_{i}"))
        k, v = next((k, v) for k, v in all_.items() if v["role"] == role and v["lang"] == "en")
        add(k, v, [en], f"{role}_english")
        cards.append(f'<div class="card"><b>English</b><audio controls preload="none" src="{role}_english.wav"></audio></div>')
        farm["movie" if role == "movie" else "farm"].append(f"<h3>{title} <small>{note}</small></h3><div class=\"row\">{''.join(cards)}</div>")
    blocks.append(f"<section><h2>Movie reviews</h2>{''.join(farm['movie'])}</section>")
    blocks.append(f"<section><h2>The farm house</h2><p>Pick one Telugu voice for each animal.</p>{''.join(farm['farm'])}{sounds()}</section>")
    heard = {}
    for j, r in zip(jobs, listen(jobs)):
        heard.setdefault(j["sample"], []).append(r)
    for name, rs in heard.items():
        key[name].update(heard=[r["heard"] for r in rs], letters_heard_wrong=round(sum(r["wrong"] for r in rs) / len(rs), 3))
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "index.html").write_text(PAGE.replace("@GROUPS@", "".join(blocks)), encoding="utf-8")


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Choose the voices</title>
<style>body{margin:0;background:#f7f4ee;color:#1d1a16;font:17px/1.5 -apple-system,"Kohinoor Telugu",sans-serif}main{max-width:760px;margin:auto;padding:32px 20px 120px}
h1{margin:0 0 4px;font-size:28px}h2{margin:36px 0 0;font-size:21px}p{margin:2px 0 12px;color:#5d564c}small{color:#6d665b}
.card{display:flex;gap:12px;align-items:center;padding:12px 14px;margin:8px 0;background:#fff;border:1px solid #ddd5c7;border-radius:10px;cursor:pointer}
.card:has(:checked){border-color:#1d6b5c;box-shadow:0 0 0 1px #1d6b5c}.card b{min-width:88px;font-weight:600}audio{flex:1;height:36px;min-width:0}input{width:20px;height:20px;accent-color:#1d6b5c}
summary{margin:22px 0 8px;cursor:pointer}h3{margin:18px 0 4px;font-size:17px}h3 small{font-weight:400}.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:8px}.row .card{flex-wrap:wrap;margin:0}.row audio{flex-basis:100%}footer{position:fixed;inset:auto 0 0;background:#1d1a16;color:#fff;padding:14px 20px;text-align:center}@media(max-width:560px){.card{flex-wrap:wrap}audio{flex-basis:100%}}</style>
<main><h1>Choose the voices</h1><p>Pick one in each group. All are equally loud, and the real names are hidden. Use headphones if you can.</p>@GROUPS@</main>
<footer id="f">Pick one voice in each group</footer>
<script>document.addEventListener('change',()=>{const c=[...document.querySelectorAll('input:checked')].map(i=>i.value);f.textContent='Send this to Claude: '+c.join(', ')});
document.addEventListener('play',e=>document.querySelectorAll('audio').forEach(a=>a!==e.target&&a.pause()),true)</script></html>"""

if __name__ == "__main__":
    main()
