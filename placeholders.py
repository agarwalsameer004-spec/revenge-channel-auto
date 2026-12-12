"""Throwaway placeholder assets.

Generates flat-colour stand-ins for every asset the real library will hold,
so the motion engine can be built and tested before any artwork exists.

Each asset is an RGBA PNG plus a PIVOT: the point inside the image that gets
placed at the layer's stage position, and the point rotation happens around.
Pivots and proportions are the part that survives -- when real art arrives it
drops in at the same names with the same pivots and nothing else changes.
"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080

# Flat placeholder palette. Deliberately ugly: judge the motion, not the art.
C = {
    "wall":    (214, 219, 226, 255),
    "floor":   (176, 184, 196, 255),
    "counter": (138, 110,  78, 255),
    "shelf":   (158, 130,  96, 255),
    "skin":    (236, 198, 166, 255),
    "coat":    (238, 242, 248, 255),
    "shirt":   ( 92, 128, 176, 255),
    "trouser": ( 70,  78,  92, 255),
    "mouth":   (150,  70,  70, 255),
    "strip":   (226, 170,  52, 255),
    "ink":     ( 40,  44,  52, 255),
}


def _font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _tag(img, text):
    """Stamp the asset name on it so every piece is identifiable on screen."""
    d = ImageDraw.Draw(img)
    f = _font(max(11, min(20, img.width // 9)))
    d.text((4, 2), text, font=f, fill=(20, 20, 20, 190))
    return img


def _new(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


# ---------------------------------------------------------------- backgrounds
def bg_pharmacy():
    img = Image.new("RGBA", (W, H), C["wall"])
    d = ImageDraw.Draw(img)
    d.rectangle([0, 760, W, H], fill=C["floor"])
    for i in range(3):                      # suggestion of back shelving
        y = 210 + i * 130
        d.rectangle([120, y, 760, y + 22], fill=C["shelf"])
    _tag(img, "bg_pharmacy  [PLACEHOLDER]")
    return img, (W // 2, H // 2)


# ----------------------------------------------------------------- furniture
def counter():
    img = _new(1500, 300)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 40, 1500, 300], fill=C["counter"])
    d.rectangle([0, 0, 1500, 40], fill=(162, 132, 96, 255))
    _tag(img, "counter")
    return img, (750, 20)                   # pivot: middle of the worktop


# ---------------------------------------------------------------- characters
def _body(colour, w=240, h=430, tag="body"):
    img = _new(w, h)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([20, 0, w - 20, h - 90], 42, fill=colour)
    d.rectangle([48, h - 100, w - 48, h], fill=C["trouser"])
    _tag(img, tag)
    return img, (w // 2, 0)                 # pivot: base of the neck


def _head(w=170, h=185, tag="head"):
    img = _new(w, h)
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, w, h], fill=C["skin"])
    d.ellipse([46, 66, 68, 88], fill=C["ink"])      # eyes
    d.ellipse([w - 68, 66, w - 46, 88], fill=C["ink"])
    _tag(img, tag)
    return img, (w // 2, h - 14)            # pivot: where it meets the neck


def _arm(colour, length=210, tag="arm"):
    img = _new(length + 40, 86)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 22, length, 64], 21, fill=colour)
    d.ellipse([length - 16, 10, length + 38, 76], fill=C["skin"])   # hand
    _tag(img, tag)
    return img, (22, 43)                    # pivot: the shoulder


def _mouth(openness, tag):
    """openness 0..1 -- 0 is closed, 1 is wide. Drives lip-sync."""
    img = _new(84, 56)
    d = ImageDraw.Draw(img)
    if openness <= 0.01:
        d.rounded_rectangle([14, 24, 70, 32], 4, fill=C["mouth"])
    else:
        h = 8 + openness * 34
        d.ellipse([14, 28 - h / 2, 70, 28 + h / 2], fill=C["mouth"])
    return img, (42, 28)


# -------------------------------------------------------------------- props
def strip():
    img = _new(190, 76)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 190, 76], 10, fill=C["strip"])
    for i in range(5):                      # blister domes
        cx = 24 + i * 36
        d.ellipse([cx - 13, 22, cx + 13, 54], fill=(246, 214, 140, 255))
    _tag(img, "strip")
    return img, (95, 38)


# ------------------------------------------------------------- more rooms
def _room(wall, floor, horizon, tag, fixtures=None):
    img = Image.new("RGBA", (W, H), wall)
    d = ImageDraw.Draw(img)
    d.rectangle([0, horizon, W, H], fill=floor)
    for box in (fixtures or []):
        d.rectangle(box[:4], fill=box[4])
    _tag(img, tag + "  [PLACEHOLDER]")
    return img, (W // 2, H // 2)


def bg_office():
    return _room((222, 218, 206, 255), (168, 160, 146, 255), 740, "bg_office",
                 [(1340, 180, 1800, 700, (196, 190, 176, 255))])


def bg_factory():
    return _room((200, 206, 212, 255), (140, 146, 154, 255), 720, "bg_factory",
                 [(100, 120, 1820, 150, (120, 126, 134, 255))])


def bg_lab():
    return _room((228, 234, 236, 255), (172, 180, 184, 255), 750, "bg_lab",
                 [(120, 200, 700, 230, (188, 196, 200, 255))])


def bg_plain():
    img = Image.new("RGBA", (W, H), (242, 244, 247, 255))
    _tag(img, "bg_plain  [PLACEHOLDER]")
    return img, (W // 2, H // 2)


# -------------------------------------------------------------- more props
def _slab(w, h, colour, tag, radius=8, pivot=None):
    img = _new(w, h)
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w, h], radius, fill=colour)
    _tag(img, tag)
    return img, (pivot or (w // 2, h // 2))


def desk():
    return _slab(1300, 280, C["counter"], "desk", 6, (650, 20))


def file_stack():
    img = _new(230, 130)
    d = ImageDraw.Draw(img)
    for i in range(4):
        y = 110 - i * 26
        d.rounded_rectangle([i * 4, y, 220 - i * 4, y + 26], 4,
                            fill=(246, 244, 238, 255),
                            outline=(170, 168, 160, 255), width=2)
    _tag(img, "file_stack")
    return img, (115, 128)


def stamp():
    img = _new(130, 180)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([34, 0, 96, 96], 12, fill=(70, 76, 88, 255))
    d.rounded_rectangle([0, 96, 130, 150], 8, fill=(44, 50, 60, 255))
    d.rectangle([6, 150, 124, 170], fill=(186, 52, 44, 255))
    _tag(img, "stamp")
    return img, (65, 170)


def machine():
    img = _new(520, 420)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 60, 520, 420], 16, fill=(120, 128, 140, 255))
    d.rectangle([60, 120, 460, 300], fill=(92, 100, 112, 255))
    d.rectangle([200, 0, 320, 60], fill=(150, 158, 170, 255))
    _tag(img, "machine")
    return img, (260, 420)


def belt():
    return _slab(1800, 46, (84, 90, 100, 255), "belt", 10, (900, 23))


def carton():
    return _slab(118, 104, (206, 170, 120, 255), "carton", 6, (59, 104))


def flask():
    img = _new(150, 200)
    d = ImageDraw.Draw(img)
    d.polygon([(62, 10), (88, 10), (140, 190), (10, 190)],
              fill=(214, 232, 238, 255), outline=(150, 166, 172, 255))
    d.polygon([(40, 130), (110, 130), (134, 190), (16, 190)],
              fill=(96, 176, 196, 255))
    _tag(img, "flask")
    return img, (75, 190)


def instrument():
    img = _new(430, 300)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 430, 300], 12, fill=(232, 236, 240, 255),
                        outline=(160, 168, 176, 255), width=3)
    d.rectangle([30, 36, 290, 150], fill=(44, 52, 64, 255))
    d.ellipse([330, 60, 396, 126], fill=(120, 128, 140, 255))
    _tag(img, "instrument")
    return img, (215, 300)


def board():
    return _slab(980, 600, (250, 250, 252, 255), "board", 10, (0, 0))


# ------------------------------------------------------------------ manifest
CHARACTERS = {
    "chemist":   C["coat"],
    "customer":  C["shirt"],
    "inspector": (104, 112, 128, 255),
    "worker":    (222, 142,  58, 255),
    "scientist": (244, 246, 250, 255),
}

ASSETS = {
    "bg_pharmacy": bg_pharmacy,
    "bg_office":   bg_office,
    "bg_factory":  bg_factory,
    "bg_lab":      bg_lab,
    "bg_plain":    bg_plain,
    "counter":     counter,
    "desk":        desk,
    "file_stack":  file_stack,
    "stamp":       stamp,
    "machine":     machine,
    "belt":        belt,
    "carton":      carton,
    "flask":       flask,
    "instrument":  instrument,
    "board":       board,
    "strip":       strip,
}
for _who, _col in CHARACTERS.items():
    ASSETS[f"{_who}_body"] = (lambda c=_col, w=_who: _body(c, tag=f"{w}_body"))
    ASSETS[f"{_who}_head"] = (lambda w=_who: _head(tag=f"{w}_head"))
    ASSETS[f"{_who}_arm"] = (lambda c=_col, w=_who: _arm(c, tag=f"{w}_arm"))
    for _n, _o in (("x", 0.0), ("a", 0.35), ("b", 0.7), ("c", 1.0)):
        ASSETS[f"{_who}_mouth_{_n}"] = (lambda o=_o: _mouth(o, ""))


def build(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    manifest = {}
    for name, fn in ASSETS.items():
        img, pivot = fn()
        img.save(os.path.join(out_dir, name + ".png"))
        manifest[name] = {"file": name + ".png", "pivot": list(pivot),
                          "size": list(img.size)}
    with open(os.path.join(out_dir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    return manifest


if __name__ == "__main__":
    import sys
    m = build(sys.argv[1] if len(sys.argv) > 1 else "assets_placeholder")
    print(f"{len(m)} placeholder assets written")
