"""Everybody who can appear in a film, by name."""
from .human import Human, merge, vary

ARULMOLI = dict(          # original character: a young shipbuilder of the Chola coast
    name="shipwright", skin="#9A5932", accent="#D6432B", moustache="thin",
    head=dict(jaw=.78, chin=.25, cheeks=.28, nose=.150, nose_len=.31, eye_r=.255, mouth_w=.33, lip=1.05),
    clothes=["dhoti", "sash", "uppercloth", "earrings", "bangles", "armlet"],
)
CAST = dict(shipwright=ARULMOLI, person={})


def build(name, **over):
    if name == "potta_man":
        from .potta_man import build as b
        return b(over)
    base, _, seed = name.partition("#")
    spec = merge(CAST[base], over)
    return Human(vary(spec, int(seed)) if seed else spec)
