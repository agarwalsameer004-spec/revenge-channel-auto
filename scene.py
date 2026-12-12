"""Puppet animation engine.

A scene is data: a background, a stack of layers, and property tracks that
move those layers over time. The art is static; this code is the animator.

Layer types
    image   a PNG from the asset library, placed by its pivot
    text    rendered at run time (callout labels)
    curve   a procedural polyline that can draw itself (data graphics stay
            code -- only characters and rooms are artwork)

Animatable properties:  x  y  rot  scale  alpha  reveal
Camera properties:      zoom  cx  cy      (layer id "camera")

Special ops
    lipsync   swaps mouth assets against real word timings from the narration
    wipe      sugar for a reveal track
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

STAGE = (1920, 1080)
FPS = 30


# ------------------------------------------------------------------- easing
def _ease(name, t):
    if name == "linear":
        return t
    if name == "in":
        return t * t * t
    if name == "out":
        return 1 - (1 - t) ** 3
    # default: inout cubic -- nothing in nature starts at full speed
    return 4 * t ** 3 if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


class Track:
    """Keyframes for one (layer, property) pair.

    Keys are (time, value, ease) and several anim entries on the same
    property MERGE into one track. They used to replace each other, which
    failed silently: an arm given a raise and a drop just never raised.
    """

    def __init__(self, keys, ease="inout"):
        self.keys = []
        self.add(keys, ease)

    def add(self, keys, ease="inout"):
        for k in keys:
            self.keys.append((float(k[0]), float(k[1]),
                              k[2] if len(k) > 2 else ease))
        self.keys.sort(key=lambda k: k[0])

    def at(self, t):
        ks = self.keys
        if t <= ks[0][0]:
            return ks[0][1]
        if t >= ks[-1][0]:
            return ks[-1][1]
        for i in range(len(ks) - 1):
            t0, v0, e0 = ks[i]
            t1, v1, _ = ks[i + 1]
            if t0 <= t <= t1:
                span = t1 - t0
                p = 0.0 if span <= 0 else (t - t0) / span
                return v0 + (v1 - v0) * _ease(e0, p)
        return ks[-1][1]


# ------------------------------------------------------------------- assets
class Library:
    """The asset library. Loads PNGs once and pads them so rotation about a
    pivot can never clip the artwork."""

    def __init__(self, directory):
        self.dir = directory
        with open(os.path.join(directory, "manifest.json")) as fh:
            self.manifest = json.load(fh)
        self._cache = {}

    def get(self, name):
        if name in self._cache:
            return self._cache[name]
        if name not in self.manifest:
            raise KeyError(
                f"asset '{name}' is not in the library at {self.dir}")
        entry = self.manifest[name]
        img = Image.open(os.path.join(self.dir, entry["file"])).convert("RGBA")
        px, py = entry["pivot"]
        # Backgrounds are never rotated, so they are never padded.
        pad = 0 if min(img.size) >= 900 else int(max(img.size) * 0.75) + 2
        if pad:
            padded = Image.new("RGBA",
                               (img.width + 2 * pad, img.height + 2 * pad),
                               (0, 0, 0, 0))
            padded.paste(img, (pad, pad))
            img, px, py = padded, px + pad, py + pad
        self._cache[name] = (img, (px, py))
        return self._cache[name]


# ------------------------------------------------------------------- lipsync
MOUTH_CYCLE = ("a", "c", "b", "c")
MOUTH_STEP = 0.075          # seconds per mouth shape while a word is sounding


def mouth_variant(t, words):
    """Which mouth suffix should be showing at time t."""
    for w in words:
        if w["start"] <= t < w["end"]:
            idx = int((t - w["start"]) / MOUTH_STEP)
            return MOUTH_CYCLE[idx % len(MOUTH_CYCLE)]
    return "x"              # closed between words


# -------------------------------------------------------------------- layers
def _font(size, bold=True):
    base = "/usr/share/fonts/truetype/dejavu/"
    for p in (base + ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
              base + "DejaVuSans.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _render_text(spec):
    f = _font(spec.get("size", 54), spec.get("bold", True))
    txt = spec["text"]
    pad = spec.get("pad", 18)
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    box = probe.textbbox((0, 0), txt, font=f)
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if spec.get("plate", True):
        d.rounded_rectangle([0, 0, w - 1, h - 1], spec.get("radius", 10),
                            fill=tuple(spec.get("bg", [214, 58, 48, 235])))
    d.text((pad - box[0], pad - box[1]), txt, font=f,
           fill=tuple(spec.get("fg", [255, 255, 255, 255])))
    return img, (spec.get("pivot_x", w // 2), spec.get("pivot_y", h // 2))


def caption_text(t, words, tail=6):
    """The running phrase at time t -- the visible proof of word-level sync."""
    idx = -1
    for i, w in enumerate(words):
        if w["start"] <= t:
            idx = i
    if idx < 0:
        return ""
    return " ".join(w["word"] for w in words[max(0, idx - tail + 1):idx + 1])


def _render_curve(spec, reveal):
    """A polyline that draws itself. reveal 0..1 is how much is drawn."""
    pts = [tuple(p) for p in spec["points"]]
    w = int(spec.get("w", 1200))
    h = int(spec.get("h", 620))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if spec.get("axes", True):
        ax = tuple(spec.get("axis_color", [60, 66, 76, 255]))
        d.line([(60, h - 60), (w - 20, h - 60)], fill=ax, width=4)
        d.line([(60, 20), (60, h - 60)], fill=ax, width=4)
    n = max(2, int(len(pts) * max(0.0, min(1.0, reveal))))
    if n >= 2:
        d.line(pts[:n], fill=tuple(spec.get("color", [214, 58, 48, 255])),
               width=spec.get("width", 7), joint="curve")
    return img, (spec.get("pivot_x", 0), spec.get("pivot_y", 0))


# -------------------------------------------------------------------- engine
class Scene:
    def __init__(self, spec, library):
        self.spec = spec
        self.lib = library
        self.size = tuple(spec.get("size", STAGE))
        self.fps = spec.get("fps", FPS)
        self.duration = float(spec["duration"])
        self.words = spec.get("words", [])
        self.layers = list(spec["layers"])
        self.tracks = {}
        for raw in spec.get("anim", []):
            self._add_track(raw)
        self._xform_cache = {}

    # ---- animation spec -> tracks
    def _add_track(self, raw):
        op = raw.get("op")
        if op == "lipsync":
            return                                  # handled during render
        if op == "wipe":
            raw = dict(raw, prop="reveal", **{"from": 0.0, "to": 1.0})
        layer = raw.get("layer", "camera")
        prop = raw["prop"]
        if "keys" in raw:
            keys = raw["keys"]
        else:
            t0, t1 = raw["t"]
            keys = [[t0, raw["from"]], [t1, raw["to"]]]
        ease = raw.get("ease", "inout")
        key = (layer, prop)
        if key in self.tracks:
            self.tracks[key].add(keys, ease)
        else:
            self.tracks[key] = Track(keys, ease)

    def value(self, layer_id, prop, t, default):
        tr = self.tracks.get((layer_id, prop))
        return tr.at(t) if tr else default

    # ---- one layer at one instant
    def _layer_image(self, lay, t):
        lid = lay["id"]
        kind = lay.get("kind", "image")
        scale = self.value(lid, "scale", t, lay.get("scale", 1.0))
        rot = self.value(lid, "rot", t, lay.get("rot", 0.0))
        reveal = self.value(lid, "reveal", t, lay.get("reveal", 1.0))

        asset = lay.get("asset")
        if kind == "image" and lay.get("lipsync"):
            asset = f"{lay['lipsync']}_mouth_{mouth_variant(t, self.words)}"

        text = None
        if kind == "caption":
            text = caption_text(t, self.words, lay.get("tail", 6))

        key = (lid, asset, text, round(scale, 4), round(rot, 2),
               round(reveal, 4))
        if key in self._xform_cache:
            return self._xform_cache[key]

        if kind == "caption":
            if not text:
                return None, (0, 0)
            img, pivot = _render_text(dict(lay, text=text))
        elif kind == "text":
            img, pivot = _render_text(lay)
        elif kind == "curve":
            img, pivot = _render_curve(lay, reveal)
        else:
            img, pivot = self.lib.get(asset)

        if abs(scale - 1.0) > 1e-4:
            nw = max(1, int(round(img.width * scale)))
            nh = max(1, int(round(img.height * scale)))
            img = img.resize((nw, nh), Image.LANCZOS)
            pivot = (pivot[0] * scale, pivot[1] * scale)
        if abs(rot) > 1e-3:
            img = img.rotate(rot, resample=Image.BICUBIC, center=pivot)
        if kind == "image" and reveal < 0.999:
            cut = int(img.width * max(0.0, reveal))
            if cut < img.width:
                img = img.copy()
                alpha = img.getchannel("A")
                ImageDraw.Draw(alpha).rectangle(
                    [cut, 0, img.width, img.height], fill=0)
                img.putalpha(alpha)

        if len(self._xform_cache) > 900:
            self._xform_cache.clear()
        self._xform_cache[key] = (img, pivot)
        return img, pivot

    # ---- one frame
    def frame(self, t):
        stage = Image.new("RGB", self.size, (0, 0, 0))
        bg = self.spec.get("bg")
        if bg:
            bgi, _ = self.lib.get(bg)
            # background is padded by the library; crop its centre back out
            left = (bgi.width - self.size[0]) // 2
            top = (bgi.height - self.size[1]) // 2
            stage.paste(bgi.crop((left, top, left + self.size[0],
                                  top + self.size[1])).convert("RGB"), (0, 0))

        for lay in sorted(self.layers, key=lambda l: l.get("z", 0)):
            lid = lay["id"]
            alpha = self.value(lid, "alpha", t, lay.get("alpha", 1.0))
            if alpha <= 0.002:
                continue
            img, pivot = self._layer_image(lay, t)
            if img is None:
                continue
            x = self.value(lid, "x", t, lay["pos"][0])
            y = self.value(lid, "y", t, lay["pos"][1])
            ox = int(round(x - pivot[0]))
            oy = int(round(y - pivot[1]))
            mask = img.getchannel("A")
            if alpha < 0.998:
                mask = mask.point(lambda v, a=alpha: int(v * a))
            stage.paste(img.convert("RGB"), (ox, oy), mask)

        zoom = self.value("camera", "zoom", t, 1.0)
        if abs(zoom - 1.0) > 1e-4:
            cx = self.value("camera", "cx", t, self.size[0] / 2)
            cy = self.value("camera", "cy", t, self.size[1] / 2)
            vw, vh = self.size[0] / zoom, self.size[1] / zoom
            l = max(0, min(self.size[0] - vw, cx - vw / 2))
            tp = max(0, min(self.size[1] - vh, cy - vh / 2))
            stage = stage.crop((int(l), int(tp), int(l + vw), int(tp + vh))
                               ).resize(self.size, Image.BICUBIC)
        return stage

    # ---- render
    def render(self, out_path, audio=None, crf=18, log=print, frames=None):
        import time
        n = int(frames) if frames else int(round(self.duration * self.fps))
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{self.size[0]}x{self.size[1]}", "-r", str(self.fps),
               "-i", "-"]
        if audio:
            cmd += ["-i", audio, "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                "-pix_fmt", "yuv420p", out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time()
        for i in range(n):
            proc.stdin.write(self.frame(i / self.fps).tobytes())
            if log and i and i % 60 == 0:
                el = time.time() - t0
                log(f"  {i}/{n} frames  {i / el:.1f} fps")
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited {rc}")
        el = time.time() - t0
        if log:
            log(f"  {n} frames in {el:.1f}s  ({n / el:.2f} frames/sec render)")
        return {"frames": n, "seconds": el, "fps_render": n / el}


def _render_chunk(args):
    spec, assets_dir, a, b, part, crf = args
    sc = Scene(spec, Library(assets_dir))
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{sc.size[0]}x{sc.size[1]}", "-r", str(sc.fps), "-i", "-",
           "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
           "-pix_fmt", "yuv420p", part]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(a, b):
        proc.stdin.write(sc.frame(i / sc.fps).tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on frames {a}-{b}")
    return part, b - a


def render_parallel(spec, assets_dir, out_path, audio=None, crf=18,
                    workers=None, log=print, frames=None):
    """Render across every core, then concatenate.

    One process gets about 9 frames/sec at 1080p, so a 15-minute video is
    roughly 50 minutes single-threaded. Split across a 4-core runner it is
    closer to 13.
    """
    import multiprocessing as mp
    import shutil
    import tempfile
    import time

    workers = workers or max(1, os.cpu_count() or 1)
    sc = Scene(spec, Library(assets_dir))
    # The caller may state the exact frame count. It should: the engine used
    # to round where the pipeline truncates, which put a scene one frame out
    # of step with every card on any slot that was not a whole second.
    n = int(frames) if frames else int(round(sc.duration * sc.fps))
    workers = max(1, min(workers, n))
    edges = [round(i * n / workers) for i in range(workers + 1)]
    tmp = tempfile.mkdtemp(prefix="scene_")
    try:
        jobs = [(spec, assets_dir, edges[i], edges[i + 1],
                 os.path.join(tmp, f"part{i:03d}.mp4"), crf)
                for i in range(workers) if edges[i + 1] > edges[i]]
        t0 = time.time()
        if workers == 1:
            parts = [_render_chunk(j) for j in jobs]
        else:
            with mp.Pool(len(jobs)) as pool:
                parts = pool.map(_render_chunk, jobs)
        el = time.time() - t0
        if log:
            log(f"  {n} frames on {len(jobs)} workers in {el:.1f}s "
                f"({n / el:.2f} frames/sec)")

        listing = os.path.join(tmp, "parts.txt")
        with open(listing, "w") as fh:
            for part, _ in parts:
                fh.write(f"file '{part}'\n")
        silent = os.path.join(tmp, "joined.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat",
                        "-safe", "0", "-i", listing, "-c", "copy", silent],
                       check=True)
        if audio:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                            "-i", silent, "-i", audio, "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "192k", "-shortest",
                            out_path], check=True)
        else:
            shutil.move(silent, out_path)
        return {"frames": n, "seconds": el, "workers": len(jobs),
                "fps_render": n / el}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def load(scene_path, assets_dir):
    with open(scene_path) as fh:
        return Scene(json.load(fh), Library(assets_dir))


if __name__ == "__main__":
    sc = load(sys.argv[1], sys.argv[2])
    sc.render(sys.argv[3], audio=sys.argv[4] if len(sys.argv) > 4 else None)
