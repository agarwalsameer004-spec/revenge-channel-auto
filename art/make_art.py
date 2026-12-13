"""Channel art: every scene-engine asset as an SVG, drawn in one style.

Sizes and pivots match placeholders.py exactly, so the files drop into the
engine's asset library under the same names. Run: python3 make_art.py OUTDIR
"""
import os
import random
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "svg"
os.makedirs(OUT, exist_ok=True)


def save(name, w, h, body):
    with open(os.path.join(OUT, name + ".svg"), "w") as fh:
        fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" '
                 f'height="{h}" viewBox="0 0 {w} {h}">\n{body}\n</svg>\n')


# ------------------------------------------------------------------ palette
WALL, WALL2, SHELF, EDGE = "#1B2731", "#16212A", "#2A3B48", "#34495A"
INK = "#1A1412"
LINE = "#2A2A2E"
VIGNETTE = ('<defs><radialGradient id="v" cx="50%" cy="45%" r="70%">'
            '<stop offset="55%" stop-color="#000" stop-opacity="0"/>'
            '<stop offset="100%" stop-color="#000" stop-opacity="0.45"/>'
            '</radialGradient></defs>'
            '<rect width="1920" height="1080" fill="url(#v)"/>')

CHARS = {
    # skin, skin shade, hair, outfit, outfit shade, inner/collar, lip
    "chemist":   dict(skin="#B5735A", shade="#9C5F49", hair="#1D1917",
                      top="#EEF1F3", top_d="#C8D0D7", inner="#2F6F73",
                      lip="#5B2A22", facing=1),
    "customer":  dict(skin="#C98B6B", shade="#AE7356", hair="#211A17",
                      top="#8E3A4B", top_d="#74303E", inner="#E9C46A",
                      lip="#6E2C2A", facing=-1),
    "inspector": dict(skin="#A8694F", shade="#8E5640", hair="#9AA1A8",
                      top="#2C3A55", top_d="#222E44", inner="#EEF1F3",
                      lip="#4E241D", facing=1),
    "worker":    dict(skin="#8E5A42", shade="#774934", hair="#1A1614",
                      top="#3D6EA8", top_d="#305A8C", inner="#2A3440",
                      lip="#45201A", facing=1),
    "scientist": dict(skin="#C4876A", shade="#A97157", hair="#2A1D18",
                      top="#F2F4F6", top_d="#CDD4DA", inner="#6A4C93",
                      lip="#6A2C28", facing=1),
}


