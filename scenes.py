"""The shot vocabulary.

A script beat names a scene the way it already names a card type. Every
builder returns a plain scene spec, so scenes are data and stay inspectable.

    scenes.counter_question(words, 15.5, label="IS IT THE SAME?")

Real artwork replaces the placeholder PNGs under the same asset names with
the same pivots. No scene builder changes when that happens.
"""
import math
import re

CAP_STYLE = {"size": 44, "bg": [18, 20, 24, 215], "tail": 7}
RED = [214, 58, 48, 235]
DARK = [52, 74, 94, 245]      # slate: must read as a plate on the dark rooms
PANEL = [30, 42, 52, 255]        # a step up from the card canvas (18,26,33)
WHITE = [255, 255, 255, 255]
AMBER = [247, 205, 70, 255]      # visuals.AMBER: the colour of the point


# ----------------------------------------------------------------- timings
def estimate_words(line, wps=2.55):
    """Stand-in word timings, length-weighted with pauses at punctuation.

    The pipeline passes REAL timings from edge-tts WordBoundary events; this
    exists only so scenes can be tuned before a voice track exists.
    """
    out, t = [], 0.35
    for raw in line.split():
        w = re.sub(r"[^\w'%-]", "", raw)
        if not w:
            continue
        dur = 0.085 + 0.052 * len(w)
        out.append({"word": w, "start": t, "end": t + dur})
        t += dur + 0.035
        if raw.endswith((".", "?", "!")):
            t += 0.42
        elif raw.endswith((",", ";", ":")):
            t += 0.18
    scale = (len(out) / wps) / t if t else 1.0
    for w in out:
        w["start"] = round(w["start"] * scale, 3)
        w["end"] = round(w["end"] * scale, 3)
    return out


def duration_for(words, tail=1.1):
    return round(words[-1]["end"] + tail, 2) if words else 4.0


# ------------------------------------------------------------- ingredients
def person(who, x, y, z=30, facing=1, talking=False, arm_rot=None,
           scale=1.0, prefix=None):
    """Four layers that behave as one character: body, head, mouth, arm.

    facing  1 = arm hangs on the right,  -1 = on the left (reaching inward)
    """
    p = prefix or who
    rest = arm_rot if arm_rot is not None else (-84 if facing > 0 else 264)
    sx = 62 * facing * scale
    layers = [
        {"id": f"{p}_body", "asset": f"{who}_body", "pos": [x, y], "z": z,
         "scale": scale},
        {"id": f"{p}_head", "asset": f"{who}_head", "pos": [x, y], "z": z + 5,
         "scale": scale},
        {"id": f"{p}_arm", "asset": f"{who}_arm",
         "pos": [x + sx, y + 42 * scale], "z": z + 10, "rot": rest,
         "scale": scale},
    ]
    if talking:
        layers.append({"id": f"{p}_mouth", "lipsync": who,
                       "pos": [x, y - 35 * scale], "z": z + 6, "scale": scale})
    return layers


def label(lid, text, pos, z=150, size=56, colour=None, hidden=True):
    return {"id": lid, "kind": "text", "text": text, "pos": list(pos), "z": z,
            "size": size, "bg": colour or RED, "alpha": 0 if hidden else 1}


def caption(pos=(960, 1000), z=200):
    return dict({"id": "cap", "kind": "caption", "pos": list(pos), "z": z},
                **CAP_STYLE)


def slide_in(lid, x_from, x_to, t0, t1, hold=None):
    """Move a label on screen and fade it in; optionally fade it out later."""
    out = [{"layer": lid, "prop": "x", "from": x_from, "to": x_to,
            "t": [t0, t1]},
           {"layer": lid, "prop": "alpha",
            "keys": [[t0, 0], [t0 + (t1 - t0) * 0.6, 1]]}]
    if hold is not None:
        out.append({"layer": lid, "prop": "alpha",
                    "keys": [[hold, 1], [hold + 0.5, 0]]})
    return out


def push_in(duration, to=1.075):
    return [{"prop": "zoom", "from": 1.0, "to": to, "t": [0, duration],
             "ease": "linear"}]


def decay_curve(n=100, w=1200, h=620, a=1.9, k1=1.6, k2=4.2, step=0.09):
    """Plasma concentration against time -- the shape behind every
    bioequivalence conversation."""
    peak = max(a * (math.exp(-k1 * i * step) - math.exp(-k2 * i * step))
               for i in range(n))
    return [[60 + i * (w - 90) / n,
             (h - 60) - (h - 130) * (a * (math.exp(-k1 * i * step)
                                          - math.exp(-k2 * i * step))) / peak]
            for i in range(n)]


