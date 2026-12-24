"""Asks for the free Gemini key, tests it, keeps it in .env on this Mac only, and makes one voice sample for every LUXE character."""
import getpass
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engines/voice"))
import gemini  # noqa: E402

ENV, OUT = ROOT / ".env", ROOT.parent / "LUXE Pictures" / "10 Gemini voices"
WAY = "Natural everyday Telugu of Andhra and Telangana, as people talk at home, with soft dental sounds, never bookish, never like a reader. "
CAST = {
    "1 Storyteller": ("Algieba", "A warm friendly storyteller, curious, small pauses before surprises.", "ఒక చిన్న రాయి. దాని కోసం ఎంతో మంది రాజులు కొట్టుకున్నారు! దాని పేరు కోహినూర్. ఇప్పుడు అది లండన్ లో ఉంది. కానీ, అది అక్కడికి ఎలా వెళ్ళింది? అదే మన కథ."),
    "2 News anchor": ("Kore", "A calm clear news presenter, friendly and exact.", "నమస్కారం! ఈరోజు ముఖ్యమైన వార్తలు, ఒక్క నిమిషంలో చూద్దాం. వార్త చిన్నగా, విషయం క్లియర్ గా. చివరి వరకు చూడండి."),
    "3 Potta Man": ("Zubenelgenubi", "A lazy, funny, relaxed man who loves food and is sure of himself.", "డైట్ రేపటి నుంచి చేద్దాం. ఈరోజు మాత్రం బిర్యానీ! నిన్న కూడా ఇదే చెప్పాను కదా? అవును, రేపు కూడా ఇదే చెప్తాను."),
    "4 Movie reviewer": ("Algenib", "A big excited film fan talking to his friends.", "సినిమా చూశాను. ఫస్ట్ హాఫ్ సూపర్! సెకండ్ హాఫ్ కొంచెం స్లో. పాటలు బాగున్నాయి. ఫ్యామిలీతో కలిసి హాయిగా చూడొచ్చు."),
    "5 Dog": ("Puck", "A small excited puppy in a cartoon, quick, brave and scared at once.", "ఆగండి! తలుపు దగ్గర ఎవరో ఉన్నారు! నా నీడ ఇంత పెద్దగా ఉంటుందా? అయితే నేను చాలా బలవంతుడిని!"),
    "6 Cat": ("Despina", "A bored sleepy cat in a cartoon, dry and slow.", "అది నువ్వే కదా. అది నీ నీడ. నన్ను నిద్రపోనివ్వు. పొద్దున మాట్లాడుకుందాం."),
    "7 Cow": ("Sulafat", "A loving motherly cow in a cartoon, soft and slow.", "నాన్నా, జాగ్రత్త. చీకటి పడుతోంది, లోపలికి రా. అన్నం తిన్నావా? ముందు తిను, తర్వాత ఆడుకో."),
    "8 Buffalo": ("Charon", "A huge calm buffalo in a cartoon, very deep, very slow, nothing worries him.", "నీ నీడ పడుకుంది. నువ్వు కూడా పడుకో. తొందర ఎందుకు? రేపు కూడా రోజే కదా."),
}


def main() -> None:
    print("\nLUXE: Gemini voices\n\n1. Open https://aistudio.google.com/apikey and sign in.\n2. Press Create API key and copy it.\n3. Do not add a card or billing: without it, it stays free.\n")
    key = getpass.getpass("Paste the key here and press Enter (it stays invisible): ").strip()
    if not key:
        sys.exit("No key was given. Nothing was saved.")
    OUT.mkdir(parents=True, exist_ok=True)
    saved = False
    for name, (voice, style, text) in CAST.items():
        try:
            wav = gemini.speak(key, text, voice, WAY + style)
        except (gemini.Refused, OSError) as e:
            if not saved:
                sys.exit(f"\nIt did not work: {e}\nNothing was saved. Check the key, then open this again.")
            print(f"  {name}: not made ({e})")
            continue
        if not saved:
            keep = [x for x in (ENV.read_text().splitlines() if ENV.exists() else []) if not x.startswith("GEMINI_API_KEY")]
            with os.fdopen(os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                f.write("\n".join([*keep, f"GEMINI_API_KEY={key}"]) + "\n")
            os.chmod(ENV, 0o600)
            saved = True
            print("\nThe key works and is saved on this Mac.\n")
        (OUT / f"{name}.wav").write_bytes(wav)
        print(f"  {name}: ready")
    subprocess.run(["open", str(OUT)], check=False)
    print("\nDone. The folder with the voices is open. You can close this window.")


if __name__ == "__main__":
    main()