# --------------------------------------------------------------------- head
def head(who, c):
    """170x185, pivot (85,171) = base of neck. Mouth centre at (85,136)."""
    s, sd, hr = c["skin"], c["shade"], c["hair"]
    parts = [f'<rect x="66" y="140" width="38" height="45" rx="10" fill="{sd}"/>']
    # hair behind the face (bun / ponytail) goes first
    if who == "customer":
        parts.append(f'<path d="M22 96 Q14 150 40 168 L130 168 Q156 150 148 96Z" fill="{hr}"/>')
    if who == "scientist":
        parts.append(f'<circle cx="85" cy="18" r="22" fill="{hr}"/>')
    parts += [f'<ellipse cx="24" cy="100" rx="11" ry="16" fill="{sd}"/>',
              f'<ellipse cx="146" cy="100" rx="11" ry="16" fill="{sd}"/>',
              f'<ellipse cx="85" cy="96" rx="62" ry="72" fill="{s}"/>']
    if who in ("chemist", "worker"):
        parts.append(f'<path d="M22 86 Q20 24 85 18 Q150 24 148 86 Q140 56 122 48 '
                     f'Q100 62 60 52 Q34 58 22 86Z" fill="{hr}"/>')
    elif who == "inspector":          # side parting, grey, receding
        parts.append(f'<path d="M24 84 Q24 30 85 24 Q146 30 146 84 Q140 52 116 44 '
                     f'Q96 40 70 46 Q40 52 24 84Z" fill="{hr}"/>'
                     f'<path d="M70 46 Q80 34 104 36" stroke="#7E868E" stroke-width="4" fill="none"/>')
    else:                             # customer, scientist: centre parting, pulled back
        parts.append(f'<path d="M22 92 Q18 22 85 20 Q152 22 148 92 Q142 50 92 40 '
                     f'L85 34 L78 40 Q28 50 22 92Z" fill="{hr}"/>')
    if who == "worker":               # cap
        parts.append('<path d="M20 70 Q22 14 85 12 Q148 14 150 70Z" fill="#E0A13C"/>'
                     '<rect x="16" y="62" width="138" height="14" rx="7" fill="#C98A2A"/>')
    if who == "customer":             # bindi
        parts.append('<circle cx="85" cy="74" r="4" fill="#B0473F"/>')
    brow = "#7E868E" if who == "inspector" else hr
    parts += [f'<rect x="52" y="78" width="26" height="6" rx="3" fill="{brow}"/>',
              f'<rect x="92" y="78" width="26" height="6" rx="3" fill="{brow}"/>',
              f'<ellipse cx="65" cy="100" rx="7" ry="8" fill="{INK}"/>',
              f'<ellipse cx="105" cy="100" rx="7" ry="8" fill="{INK}"/>']
    if who == "chemist":
        parts.append(f'<g fill="none" stroke="{LINE}" stroke-width="4">'
                     '<rect x="46" y="86" width="38" height="28" rx="9"/>'
                     '<rect x="88" y="86" width="38" height="28" rx="9"/>'
                     '<path d="M84 98h4M46 96 L28 92M126 96 L142 92"/></g>')
    if who == "scientist":            # safety goggles pushed up on the forehead
        parts.append('<rect x="40" y="42" width="90" height="24" rx="12" fill="#9FD3DE" '
                     'stroke="#3E5866" stroke-width="4"/>'
                     '<path d="M24 56 L40 54M130 54 L146 56" stroke="#3E5866" stroke-width="5"/>')
    parts.append(f'<path d="M85 104 Q80 118 88 120" stroke="{sd}" stroke-width="4" '
                 'fill="none" stroke-linecap="round"/>')
    if who == "inspector":            # moustache sits above the mouth patch
        parts.append(f'<path d="M64 124 Q85 112 106 124 Q96 128 85 124 Q74 128 64 124Z" fill="{hr}"/>')
    parts.append(f'<rect x="70" y="133" width="30" height="6" rx="3" fill="{c["lip"]}"/>')
    save(f"{who}_head", 170, 185, "\n".join(parts))


# -------------------------------------------------------------------- mouths
def mouths(who, c):
    """84x56, pivot (42,28). A skin patch hides the head's own closed mouth."""
    s, lip = c["skin"], c["lip"]
    ry = 13 if who == "inspector" else 20       # don't erase the moustache
    dark = "#4A1F19"
    shapes = {
        "x": f'<rect x="27" y="25" width="30" height="6" rx="3" fill="{lip}"/>',
        "a": f'<path d="M26 24 Q42 22 58 24 Q54 35 42 36 Q30 35 26 24Z" fill="{dark}"/>'
             '<rect x="31" y="24" width="22" height="4" rx="2" fill="#F4EFE6"/>',
        "b": f'<path d="M24 22 Q42 19 60 22 Q56 {39 if ry < 20 else 42} 42 {40 if ry < 20 else 43} '
             f'Q28 {39 if ry < 20 else 42} 24 22Z" fill="{dark}"/>'
             '<rect x="30" y="22" width="24" height="5" rx="2" fill="#F4EFE6"/>',
        "c": f'<ellipse cx="42" cy="29" rx="11" ry="{11 if ry < 20 else 15}" fill="{dark}"/>'
             '<ellipse cx="42" cy="35" rx="6" ry="3" fill="#C4574C"/>',
    }
    for k, inner in shapes.items():
        save(f"{who}_mouth_{k}", 84, 56,
             f'<ellipse cx="42" cy="28" rx="30" ry="{ry}" fill="{s}"/>\n{inner}')