def _scene(bg, layers, anim, words, duration, **kw):
    return dict({"size": [1920, 1080], "fps": 30, "duration": duration,
                 "bg": bg, "words": words,
                 "layers": layers + [caption()], "anim": anim}, **kw)


# ------------------------------------------------------------------ scenes
def counter_question(words, duration, label_a="IS IT THE SAME?",
                     label_b="BIOEQUIVALENCE", graph=True):
    """Pharmacy counter. A customer puts something down and asks.

    graph  draw the plasma-concentration curve top left. It is a
           bioequivalence picture: set False for any other subject.
    """
    layers = (person("chemist", 640, 470, talking=True)
              + person("customer", 1300, 480, facing=-1)
              + [{"id": "counter", "asset": "counter", "pos": [960, 880],
                  "z": 60},
                 {"id": "strip", "asset": "strip", "pos": [960, 845], "z": 65,
                  "alpha": 0},
                 label("lab1", label_a, (-400, 215), size=62),
                 label("lab2", label_b, (2300, 305), size=52, colour=DARK),
                 {"id": "graph", "kind": "curve", "points": decay_curve(),
                  "w": 1200, "h": 620, "pos": [95, 95], "z": 120,
                  "scale": 0.5, "alpha": 0, "reveal": 0}])
    d = duration
    anim = push_in(d) + [
        {"layer": "customer_arm", "prop": "rot",
         "keys": [[d * .05, 264], [d * .13, 296], [d * .16, 296],
                  [d * .22, 264]]},
        {"layer": "strip", "prop": "alpha", "from": 0, "to": 1,
         "t": [d * .115, d * .135]},
        {"layer": "strip", "prop": "y", "from": 800, "to": 845,
         "t": [d * .115, d * .15], "ease": "out"},
        {"layer": "chemist_arm", "prop": "rot",
         "keys": [[d * .26, -84], [d * .33, -46], [d * .81, -46],
                  [d * .87, -82]]},
        {"layer": "graph", "prop": "alpha", "from": 0, "to": 1,
         "t": [d * .59, d * .63]},
        {"layer": "graph", "op": "wipe", "prop": "reveal",
         "t": [d * .61, d * .92], "ease": "out"},
    ] + slide_in("lab1", -400, 330, d * .17, d * .22, hold=d * .48) \
      + slide_in("lab2", 2300, 1560, d * .49, d * .54)
    if not graph:
        layers = [l for l in layers if l.get("id") != "graph"]
        anim = [a for a in anim if a.get("layer") != "graph"]
    return _scene("bg_pharmacy", layers, anim, words, duration)


def desk_decision(words, duration, label_a="GAZETTE NOTIFICATION"):
    """A file on a desk gets stamped. Use for rules coming into force."""
    layers = (person("inspector", 900, 440, talking=True)
              + [{"id": "desk", "asset": "desk", "pos": [960, 860], "z": 60},
                 {"id": "files", "asset": "file_stack", "pos": [1290, 860],
                  "z": 65},
                 {"id": "stamp", "asset": "stamp", "pos": [1290, 560],
                  "z": 70, "alpha": 0},
                 label("lab1", label_a, (2300, 230), size=54, colour=DARK)])
    d = duration
    anim = push_in(d, 1.06) + [
        {"layer": "stamp", "prop": "alpha", "from": 0, "to": 1,
         "t": [d * .22, d * .27]},
        {"layer": "stamp", "prop": "y",
         "keys": [[d * .27, 560], [d * .36, 742], [d * .42, 742],
                  [d * .50, 560], [d * .58, 742], [d * .64, 742],
                  [d * .72, 575]]},
        {"layer": "inspector_arm", "prop": "rot",
         "keys": [[d * .20, -84], [d * .30, -38], [d * .70, -38],
                  [d * .80, -84]]},
    ] + slide_in("lab1", 2300, 1240, d * .30, d * .36)
    return _scene("bg_office", layers, anim, words, duration)


def factory_line(words, duration, label_a="ONE BATCH"):
    """Cartons move past a machine. Use for manufacturing and scale."""
    layers = (person("worker", 460, 470, facing=1)
              + [{"id": "machine", "asset": "machine", "pos": [1150, 790],
                  "z": 40},
                 {"id": "belt", "asset": "belt", "pos": [960, 820], "z": 55}]
              + [{"id": f"box{i}", "asset": "carton",
                  "pos": [-200 + i * 300, 797], "z": 58} for i in range(6)]
              + [label("lab1", label_a, (960, 200), size=58)])
    d = duration
    anim = push_in(d, 1.05) + [
        {"layer": f"box{i}", "prop": "x", "from": -220 + i * 300,
         "to": -220 + i * 300 + 2300, "t": [0, d], "ease": "linear"}
        for i in range(6)
    ] + [{"layer": "worker_arm", "prop": "rot",
          "keys": [[d * .15, -84], [d * .25, -52], [d * .45, -84],
                   [d * .55, -52], [d * .75, -84]]},
         {"layer": "lab1", "prop": "alpha",
          "keys": [[d * .18, 0], [d * .26, 1]]}]
    return _scene("bg_factory", layers, anim, words, duration)


