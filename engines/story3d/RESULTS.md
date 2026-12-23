# 3D story look: results

Tested on this Mac (shared with other jobs, so times vary). Cost: $0.
Pictures and videos are in `data/looktest/`, which is not in git.

## The short answer

Make each shot as a picture from the owner's character sheet, check it, then move the camera over it.
Do not model the characters by hand in code: that look is far from the sheets.

## Side by side

| Route | How close to the sheet | Time | Memory |
|---|---|---|---|
| People modelled in code (Blender) | Far. Reads as a simple toy; skin, hair, cloth and expression are clearly poorer. `handmade_vs_sheet.png` | under 1 s per 700x900 picture, 4 to 6 s to build | 2.1 GB |
| Picture from the sheet (FLUX.2 klein 4B, Apache 2.0) | Close when it passes the check. Many tries do not pass | 1 to 2 min per try, plus the check | up to 11.5 GB |

Not tested: the three.js look (dropped after the picture route won), Cycles, image-to-3D models,
image-to-video on this Mac, and the code-made person walking or talking.

## The check

Every shot gets three tries. Claude compares each with the sheet, and counts tails, legs, ears, horns and eyes.
If none passes, one repair is tried twice. If that fails too the answer is "none good" and no picture is saved.
One check of three pictures uses 17,000 to 31,000 tokens of the owner's plan; a repair adds about 27,000.
The checker is also an AI: it can miss a fault, so the owner's look at the film stays the real approval.

@@SHOTS@@

## What we learned about wording

- The reference must show the part that matters. A front view hides the cat's tail, and the model then invents one.
- Naming a second colour spreads it. "Orange at the base" gave a striped tail.
- One body crop, one face crop and a smaller place picture work better than whole sheets, and are faster.
- Ears are described by picture side, not by the animal's left and right.

## Camera move over a still

`layers.py` cuts the character out (macOS Vision), measures depth (Depth Anything V2 Small, Apache 2.0) and puts
the character's shadow on an empty copy of the place. `parallax.py` moves a Blender camera through it; the chest breathes.

- 6 seconds at 1080x1920, 30 fps: 65 to 68 s on a quiet Mac, 108 s on a busy one. Peak 2.4 GB.
- So a 45 second film needs about 8 to 14 minutes of rendering.
- It needs one extra picture per shot: the same place without the character.
- Good for calm shots. The character does not walk, blink, turn or talk. Those need image-to-video.
- Edges of white fur on a white wall are the weakest spot.