# ---------------------------------------------------------------------- arm
def arm(who, c):
    """250x86, pivot (22,43) = shoulder. Points right at rot 0."""
    s, sd, top, top_d = c["skin"], c["shade"], c["top"], c["top_d"]
    sleeve_end = 140 if who == "customer" else 184   # kurta: 3/4 sleeve
    parts = [f'<path d="M22 24 Q10 26 8 43 Q10 60 22 62 L{sleeve_end} 60 '
             f'L{sleeve_end} 26Z" fill="{top}"/>',
             f'<path d="M30 60 L{sleeve_end} 56" stroke="{top_d}" stroke-width="5"/>']
    if who == "customer":
        parts.append(f'<rect x="136" y="30" width="62" height="28" rx="12" fill="{s}"/>'
                     '<rect x="176" y="28" width="12" height="32" rx="5" fill="#E9C46A"/>')
    else:
        parts.append(f'<rect x="176" y="24" width="20" height="38" rx="6" fill="{top_d}"/>')
    if who == "worker":
        parts.append('<ellipse cx="216" cy="43" rx="25" ry="20" fill="#E0A13C"/>'
                     '<ellipse cx="228" cy="34" rx="9" ry="6" fill="#C98A2A"/>')
    else:
        parts.append(f'<ellipse cx="216" cy="43" rx="24" ry="19" fill="{s}"/>'
                     f'<ellipse cx="228" cy="34" rx="9" ry="6" fill="{sd}"/>')
    save(f"{who}_arm", 250, 86, "\n".join(parts))


# --------------------------------------------------------------------- body
def body(who, c):
    """240x430, pivot (120,0) = base of neck. The moving arm joins at
    (182,42) when facing right, (58,42) when facing left; the other arm is
    drawn in, hanging on the opposite side."""
    s, top, top_d, inner = c["skin"], c["top"], c["top_d"], c["inner"]
    right = c["facing"] > 0
    legs = who == "worker"
    torso_bottom = 300 if legs else 430
    p = []
    if legs:   # trousers and shoes, under the torso
        p += ['<rect x="60" y="280" width="54" height="138" rx="10" fill="#2A3440"/>',
              '<rect x="126" y="280" width="54" height="138" rx="10" fill="#2A3440"/>',
              '<rect x="50" y="404" width="70" height="24" rx="10" fill="#141A20"/>',
              '<rect x="120" y="404" width="70" height="24" rx="10" fill="#141A20"/>']
    p.append(f'<path d="M48 40 Q120 16 192 40 Q214 52 214 96 L212 {torso_bottom} '
             f'H28 L26 96 Q26 52 48 40Z" fill="{top}"/>')
    # neckline
    if who in ("chemist", "scientist"):            # lab coat over a shirt
        p += [f'<path d="M98 26 L120 112 L142 26 Q131 20 120 20 Q109 20 98 26Z" fill="{inner}"/>',
              f'<path d="M86 30 L120 120 L100 150 L72 46Z" fill="{top_d}"/>',
              f'<path d="M154 30 L120 120 L140 150 L168 46Z" fill="{top_d}"/>',
              f'<rect x="117" y="120" width="6" height="{torso_bottom-120}" fill="{top_d}"/>',
              f'<circle cx="132" cy="180" r="5" fill="{top_d}"/>',
              f'<circle cx="132" cy="250" r="5" fill="{top_d}"/>',
              f'<rect x="{150 if not right else 56}" y="240" width="40" height="46" rx="4" fill="{top_d}"/>',
              f'<rect x="{160 if not right else 66}" y="232" width="6" height="20" rx="2" fill="{inner}"/>']
    elif who == "inspector":                       # blazer, shirt, tie, lanyard
        p += [f'<path d="M96 24 L120 130 L144 24 Q120 16 96 24Z" fill="{inner}"/>',
              '<path d="M114 34 L126 34 L130 46 L124 120 L120 128 L116 120 L110 46Z" fill="#8E3A3A"/>',
              f'<path d="M88 28 L120 134 L108 170 L70 48Z" fill="{top_d}"/>',
              f'<path d="M152 28 L120 134 L132 170 L170 48Z" fill="{top_d}"/>',
              '<path d="M100 30 L112 196 M140 30 L128 196" stroke="#C9A245" stroke-width="4" fill="none"/>',
              '<rect x="102" y="194" width="36" height="46" rx="4" fill="#EEF1F3"/>',
              '<rect x="108" y="202" width="24" height="16" rx="2" fill="#5A86B0"/>',
              f'<circle cx="120" cy="290" r="5" fill="{top_d}"/>']
    elif who == "customer":                        # kurta with yoke and dupatta
        p += [f'<path d="M100 24 Q120 70 140 24 Q120 18 100 24Z" fill="{s}"/>',
              f'<path d="M84 30 Q120 96 156 30" stroke="{inner}" stroke-width="7" fill="none"/>',
              f'<path d="M118 70 L118 190" stroke="{inner}" stroke-width="5"/>',
              '<path d="M150 30 Q200 120 176 430 L210 430 Q230 140 168 34Z" fill="#E9C46A" opacity="0.92"/>',
              '<path d="M150 30 Q88 96 40 120 L36 148 Q100 128 162 40Z" fill="#E9C46A" opacity="0.92"/>']
    elif who == "worker":                          # coverall with bib and hi-vis
        p += [f'<path d="M100 24 Q120 44 140 24 Q120 18 100 24Z" fill="{inner}"/>',
              f'<rect x="84" y="120" width="72" height="80" rx="8" fill="{top_d}"/>',
              '<rect x="26" y="210" width="188" height="16" fill="#E6D44A"/>',
              '<rect x="26" y="236" width="188" height="10" fill="#C9C9C9"/>',
              f'<rect x="28" y="280" width="184" height="22" rx="6" fill="{top_d}"/>']
    # badge / pocket details
    if who == "chemist":
        p.append('<rect x="150" y="160" width="40" height="22" rx="4" fill="#F2C94A"/>')
    if who == "scientist":
        p += ['<rect x="150" y="160" width="40" height="22" rx="4" fill="#9FD3DE"/>',
              '<rect x="158" y="150" width="5" height="24" rx="2" fill="#3E5866"/>']
    # rounded shoulder where the moving arm joins
    sx = 180 if right else 60
    p.append(f'<circle cx="{sx}" cy="48" r="30" fill="{top}"/>')
    # the hanging arm on the other side
    if right:
        p += [f'<path d="M58 44 Q30 50 24 86 L14 240 Q14 262 38 262 Q52 262 54 240 L64 96Z" fill="{top}"/>',
              f'<path d="M58 44 Q44 48 36 70 L34 240" stroke="{top_d}" stroke-width="5" fill="none"/>']
        cuff_x, hand_x = 12, 34
    else:
        p += [f'<path d="M182 44 Q210 50 216 86 L226 240 Q226 262 202 262 Q188 262 186 240 L176 96Z" fill="{top}"/>',
              f'<path d="M182 44 Q196 48 204 70 L206 240" stroke="{top_d}" stroke-width="5" fill="none"/>']
        cuff_x, hand_x = 184, 206
    if who == "customer":
        p += [f'<rect x="{cuff_x+2}" y="196" width="40" height="64" rx="12" fill="{s}"/>',
              f'<rect x="{cuff_x}" y="190" width="44" height="12" rx="5" fill="#E9C46A"/>']
    elif who == "worker":
        p.append(f'<rect x="{cuff_x}" y="236" width="44" height="18" rx="6" fill="{top_d}"/>')
    else:
        p.append(f'<rect x="{cuff_x}" y="236" width="44" height="18" rx="6" fill="{top_d}"/>')
    glove = who == "worker"
    p.append(f'<circle cx="{hand_x}" cy="268" r="19" fill="{"#E0A13C" if glove else s}"/>')
    save(f"{who}_body", 240, 430, "\n".join(p))