def lab_test(words, duration, title="WHAT THE TEST MEASURES"):
    """A bench, an instrument, and a curve that draws itself on a board."""
    layers = (person("scientist", 420, 470, talking=True)
              + [{"id": "bench", "asset": "counter", "pos": [960, 880],
                  "z": 60},
                 {"id": "instrument", "asset": "instrument",
                  "pos": [1480, 876], "z": 65},
                 {"id": "flask", "asset": "flask", "pos": [1080, 876],
                  "z": 65},
                 {"id": "board", "asset": "board", "pos": [1180, 120],
                  "z": 40, "scale": 0.62, "alpha": 0},
                 {"id": "graph", "kind": "curve", "points": decay_curve(),
                  "w": 1200, "h": 620, "pos": [1210, 140], "z": 45,
                  "scale": 0.47, "alpha": 0, "reveal": 0},
                 label("lab1", title, (-700, 210), size=50, colour=DARK)])
    d = duration
    anim = push_in(d, 1.05) + [
        {"layer": "board", "prop": "alpha", "from": 0, "to": 1,
         "t": [d * .18, d * .24]},
        {"layer": "graph", "prop": "alpha", "from": 0, "to": 1,
         "t": [d * .26, d * .31]},
        {"layer": "graph", "op": "wipe", "prop": "reveal",
         "t": [d * .30, d * .80], "ease": "out"},
        {"layer": "scientist_arm", "prop": "rot",
         "keys": [[d * .30, -84], [d * .40, -30], [d * .85, -30],
                  [d * .93, -84]]},
    ] + slide_in("lab1", -700, 470, d * .10, d * .17)
    return _scene("bg_lab", layers, anim, words, duration)


def data_curve(words, duration, title="PLASMA CONCENTRATION",
               x_label="TIME", y_label="CONCENTRATION"):
    """Full-screen data graphic. Data stays code -- it is never artwork."""
    layers = [
        {"id": "graph", "kind": "curve", "points": decay_curve(n=140),
         "w": 1200, "h": 620, "pos": [330, 250], "z": 40, "scale": 1.0,
         "reveal": 0},
        label("ttl", title, (960, 140), size=62, colour=DARK, hidden=False),
        label("xl", x_label, (1180, 930), size=34, colour=DARK),
        label("yl", y_label, (300, 190), size=34, colour=DARK),
    ]
    d = duration
    anim = [
        {"layer": "graph", "op": "wipe", "prop": "reveal",
         "t": [d * .12, d * .82], "ease": "out"},
        {"prop": "zoom", "from": 1.03, "to": 1.0, "t": [0, d * .5]},
        {"layer": "xl", "prop": "alpha", "keys": [[d * .70, 0], [d * .78, 1]]},
        {"layer": "yl", "prop": "alpha", "keys": [[d * .76, 0], [d * .84, 1]]},
    ]
    return _scene("bg_plain", layers, anim, words, duration)


def compare_two(words, duration, left="INNOVATOR", right="GENERIC",
                left_asset="strip", right_asset="strip", verdict=None,
                left_figure=None, right_figure=None, bg="bg_plain"):
    """Two things side by side. The channel's most common shot.

    With left_figure/right_figure it needs no artwork at all: each side is a
    large figure on a panel, drawn in code. Layout sits above y=720 so burned
    subtitles at the bottom of the frame never land on it.
    """
    if left_figure or right_figure:
        def panel(lid, fig, x, fg):
            return {"id": lid, "kind": "text", "text": fig, "pos": [x, 400],
                    "z": 50, "size": 168, "pad": 64, "radius": 18,
                    "bg": PANEL, "fg": fg, "alpha": 0}
        layers = [
            panel("L", left_figure or "", 560, WHITE),
            panel("R", right_figure or "", 1360, AMBER),
            label("ll", left, (560, 610), size=46, colour=DARK),
            label("rl", right, (1360, 610), size=46),
            label("vd", verdict or "SAME LAW", (960, 730), size=50,
                  colour=RED),
        ]
    else:
        layers = [
            {"id": "L", "asset": left_asset, "pos": [560, 520], "z": 50,
             "scale": 2.2, "alpha": 0},
            {"id": "R", "asset": right_asset, "pos": [1360, 520], "z": 50,
             "scale": 2.2, "alpha": 0},
            label("ll", left, (560, 740), size=52, colour=DARK),
            label("rl", right, (1360, 740), size=52),
            label("vd", verdict or "SAME ACTIVE INGREDIENT", (960, 838),
                  size=46, colour=DARK),
        ]
    fx = 1 if (left_figure or right_figure) else 0
    lx = (380, 560) if not fx else (500, 560)
    rx = (1540, 1360) if not fx else (1420, 1360)
    d = duration
    anim = [
        {"layer": "L", "prop": "alpha", "from": 0, "to": 1, "t": [d*.06, d*.14]},
        {"layer": "L", "prop": "x", "from": lx[0], "to": lx[1],
         "t": [d*.06, d*.18]},
        {"layer": "R", "prop": "alpha", "from": 0, "to": 1, "t": [d*.20, d*.28]},
        {"layer": "R", "prop": "x", "from": rx[0], "to": rx[1],
         "t": [d*.20, d*.32]},
        {"layer": "ll", "prop": "alpha", "keys": [[d*.18, 0], [d*.24, 1]]},
        {"layer": "rl", "prop": "alpha", "keys": [[d*.32, 0], [d*.38, 1]]},
        {"layer": "vd", "prop": "alpha", "keys": [[d*.56, 0], [d*.64, 1]]},
        {"prop": "zoom", "from": 1.0, "to": 1.05, "t": [0, d], "ease": "linear"},
    ]
    return _scene(bg, layers, anim, words, duration)


def statement(words, duration, lines, kicker=None, accent=None,
              bg="bg_canvas"):
    """Large type, a rule that draws itself, a slow push. No artwork.

    lines   1-3 short lines, set big. Keep each under ~16 characters.
    accent  index of the line set in amber (the one that carries the point)
    kicker  small red label above the block (a source, a paragraph number)

    The block is centred on y=430 and the rule sits above y=700, so burned
    subtitles at the bottom of the frame never land on the type.
    """
    lines = [str(s) for s in lines][:3]
    longest = max((len(s) for s in lines), default=1)
    size = int(max(72, min(138, 1560 / (0.66 * longest))))
    step = int(size * 1.22)
    top = 430 - step * (len(lines) - 1) / 2
    d = duration
    layers, anim = [], []
    for k, text in enumerate(lines):
        y = top + k * step
        layers.append({"id": f"ln{k}", "kind": "text", "text": text,
                       "pos": [960, y], "z": 50, "size": size, "pad": 6,
                       "plate": False, "alpha": 0,
                       "fg": AMBER if k == accent else WHITE})
        t0 = min(0.35 + k * 0.6, d * 0.45)
        anim += [{"layer": f"ln{k}", "prop": "alpha",
                  "keys": [[t0, 0], [t0 + 0.45, 1]]},
                 {"layer": f"ln{k}", "prop": "y", "from": y + 34, "to": y,
                  "t": [t0, t0 + 0.6], "ease": "out"}]
    rule_y = top + (len(lines) - 1) * step + size * 0.78
    rule_w = 1100
    layers.append({"id": "rule", "kind": "curve", "axes": False,
                   "points": [[i * rule_w / 99, 10] for i in range(100)],
                   "w": rule_w, "h": 20, "pos": [960 - rule_w / 2, rule_y],
                   "z": 45, "reveal": 0, "color": RED[:3] + [255],
                   "width": 8})
    r0 = min(0.35 + len(lines) * 0.6, d * 0.6)
    anim.append({"layer": "rule", "op": "wipe", "prop": "reveal",
                 "t": [r0, r0 + 0.9], "ease": "out"})
    if kicker:
        ky = top - size * 0.95
        layers.append(label("kick", kicker, (960, ky), size=40, hidden=True))
        anim.append({"layer": "kick", "prop": "alpha",
                     "keys": [[0.1, 0], [0.45, 1]]})
    anim += push_in(d, 1.06)
    return _scene(bg, layers, anim, words, duration)


CATALOGUE = {
    "counter_question": counter_question,
    "desk_decision":    desk_decision,
    "factory_line":     factory_line,
    "lab_test":         lab_test,
    "data_curve":       data_curve,
    "compare_two":      compare_two,
    "statement":        statement,
}

# Scenes that need no artwork at all.
ART_FREE = {"statement", "compare_two"}

# Scenes whose every asset now has finished art in art/png (Dec 2026 set).
# data_curve is left out until it has been rendered and checked on the new
# light bg_plain. The pipeline refuses anything not in this set.
PUBLISHABLE = ART_FREE | {"counter_question", "desk_decision",
                          "factory_line", "lab_test"}


def build(name, line, **params):
    """What a script beat calls: a scene name plus its narration line."""
    if name not in CATALOGUE:
        raise KeyError(f"unknown scene '{name}'. "
                       f"Have: {', '.join(sorted(CATALOGUE))}")
    words = estimate_words(line)
    return CATALOGUE[name](words, duration_for(words), **params)