# -------------------------------------------------------------------- rooms
def shelving(rng, bx, by, bw, bh, rows, kinds):
    """Generic stock on shelves. kinds: 'pharmacy' | 'lab' | 'files'."""
    out = [f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="#141E26"/>']
    step = bh / rows
    BAND = ["#3E8A8F", "#C9A245", "#B0473F", "#5A86B0", "#6E9A62", "#9A5A3C"]
    for r in range(rows):
        sy = int(by + (r + 1) * step - 12)
        x = bx + 22
        while True:
            if kinds == "files":
                w = rng.choice((22, 26, 30)); h = rng.choice((96, 104, 112))
                if x + w > bx + bw - 22: break
                col = rng.choice(("#5A86B0", "#8C7440", "#7A3A35", "#4E6172", "#C9C3B2"))
                out.append(f'<rect x="{x}" y="{sy-h}" width="{w}" height="{h}" rx="3" fill="{col}" opacity="0.75"/>')
                out.append(f'<rect x="{x+5}" y="{sy-h+16}" width="{w-10}" height="20" rx="2" fill="#E9E6DE" opacity="0.6"/>')
                x += w + rng.choice((2, 3, 4, 18))
            elif kinds == "lab":
                kind = rng.random()
                w = rng.choice((34, 40, 52)); h = rng.choice((56, 70, 84))
                if x + w > bx + bw - 22: break
                liq = rng.choice(("#3E8A8F", "#C9A245", "#6E9A62", "#5A86B0", "#B0473F"))
                if kind < 0.5:   # bottle
                    out.append(f'<rect x="{x}" y="{sy-h+12}" width="{w}" height="{h-12}" rx="6" fill="#C9D6DC" opacity="0.55"/>')
                    out.append(f'<rect x="{x}" y="{sy-(h-12)*0.55:.0f}" width="{w}" height="{(h-12)*0.55:.0f}" rx="5" fill="{liq}" opacity="0.7"/>')
                    out.append(f'<rect x="{x+w*0.25:.0f}" y="{sy-h}" width="{w*0.5:.0f}" height="14" rx="3" fill="#4E6172"/>')
                else:            # beaker
                    out.append(f'<path d="M{x} {sy-h} H{x+w} L{x+w-4} {sy} H{x+4}Z" fill="#C9D6DC" opacity="0.5"/>')
                    out.append(f'<path d="M{x+2} {sy-h*0.5:.0f} H{x+w-2} L{x+w-4} {sy} H{x+4}Z" fill="{liq}" opacity="0.7"/>')
                x += w + rng.choice((8, 12, 18))
            else:                # pharmacy
                if rng.random() < 0.22:
                    w = rng.choice((30, 36, 42)); h = rng.choice((70, 84, 96))
                    if x + w > bx + bw - 22: break
                    col = rng.choice(("#6B4A2E", "#3D5A6B", "#E3E1DA", "#7A3A35"))
                    out.append(f'<rect x="{x}" y="{sy-h+14}" width="{w}" height="{h-14}" rx="7" fill="{col}" opacity="0.8"/>')
                    out.append(f'<rect x="{x+w*0.2:.0f}" y="{sy-h}" width="{w*0.6:.0f}" height="16" rx="3" fill="#E9E6DE" opacity="0.8"/>')
                    out.append(f'<rect x="{x}" y="{sy-h*0.55:.0f}" width="{w}" height="{h*0.22:.0f}" fill="#F1EFE8" opacity="0.65"/>')
                    x += w + rng.choice((6, 8, 10))
                else:
                    w = rng.choice((64, 78, 92, 108)); n = rng.choice((1, 2, 2, 3)); h = rng.choice((34, 40, 46))
                    if x + w > bx + bw - 22: break
                    for k in range(n):
                        y = sy - (k + 1) * h - k * 2
                        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{rng.choice(("#C9CDD1","#B7BDC3","#D5D1C6","#A9B2BA"))}" opacity="0.72"/>')
                        out.append(f'<rect x="{x}" y="{y+h*0.18:.0f}" width="{w*0.38:.0f}" height="{h*0.64:.0f}" rx="2" fill="{rng.choice(BAND)}" opacity="0.72"/>')
                    x += w + rng.choice((4, 6, 10))
        out.append(f'<rect x="{bx}" y="{sy}" width="{bw}" height="16" fill="{SHELF}"/>')
        out.append(f'<rect x="{bx}" y="{sy}" width="{bw}" height="3" fill="{EDGE}"/>')
    out.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="#16212A" opacity="0.30"/>')
    return out


def bg_pharmacy():
    rng = random.Random(11)
    p = [f'<rect width="1920" height="1080" fill="{WALL}"/>',
         f'<rect y="820" width="1920" height="260" fill="{WALL2}"/>']
    p += shelving(rng, 120, 90, 780, 700, 4, "pharmacy")
    p += shelving(rng, 1020, 90, 780, 700, 4, "pharmacy")
    p.append('<g transform="translate(960,150)"><rect x="-58" y="-58" width="116" height="116" rx="14" fill="#13221C"/>'
             '<path d="M-14 -40h28v26h26v28h-26v26h-28v-26h-26v-28h26z" fill="#2FA36B"/></g>')
    p.append(VIGNETTE)
    save("bg_pharmacy", 1920, 1080, "\n".join(p))


def bg_office():
    rng = random.Random(5)
    p = [f'<rect width="1920" height="1080" fill="{WALL}"/>',
         f'<rect y="800" width="1920" height="280" fill="{WALL2}"/>',
         # window with blinds, left
         '<rect x="140" y="120" width="520" height="560" rx="8" fill="#22384A"/>',
         '<rect x="160" y="140" width="480" height="520" fill="#2C4A60"/>']
    for i in range(14):
        p.append(f'<rect x="160" y="{146+i*37}" width="480" height="20" fill="#3C5A70" opacity="0.8"/>')
    p.append('<rect x="396" y="140" width="8" height="520" fill="#22384A"/>')
    # wall clock
    p.append('<g transform="translate(960,190)"><circle r="62" fill="#E9E6DE"/><circle r="62" fill="none" stroke="#34495A" stroke-width="8"/>'
             '<path d="M0 0 V-38 M0 0 L26 14" stroke="#1D1917" stroke-width="6" stroke-linecap="round"/><circle r="6" fill="#B0473F"/></g>')
    # file shelving, right
    p += shelving(rng, 1240, 110, 560, 620, 4, "files")
    # filing cabinet, left of the desk line
    p.append('<rect x="700" y="470" width="190" height="330" rx="6" fill="#2E4250"/>')
    for i in range(3):
        p.append(f'<rect x="716" y="{488+i*104}" width="158" height="88" rx="4" fill="#355063"/>'
                 f'<rect x="770" y="{526+i*104}" width="50" height="10" rx="4" fill="#8FA3B2"/>')
    # plant
    p.append('<rect x="1820" y="700" width="70" height="100" rx="8" fill="#5A3D2E"/>'
             '<path d="M1855 700 Q1810 620 1830 560 Q1850 640 1855 700 Q1870 600 1900 580 Q1890 660 1855 700Z" fill="#3F6B4A"/>')
    p.append(VIGNETTE)
    save("bg_office", 1920, 1080, "\n".join(p))


def bg_factory():
    p = [f'<rect width="1920" height="1080" fill="#1C2630"/>',
         '<rect y="760" width="1920" height="320" fill="#151D25"/>',
         '<rect y="756" width="1920" height="10" fill="#2E3D49"/>']
    # high windows
    for i in range(6):
        x = 110 + i * 300
        p.append(f'<rect x="{x}" y="90" width="240" height="200" rx="4" fill="#2A4256"/>')
        p.append(f'<path d="M{x+80} 90 V290 M{x+160} 90 V290 M{x} 190 H{x+240}" stroke="#1C2630" stroke-width="8"/>')
    # wall panels
    for i in range(13):
        p.append(f'<rect x="{i*150}" y="330" width="146" height="420" fill="#202C37"/>')
    # pipes
    p.append('<rect x="0" y="312" width="1920" height="16" fill="#3A4C5A"/>'
             '<rect x="0" y="340" width="1920" height="10" fill="#7A3A35" opacity="0.8"/>')
    # hanging lamps
    for x in (360, 960, 1560):
        p.append(f'<path d="M{x} 0 V380" stroke="#3A4C5A" stroke-width="4"/>'
                 f'<path d="M{x-46} 420 L{x-20} 380 H{x+20} L{x+46} 420Z" fill="#3A4C5A"/>'
                 f'<ellipse cx="{x}" cy="424" rx="34" ry="8" fill="#F2C94A" opacity="0.9"/>')
    # hazard stripe on the floor
    for i in range(48):
        p.append(f'<path d="M{i*40} 1000 l20 0 l-20 30 l-20 0Z" fill="#C9A245" opacity="0.55"/>')
    p.append(VIGNETTE)
    save("bg_factory", 1920, 1080, "\n".join(p))


def bg_lab():
    rng = random.Random(3)
    p = [f'<rect width="1920" height="1080" fill="{WALL}"/>',
         f'<rect y="800" width="1920" height="280" fill="{WALL2}"/>']
    # tiled splashback
    for i in range(24):
        for j in range(4):
            p.append(f'<rect x="{i*80+2}" y="{620+j*44}" width="76" height="40" fill="#203039"/>')
    # wall cabinets with glassware
    p += shelving(rng, 100, 90, 760, 420, 3, "lab")
    # fume hood, right
    p.append('<rect x="1300" y="110" width="500" height="520" rx="10" fill="#2E4250"/>'
             '<rect x="1330" y="170" width="440" height="330" rx="6" fill="#26394A"/>'
             '<rect x="1330" y="170" width="440" height="330" rx="6" fill="#9FD3DE" opacity="0.08"/>'
             '<rect x="1300" y="110" width="500" height="44" rx="10" fill="#355063"/>'
             '<rect x="1520" y="122" width="60" height="18" rx="4" fill="#6E9A62"/>')
    p.append(VIGNETTE)
    save("bg_lab", 1920, 1080, "\n".join(p))


def bg_plain():
    """Light paper with a faint grid. Used under charts that draw dark lines."""
    p = ['<rect width="1920" height="1080" fill="#EEF1F4"/>']
    for x in range(0, 1920, 60):
        p.append(f'<rect x="{x}" y="0" width="1" height="1080" fill="#DDE3E9"/>')
    for y in range(0, 1080, 60):
        p.append(f'<rect x="0" y="{y}" width="1920" height="1" fill="#DDE3E9"/>')
    save("bg_plain", 1920, 1080, "\n".join(p))


# -------------------------------------------------------------------- props
def counter():
    save("counter", 1500, 300, '''<rect x="0" y="40" width="1500" height="260" fill="#263845"/>
<rect x="0" y="40" width="1500" height="18" fill="#000" opacity="0.25"/>
<g fill="#2D4252"><rect x="40" y="80" width="440" height="190" rx="6"/><rect x="530" y="80" width="440" height="190" rx="6"/><rect x="1020" y="80" width="440" height="190" rx="6"/></g>
<rect x="0" y="118" width="1500" height="6" fill="#D6463B" opacity="0.85"/>
<rect x="0" y="6" width="1500" height="40" rx="6" fill="#D9D3C4"/>
<rect x="0" y="6" width="1500" height="8" rx="4" fill="#F0EBDF"/>
<rect x="0" y="38" width="1500" height="8" fill="#B3AC9C"/>''')


def desk():
    save("desk", 1300, 280, '''<rect x="0" y="40" width="1300" height="240" fill="#4A3426"/>
<rect x="0" y="40" width="1300" height="18" fill="#000" opacity="0.25"/>
<rect x="40" y="80" width="360" height="180" rx="6" fill="#553C2C"/>
<rect x="900" y="80" width="360" height="180" rx="6" fill="#553C2C"/>
<rect x="190" y="100" width="60" height="10" rx="4" fill="#C9A245"/>
<rect x="1050" y="100" width="60" height="10" rx="4" fill="#C9A245"/>
<rect x="0" y="6" width="1300" height="40" rx="6" fill="#7A5638"/>
<rect x="0" y="6" width="1300" height="8" rx="4" fill="#94704F"/>
<rect x="0" y="38" width="1300" height="8" fill="#5E422E"/>''')


def file_stack():
    p = []
    for i in range(4):
        y = 102 - i * 26
        col = ("#D9C9A0", "#E6D9B5", "#CDB98C", "#E2D3AA")[i]
        p.append(f'<rect x="{6+i*5}" y="{y}" width="{214-i*10}" height="24" rx="4" fill="{col}"/>')
        p.append(f'<rect x="{6+i*5}" y="{y}" width="{214-i*10}" height="5" rx="2" fill="#F1E8D2"/>')
        p.append(f'<rect x="{150-i*12}" y="{y-6}" width="34" height="10" rx="3" fill="{("#B0473F","#5A86B0","#6E9A62","#C9A245")[i]}"/>')
    save("file_stack", 230, 130, "\n".join(p))


def stamp():
    save("stamp", 130, 180, '''<ellipse cx="65" cy="34" rx="30" ry="30" fill="#7A3A35"/>
<rect x="52" y="44" width="26" height="62" rx="8" fill="#5E2B27"/>
<rect x="10" y="100" width="110" height="46" rx="10" fill="#3A4C5A"/>
<rect x="10" y="100" width="110" height="10" rx="5" fill="#4E6172"/>
<rect x="16" y="146" width="98" height="22" rx="3" fill="#B0473F"/>''')


def strip():
    domes = "".join(f'<ellipse cx="{24+i*36}" cy="38" rx="13" ry="15" fill="#F2F4F6"/>'
                    f'<ellipse cx="{20+i*36}" cy="32" rx="4" ry="5" fill="#FFFFFF"/>' for i in range(5))
    save("strip", 190, 76, f'''<rect x="0" y="0" width="190" height="76" rx="10" fill="#B9C2CA"/>
<rect x="0" y="0" width="190" height="14" rx="7" fill="#D3DAE0"/>
{domes}
<path d="M18 66 H172" stroke="#98A3AD" stroke-width="3" stroke-dasharray="6 6"/>''')


def carton():
    save("carton", 118, 104, '''<rect x="0" y="6" width="118" height="98" rx="5" fill="#B88B58"/>
<rect x="0" y="6" width="118" height="16" rx="5" fill="#CFA06B"/>
<rect x="50" y="6" width="18" height="98" fill="#D8C29C"/>
<rect x="14" y="56" width="30" height="20" rx="2" fill="#F1EFE8"/>''')


def belt():
    rollers = "".join(f'<circle cx="{30+i*60}" cy="34" r="9" fill="#2A3440"/>' for i in range(30))
    save("belt", 1800, 46, f'''<rect x="0" y="0" width="1800" height="46" rx="12" fill="#3A4C5A"/>
<rect x="0" y="0" width="1800" height="12" rx="6" fill="#5A6E7E"/>
{rollers}''')


def machine():
    save("machine", 520, 420, '''<rect x="200" y="0" width="120" height="70" rx="6" fill="#4E6172"/>
<path d="M170 0 H350 L320 40 H200Z" fill="#5A6E7E"/>
<rect x="0" y="60" width="520" height="360" rx="16" fill="#3A4C5A"/>
<rect x="0" y="60" width="520" height="22" rx="11" fill="#4E6172"/>
<rect x="40" y="110" width="260" height="170" rx="8" fill="#1E2B35"/>
<path d="M60 230 L110 180 L150 210 L200 150 L250 170 L280 140" stroke="#6E9A62" stroke-width="6" fill="none"/>
<circle cx="380" cy="150" r="34" fill="#2A3440"/><circle cx="380" cy="150" r="14" fill="#C9A245"/>
<rect x="350" y="210" width="60" height="22" rx="6" fill="#B0473F"/>
<rect x="430" y="210" width="50" height="22" rx="6" fill="#6E9A62"/>
<rect x="40" y="310" width="440" height="80" rx="8" fill="#2E3D49"/>
<path d="M60 330 H460 M60 350 H460 M60 370 H460" stroke="#3A4C5A" stroke-width="6"/>''')


def flask():
    save("flask", 150, 200, '''<path d="M60 10 H90 V70 L140 182 Q144 192 132 192 H18 Q6 192 10 182 L60 70Z" fill="#C9D6DC" opacity="0.6"/>
<path d="M36 126 H114 L136 180 Q140 190 130 190 H20 Q10 190 14 180Z" fill="#3E8A8F"/>
<ellipse cx="75" cy="126" rx="39" ry="6" fill="#5FB0B4"/>
<rect x="54" y="4" width="42" height="12" rx="4" fill="#4E6172"/>
<path d="M66 20 V66" stroke="#FFFFFF" stroke-width="5" opacity="0.6"/>''')


def instrument():
    save("instrument", 430, 300, '''<rect x="0" y="0" width="430" height="300" rx="14" fill="#D9DEE2"/>
<rect x="0" y="0" width="430" height="24" rx="12" fill="#ECEFF1"/>
<rect x="26" y="40" width="268" height="150" rx="8" fill="#1E2B35"/>
<path d="M40 170 H90 L104 90 L118 170 H170 L180 130 L190 170 H280" stroke="#9FD3DE" stroke-width="5" fill="none"/>
<circle cx="360" cy="90" r="36" fill="#AEB7BE"/><circle cx="360" cy="90" r="16" fill="#4E6172"/>
<rect x="320" y="150" width="80" height="20" rx="6" fill="#6E9A62"/>
<rect x="26" y="214" width="378" height="60" rx="8" fill="#C3CAD0"/>
<rect x="46" y="230" width="120" height="28" rx="6" fill="#AEB7BE"/>''')


def board():
    save("board", 980, 600, '''<rect x="0" y="0" width="980" height="600" rx="12" fill="#AEB7BE"/>
<rect x="18" y="18" width="944" height="540" rx="6" fill="#FAFBFC"/>
<rect x="60" y="566" width="860" height="22" rx="6" fill="#8F99A2"/>
<rect x="120" y="568" width="70" height="14" rx="4" fill="#B0473F"/>
<rect x="210" y="568" width="70" height="14" rx="4" fill="#3E5866"/>''')


if __name__ == "__main__":
    for who, c in CHARS.items():
        head(who, c); body(who, c); arm(who, c); mouths(who, c)
    bg_pharmacy(); bg_office(); bg_factory(); bg_lab(); bg_plain()
    counter(); desk(); file_stack(); stamp(); strip(); carton(); belt()
    machine(); flask(); instrument(); board()
    print(len(os.listdir(OUT)), "svg files in", OUT)
