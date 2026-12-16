"""
Fully automated long-form video pipeline.

Flow: pick next script -> local Piper narration, one sentence at a time ->
data cards and art-free scenes -> sentence-synced English subtitles ->
thumbnail -> YouTube upload. No stock footage; nothing is fetched but the voice.

Runs unattended via GitHub Actions (.github/workflows/publish.yml).

Queue format (scripts_queue.json) is BEAT-BASED. Every beat carries either a
"card" (data graphic) or a "scene" (art-free motion: statement, compare_two),
and a "subtitle": a list with one English line per Hindi sentence.

  {
    "id": 1,
    "title": "...",
    "description": "...",
    "used": false,
    "beats": [
      {"text": "Hindi narration.", "subtitle": ["English line."],
       "scene": {"type": "statement", "lines": ["BIG TYPE"]}},
      ...
    ]
  }
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import textwrap
import time

import requests
from PIL import Image, ImageDraw, ImageFont

# Narration provider. "edge" is the default: Microsoft Edge neural voices need
# no account, no card and no billing, which matters because Google Cloud in
# India demands a INR 1,000 prepayment before the free tier can be touched.
# Google Cloud TTS ("google") stays fully wired and is the better voice; flip
# TTS_PROVIDER to "google" once GOOGLE_TTS_API_KEY exists. "elevenlabs" also
# still works but its free tier (10,000 chars) cannot finish one long video.
# Default provider is piper: a local neural model. Nothing leaves the runner
# at synthesis time, so Microsoft's rate limiting (close code 1006, which
# silently produced a 3-second opening line) cannot happen. Set TTS_PROVIDER
# to edge / google / elevenlabs to switch back.
TTS_PROVIDER = os.environ.get("TTS_PROVIDER", "piper").strip().lower()
PIPER_VOICE = os.environ.get("PIPER_VOICE", "hi_IN-rohan-medium").strip()
PIPER_DATA_DIR = os.environ.get("PIPER_DATA_DIR", "piper_voices").strip()
# >1.0 is slower. Documentary narration reads better a shade under natural.
PIPER_LENGTH_SCALE = float(os.environ.get("PIPER_LENGTH_SCALE", "1.0"))
PIPER_SENTENCE_SILENCE = float(
    os.environ.get("PIPER_SENTENCE_SILENCE", "0.35"))

# Default is the Hindi voice: this channel narrates in Hindi with English
# subtitles burned over it. Set EDGE_VOICE_NAME in the repo to override
# (e.g. hi-IN-SwaraNeural for a female voice, or an en-US name).
EDGE_VOICE_NAME = os.environ.get("EDGE_VOICE_NAME", "hi-IN-MadhurNeural").strip()
EDGE_RATE = os.environ.get("EDGE_RATE", "-5%").strip()

# Upload visibility. Defaults to public so the scheduled runs behave as before;
# a manual run can pass unlisted/private to audition a change before it is
# seen. A non-public run does NOT consume the script (see main), so the test
# video and the real one are built from the same source.
YT_PRIVACY = os.environ.get("YT_PRIVACY", "public").strip().lower()
if YT_PRIVACY not in ("public", "unlisted", "private"):
    YT_PRIVACY = "public"

# Release slots. GitHub's cron has started runs 7-20 hours late on this repo,
# so the cron cannot decide when a video goes public. Instead a public run
# uploads the video as PRIVATE with a YouTube publishAt time, and YouTube
# itself releases it at the next free slot. Days are Python weekdays (Mon=0),
# the time is IST. Leave PUBLISH_DAYS empty to upload public immediately.
PUBLISH_DAYS = [int(d) for d in
                os.environ.get("PUBLISH_DAYS", "").replace(" ", "").split(",")
                if d != ""]
PUBLISH_TIME_IST = os.environ.get("PUBLISH_TIME_IST", "18:00").strip()
# A slot closer than this when the upload finishes is skipped for the next.
PUBLISH_MIN_LEAD_HOURS = float(os.environ.get("PUBLISH_MIN_LEAD_HOURS", "2"))
# If the next free slot is further away than this, the run has nothing to do
# (the slot is already filled by an earlier run) and stops without uploading.
PUBLISH_MAX_AHEAD_DAYS = float(os.environ.get("PUBLISH_MAX_AHEAD_DAYS", "4"))

GOOGLE_TTS_API_KEY = os.environ.get("GOOGLE_TTS_API_KEY", "").strip()
GOOGLE_VOICE_NAME = os.environ.get("GOOGLE_VOICE_NAME", "").strip()

ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID")  # optional override

QUEUE_FILE = "scripts_queue.json"
OUTPUT_DIR = "output"

WIDTH, HEIGHT, FPS = 1920, 1080, 25
CAPTIONS = os.environ.get("CAPTIONS", "1") != "0"
MUSIC = os.environ.get("MUSIC", "1") != "0"
MUSIC_GAIN_DB = -26             # bed sits well under the narration


# --------------------------------------------------------------------------- #
# queue
# --------------------------------------------------------------------------- #

def load_next_script():
    with open(QUEUE_FILE) as f:
        queue = json.load(f)
    for item in queue:
        if not item.get("used"):
            return item, queue
    raise SystemExit("No unused scripts left in scripts_queue.json — add more.")


def mark_used(item, queue, video_id=None, publish_at=None):
    for q in queue:
        if q["id"] == item["id"]:
            q["used"] = True
            if video_id:
                q["video_id"] = video_id
            if publish_at:
                q["publish_at"] = publish_at
    with open(QUEUE_FILE, "w") as f:
        json.dump(queue, f, indent=2, ensure_ascii=False)
        f.write("\n")



def _ist():
    import datetime as dt
    return dt.timezone(dt.timedelta(hours=5, minutes=30))


def next_publish_slot(queue, now=None):
    """The next free release slot, as an aware UTC datetime, or None.

    Free means: on a PUBLISH_DAYS weekday at PUBLISH_TIME_IST, at least
    PUBLISH_MIN_LEAD_HOURS from now, and later than every slot already taken
    by a used script. Taking the slot after the last one taken means two late
    runs can never put two videos in the same slot.
    """
    import datetime as dt
    if not PUBLISH_DAYS:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    earliest = now + dt.timedelta(hours=PUBLISH_MIN_LEAD_HOURS)
    for q in queue:
        if q.get("used") and q.get("publish_at"):
            taken = dt.datetime.fromisoformat(
                q["publish_at"].replace("Z", "+00:00"))
            if taken >= earliest:
                earliest = taken + dt.timedelta(minutes=1)
    hh, mm = (int(x) for x in PUBLISH_TIME_IST.split(":"))
    day = earliest.astimezone(_ist()).date()
    for k in range(15):
        d = day + dt.timedelta(days=k)
        if d.weekday() not in PUBLISH_DAYS:
            continue
        slot = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=_ist())
        if slot >= earliest:
            return slot.astimezone(dt.timezone.utc)
    return None


def slot_text(slot):
    return slot.astimezone(_ist()).strftime("%a %d %b %Y, %H:%M IST")


def script_beats(item):
    """Return [(text, beat_dict)] for every beat that has narration."""
    if item.get("beats"):
        return [(b["text"].strip(), b) for b in item["beats"]
                if b.get("text", "").strip()]
    raise SystemExit("Script has no beats. The flat 'script' format needed "
                     "stock footage, which is gone; write it as beats.")


_SENT_SPLIT = re.compile(r"(?<=[.?!।])\s+")
_INITIAL = re.compile(r"(?:^|[\s.])[A-Za-z]\.$")


def split_sentences(text):
    """Split on . ? ! and the Devanagari danda (U+0964).

    An initial like the "S." of "S.O. 5690(E)" is not a sentence end. Used on
    the Hindi to decide what Piper synthesises separately, and on a plain
    string subtitle to try to pair it with the Hindi.
    """
    out, cur = [], ""
    for tok in _SENT_SPLIT.split(re.sub(r"\s+", " ", text.strip())):
        cur = (cur + " " + tok).strip()
        if _INITIAL.search(cur):
            continue
        out.append(cur)
        cur = ""
    if cur:
        out.append(cur)
    return [s for s in out if re.search(r"\w", s)]


def subtitle_lines(beat, n_sentences):
    """English subtitle for each Hindi sentence, or None to spread evenly.

    The reliable form is a LIST, one entry per Hindi sentence, in order. An
    empty string means "no subtitle while this sentence plays". A plain string
    is still accepted and split into sentences, but translations merge and
    drop sentences, so its count rarely matches; when it does not, the beat
    falls back to an even spread and says so.
    """
    sub = beat.get("subtitle") if isinstance(beat, dict) else None
    if not sub:
        return None
    if isinstance(sub, list):
        parts = [str(s).strip() for s in sub]
    else:
        parts = split_sentences(sub)
    return parts if len(parts) == n_sentences else None


# --------------------------------------------------------------------------- #
# narration
# --------------------------------------------------------------------------- #

def resolve_voice_id():
    """Use ELEVENLABS_VOICE_ID if set, else the account's first available voice.
    Avoids hardcoding an ID that may not exist on every account/plan."""
    global ELEVENLABS_VOICE_ID
    if ELEVENLABS_VOICE_ID:
        return ELEVENLABS_VOICE_ID
    r = requests.get("https://api.elevenlabs.io/v1/voices",
                     headers={"xi-api-key": ELEVENLABS_API_KEY}, timeout=30)
    if not r.ok:
        print(f"ElevenLabs /v1/voices error {r.status_code}: {r.text[:1000]}")
    r.raise_for_status()
    voices = r.json().get("voices", [])
    if not voices:
        raise SystemExit("ElevenLabs account has no voices available.")
    ELEVENLABS_VOICE_ID = voices[0]["voice_id"]
    print(f"  voice: {voices[0].get('name')} ({ELEVENLABS_VOICE_ID})")
    return ELEVENLABS_VOICE_ID


# Per-request caps differ by provider: ElevenLabs rejects over 10,000 characters,
# Google Cloud TTS over 5,000 bytes. Beats run ~860 chars so neither normally
# bites, but the splitter below guarantees it.
MAX_TTS_CHARS = 4500 if TTS_PROVIDER in ("google", "edge") else 9500
BEAT_GAP_SECONDS = 0.35   # breath between beats; also masks any prosody seam


def split_long(text, limit=MAX_TTS_CHARS):
    """Safety net if a single beat is ever written over the request cap."""
    if len(text) <= limit:
        return [text]
    out, cur = [], ""
    for sentence in text.replace("? ", "?|").replace("! ", "!|") \
                        .replace(". ", ".|").split("|"):
        if len(cur) + len(sentence) + 1 > limit and cur:
            out.append(cur.strip())
            cur = sentence
        else:
            cur += (" " if cur else "") + sentence
    if cur.strip():
        out.append(cur.strip())
    return out


def synthesise_beats(beats, out_dir):
    """One TTS request per beat.

    Required, not merely tidy: a 15-25 minute script runs 11-20k characters and
    ElevenLabs caps a single request at 10,000. Synthesising per beat also
    yields the REAL duration of each beat, so visuals cut exactly where the
    narration moves on instead of being apportioned by word count.
    """
    import narration

    parts = []
    for i, (text, beat) in enumerate(beats):
        ext = "wav" if TTS_PROVIDER == "piper" else "mp3"
        path = os.path.join(out_dir, f"beat_{i:03d}.{ext}")
        sent_spans = None
        if TTS_PROVIDER == "piper":
            # Piper has no SSML and usable prosody of its own, so narration.py's
            # edge-tts splicing is skipped. Each sentence is synthesised on its
            # own so its real span inside the beat is known (see
            # piper_tts_sentences); that span is what the subtitles are hung on.
            clean = narration.strip_pauses(text)
            sent_spans = piper_tts_sentences(split_sentences(clean), path)
            align = None
        else:
            align, clean, _ = narration.synthesise(
                text, path, generate_voice, work_dir=out_dir)
        # The real file length, not the splice arithmetic: the mp3 encoder pads
        # the tail, and visual slots are cut against the file that actually
        # plays. Word timings come from the splice; a beat's SLOT comes from
        # the file. They differ by tens of milliseconds, never more.
        dur = media_duration(path)

        # A beat far shorter than its text means segments came back with no
        # audio and got spliced in as silence. That is not a wobble to ride
        # out: run 46 produced 3.0s for a 195-character opening line and would
        # have published it. Measured Hindi runs about 14 chars/sec, so this
        # floor sits at roughly a third of that -- slack enough never to fire
        # on a fast read, tight enough to catch a beat that is mostly silence.
        floor = len(clean) / 40.0
        if dur < floor:
            raise SystemExit(
                f"Beat {i+1} produced {dur:.1f}s of audio for {len(clean)} "
                f"characters (expected at least {floor:.1f}s). The voice "
                f"returned little or no audio. Refusing to build a video with "
                f"a silent beat in it.")

        parts.append({"path": path, "text": clean, "beat": beat,
                      "align": align, "dur": dur, "sentences": sent_spans})
        print(f"  beat {i+1:2d}/{len(beats)}: {dur:5.1f}s  ({len(clean)} chars)")
    return parts


def concat_wav(paths, out_path, gap=0.0):
    """Join WAV beats sample-exactly, with `gap` seconds of silence between.

    Beat k then starts at exactly sum(len(beats before k)) + k*gap, which is
    what the subtitle and visual timings assume.
    """
    import wave
    params, chunks = None, []
    for p in paths:
        with wave.open(p, "rb") as rf:
            pr = (rf.getnchannels(), rf.getsampwidth(), rf.getframerate())
            if params and pr != params:
                raise SystemExit(f"{p} is {pr}, others are {params}; cannot splice.")
            params = pr
            chunks.append(rf.readframes(rf.getnframes()))
    ch, w, r = params
    sil = b"\x00" * (int(gap * r) * ch * w)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(ch); wf.setsampwidth(w); wf.setframerate(r)
        for k, c in enumerate(chunks):
            if k:
                wf.writeframes(sil)
            wf.writeframes(c)
    return int(gap * r) / r          # the gap as actually written, in seconds


def concat_audio(paths, out_path, gap=0.0):
    """Join mp3 parts, optionally with a short silence between them."""
    list_file = out_path + ".txt"
    silence = None
    if gap > 0:
        silence = out_path + ".sil.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", f"anullsrc=r=44100:cl=mono", "-t", f"{gap}",
                        "-c:a", "libmp3lame", silence], check=True, timeout=120)
    with open(list_file, "w") as f:
        for k, p in enumerate(paths):
            f.write(f"file '{os.path.abspath(p)}'\n")
            if silence and k < len(paths) - 1:
                f.write(f"file '{os.path.abspath(silence)}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat",
                    "-safe", "0", "-i", list_file, "-c", "copy", out_path],
                   check=True, timeout=600)


_GOOGLE_VOICE = None


def resolve_google_voice():
    """Pick the best available en-US voice at runtime rather than hardcoding a
    name that may not exist on this project. Preference order is quality-first:
    Chirp3 HD, then Neural2, then Wavenet, then Standard."""
    global _GOOGLE_VOICE
    if _GOOGLE_VOICE:
        return _GOOGLE_VOICE
    if GOOGLE_VOICE_NAME:
        _GOOGLE_VOICE = GOOGLE_VOICE_NAME
        print(f"  voice (pinned): {_GOOGLE_VOICE}")
        return _GOOGLE_VOICE

    r = requests.get("https://texttospeech.googleapis.com/v1/voices",
                     params={"languageCode": "en-US"},
                     headers={"X-Goog-Api-Key": GOOGLE_TTS_API_KEY}, timeout=30)
    if not r.ok:
        print(f"Google /v1/voices error {r.status_code}: {r.text[:1000]}")
    r.raise_for_status()
    voices = r.json().get("voices", [])
    if not voices:
        raise SystemExit("Google TTS returned no en-US voices.")

    def rank(v):
        n = v.get("name", "")
        tier = (0 if "Chirp3-HD" in n else 1 if "Neural2" in n else
                2 if "Wavenet" in n else 3)
        # A male voice suits authoritative case-study narration.
        gender = 0 if v.get("ssmlGender") == "MALE" else 1
        return (tier, gender, n)

    best = sorted(voices, key=rank)[0]
    _GOOGLE_VOICE = best["name"]
    print(f"  voice: {_GOOGLE_VOICE} ({best.get('ssmlGender')})  "
          f"[{len(voices)} en-US voices available]")
    return _GOOGLE_VOICE


def google_tts(text, out_path):
    """Synthesise via Google Cloud TTS.

    Uses the REST endpoint with an API key header: the official client
    libraries do not accept API keys, but the REST API does, which keeps setup
    to one secret instead of a service-account JSON.

    Returns None — Google does not return character alignment, so captions fall
    back to proportional timing within each beat (beats are only ~40-55s, so
    drift stays small).
    """
    import base64

    voice = resolve_google_voice()
    payload = {
        "input": {"text": text},
        "voice": {"languageCode": "en-US", "name": voice},
        "audioConfig": {"audioEncoding": "MP3"},
    }
    # Chirp voices reject speaking-rate tuning; others benefit from a slightly
    # slower, more deliberate read for this format.
    if "Chirp" not in voice:
        payload["audioConfig"]["speakingRate"] = 0.95

    r = requests.post("https://texttospeech.googleapis.com/v1/text:synthesize",
                      json=payload,
                      headers={"X-Goog-Api-Key": GOOGLE_TTS_API_KEY,
                               "Content-Type": "application/json"},
                      timeout=180)
    if not r.ok:
        print(f"Google TTS error {r.status_code}: {r.text[:2000]}")
    r.raise_for_status()
    audio = r.json().get("audioContent")
    if not audio:
        raise SystemExit("Google TTS returned no audioContent.")
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(audio))
    return None


# Preference order when EDGE_VOICE_NAME is unset. Multilingual voices first:
# they handle the Indian names, company names and figures in these scripts with
# noticeably fewer mispronunciations than the older en-US neural voices.
# Chosen by ear against a blind five-voice comparison on a real passage.
# Microsoft tags Eric "Rational", and it also measured the widest loudness range
# of the voices tested (7.2 LU). Andrew, the previous default, is tagged
# "Warm, Confident" -- a presenter. This format is a document read aloud, which
# wants a reader. Christopher ("Reliable, Authority") is the fallback.
EDGE_VOICE_PREFERENCE = [
    "en-US-EricNeural",
    "en-US-ChristopherNeural",
    "en-US-SteffanNeural",
    "en-US-AndrewMultilingualNeural",
    "en-US-AndrewNeural",
    "en-US-BrianNeural",
]


def resolve_edge_voice():
    """Pick the best available Edge voice rather than hardcoding one."""
    global _EDGE_VOICE
    if _EDGE_VOICE:
        return _EDGE_VOICE
    if EDGE_VOICE_NAME:
        _EDGE_VOICE = EDGE_VOICE_NAME
        print(f"Edge voice (from EDGE_VOICE_NAME): {_EDGE_VOICE}")
        return _EDGE_VOICE
    import asyncio
    import edge_tts
    try:
        names = {v["ShortName"] for v in asyncio.run(edge_tts.list_voices())}
    except Exception as exc:                      # listing is a nicety, not a need
        print(f"  (voice listing failed: {exc}; using first preference)")
        _EDGE_VOICE = EDGE_VOICE_PREFERENCE[0]
        return _EDGE_VOICE
    for name in EDGE_VOICE_PREFERENCE:
        if name in names:
            _EDGE_VOICE = name
            print(f"Edge voice: {name}  [{len(names)} voices available]")
            return name
    raise SystemExit("No suitable Edge voice found.")


_EDGE_VOICE = None


def boundaries_to_alignment(text, boundaries):
    """Convert Edge WordBoundary events into the character-alignment shape the
    caption builder already understands.

    Edge reports offsets in 100-nanosecond ticks. Spreading each word's span
    evenly across its characters is an approximation, but captions are grouped
    back into ~42-character lines, so per-character error never surfaces.
    """
    if not boundaries:
        return None
    chars, starts, ends = [], [], []
    cursor = 0
    for b in boundaries:
        word = b.get("text") or ""
        if not word:
            continue
        idx = text.find(word, cursor)
        if idx == -1:                              # normalisation moved it; skip
            continue
        start = b["offset"] / 1e7
        dur = max(b.get("duration", 0) / 1e7, 1e-3)
        for k in range(cursor, idx):               # spaces/punctuation before it
            chars.append(text[k]); starts.append(start); ends.append(start)
        n = len(word)
        for k, ch in enumerate(word):
            chars.append(ch)
            starts.append(start + dur * k / n)
            ends.append(start + dur * (k + 1) / n)
        cursor = idx + len(word)
    tail = ends[-1] if ends else 0.0
    for k in range(cursor, len(text)):
        chars.append(text[k]); starts.append(tail); ends.append(tail)
    return {"characters": chars,
            "character_start_times_seconds": starts,
            "character_end_times_seconds": ends}


def edge_tts_synth(text, out_path, attempts=3, rate=None, volume=None, pitch=None):
    """Synthesise via Microsoft Edge neural voices.

    No key, no account, no billing. The trade-off is that this is an unofficial
    endpoint, so it is retried with backoff and failures are made loud rather
    than silently producing a truncated video.

    Returns word-level alignment, which is strictly better than Google TTS here
    (Google returns none), so captions land on the word rather than being
    apportioned proportionally.
    """
    import asyncio
    import edge_tts

    voice = resolve_edge_voice()
    # Per-segment delivery. edge-tts only exposes rate/volume/pitch per REQUEST,
    # which is exactly why narration is synthesised one segment at a time: it is
    # the only place variation can be introduced.
    kw = {"rate": rate or EDGE_RATE}
    if volume:
        kw["volume"] = volume
    if pitch:
        kw["pitch"] = pitch

    async def run():
        audio, boundaries = bytearray(), []
        # edge-tts 7.1.0 added a `boundary` argument and defaulted it to
        # "SentenceBoundary". Left implicit, the stream returns one event per
        # SENTENCE, the WordBoundary branch below never fires, and captions
        # silently fall back to timing words evenly across the beat -- which
        # looks like captions that drift out of sync with the voice. Never rely
        # on the default. Older releases do not accept the argument at all, so
        # the TypeError path keeps this working on edge-tts < 7.1.0.
        try:
            comm = edge_tts.Communicate(
                text, voice, boundary="WordBoundary", **kw)
        except TypeError:
            comm = edge_tts.Communicate(text, voice, **kw)
        async for ev in comm.stream():
            if ev["type"] == "audio":
                audio.extend(ev["data"])
            elif ev["type"] == "WordBoundary":
                boundaries.append(ev)
        return bytes(audio), boundaries

    last = None
    for attempt in range(1, attempts + 1):
        try:
            audio, boundaries = asyncio.run(run())
            if not audio:
                raise RuntimeError("edge-tts returned no audio")
            with open(out_path, "wb") as f:
                f.write(audio)
            if not boundaries:
                # Loud, not fatal. Without word timings the captions still get
                # written, but evenly spaced instead of landing on the word.
                # That degradation is invisible in a log unless it is shouted.
                print("  !! CAPTION WARNING: edge-tts returned no WordBoundary "
                      "events; captions for this beat will be evenly spaced, "
                      "not word-synced. Check the edge-tts version.")
            return boundaries_to_alignment(text, boundaries)
        except Exception as exc:
            last = exc
            print(f"  edge-tts attempt {attempt}/{attempts} failed: {exc}")
            if attempt < attempts:
                time.sleep(3 * attempt)
    raise SystemExit(
        f"edge-tts failed after {attempts} attempts: {last}\n"
        "This is an unofficial endpoint and can break without notice. "
        "Set TTS_PROVIDER=google (with GOOGLE_TTS_API_KEY) to switch providers."
    )


# Hard spend guard. Google Cloud TTS requires a billing account, so a runaway
# retry loop would bill a real card rather than simply erroring. One long-form
# script is ~12k characters; 60k is five scripts' worth in a single run, which
# can only mean something has gone wrong. Abort rather than spend.
TTS_CHAR_BUDGET = int(os.environ.get("TTS_CHAR_BUDGET", "60000"))
_TTS_CHARS_USED = 0


def generate_voice(text, out_path, rate=None, volume=None, pitch=None):
    """Dispatch to the configured narration provider."""
    global _TTS_CHARS_USED
    _TTS_CHARS_USED += len(text)
    if _TTS_CHARS_USED > TTS_CHAR_BUDGET:
        raise SystemExit(
            f"Aborting: this run has asked for {_TTS_CHARS_USED} characters of "
            f"narration, over the {TTS_CHAR_BUDGET} budget. Something is looping."
        )
    if TTS_PROVIDER == "piper":
        return piper_tts(text, out_path)
    if TTS_PROVIDER == "edge":
        return edge_tts_synth(text, out_path, rate=rate, volume=volume, pitch=pitch)
    if TTS_PROVIDER == "google":
        if not GOOGLE_TTS_API_KEY:
            raise SystemExit("GOOGLE_TTS_API_KEY is not set (TTS_PROVIDER=google).")
        return google_tts(text, out_path)
    if not ELEVENLABS_API_KEY:
        raise SystemExit("ELEVENLABS_API_KEY is not set (TTS_PROVIDER=elevenlabs).")
    return elevenlabs_tts(text, out_path)


_PIPER_READY = False


def ensure_piper_voice():
    """Fetch the voice once per run. The only network call piper ever makes."""
    global _PIPER_READY
    if _PIPER_READY:
        return os.path.join(PIPER_DATA_DIR, PIPER_VOICE + ".onnx")
    os.makedirs(PIPER_DATA_DIR, exist_ok=True)
    model = os.path.join(PIPER_DATA_DIR, PIPER_VOICE + ".onnx")
    if not os.path.exists(model):
        print(f"  downloading piper voice {PIPER_VOICE} ...")
        for attempt in range(1, 4):
            try:
                subprocess.run(
                    [sys.executable, "-m", "piper.download_voices",
                     "--download-dir", PIPER_DATA_DIR, PIPER_VOICE],
                    check=True, timeout=600)
                break
            except (subprocess.CalledProcessError,
                    subprocess.TimeoutExpired) as exc:
                if attempt == 3:
                    raise SystemExit(
                        f"Could not download piper voice {PIPER_VOICE}: {exc}")
                time.sleep(5 * attempt)
    if not os.path.exists(model):
        raise SystemExit(f"piper voice {PIPER_VOICE} missing after download.")
    _PIPER_READY = True
    return model


_PIPER_VOICE_OBJ = None


def _piper_voice():
    """Load the model once per run. Loading per sentence would cost ~1s each."""
    global _PIPER_VOICE_OBJ
    if _PIPER_VOICE_OBJ is None:
        try:
            from piper_tts import PiperVoice
        except ImportError:                    # piper-tts < 1.9 exposes `piper`
            from piper import PiperVoice
        _PIPER_VOICE_OBJ = PiperVoice.load(ensure_piper_voice())
    return _PIPER_VOICE_OBJ


def piper_tts_sentences(sentences, out_path, gap=None):
    """Synthesise each sentence on its own and splice them with a fixed gap.

    The point is the return value: the MEASURED start and end of every
    sentence inside the beat, counted in samples, not estimated. English
    subtitles are a translation, so no word of them lines up with any word of
    the Hindi -- but sentence k of the English does line up with sentence k of
    the Hindi, and this is the only timing that can be measured for that.

    Piper already synthesises sentence by sentence internally, so splitting
    here does not change the prosody; it only exposes the boundaries.
    """
    import io
    import wave
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig

    global _TTS_CHARS_USED
    _TTS_CHARS_USED += sum(len(s) for s in sentences)
    if _TTS_CHARS_USED > TTS_CHAR_BUDGET:
        raise SystemExit(f"Aborting: {_TTS_CHARS_USED} characters requested, "
                         f"over the {TTS_CHAR_BUDGET} budget. Something is looping.")

    gap = PIPER_SENTENCE_SILENCE if gap is None else gap
    voice = _piper_voice()
    cfg = SynthesisConfig(length_scale=PIPER_LENGTH_SCALE)
    pcm, spans, rate, width, chans = bytearray(), [], None, None, None
    for k, sent in enumerate(sentences):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            voice.synthesize_wav(sent, wf, syn_config=cfg)
        buf.seek(0)
        with wave.open(buf, "rb") as rf:
            rate, width, chans = rf.getframerate(), rf.getsampwidth(), rf.getnchannels()
            frames = rf.readframes(rf.getnframes())
        if k:
            pcm.extend(b"\x00" * (int(gap * rate) * width * chans))
        base = len(pcm) // (width * chans)
        pcm.extend(frames)
        # Piper pads every sentence with ~0.25s of silence each side. The span
        # a subtitle hangs on is the SPEECH inside it, not the padding:
        # measured on run-49 test audio, timing from the padding put every
        # subtitle 0.3s ahead of its voice.
        a, b = _speech_bounds(frames, width, chans, rate=rate)
        if (b - a) / rate < 0.15:
            raise SystemExit(f"Sentence {k+1} came back with {(b-a)/rate:.2f}s "
                             f"of speech: {sent!r}")
        spans.append(((base + a) / rate, (base + b) / rate))

    # WAV, not mp3: an mp3 carries encoder padding, and splicing mp3 beats
    # with -c copy added ~0.04s of unaccounted delay per beat (0.3s by beat 9
    # in the run-49 test). Beats stay WAV until the final AAC encode.
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(chans); wf.setsampwidth(width); wf.setframerate(rate)
        wf.writeframes(bytes(pcm))
    return spans


def _speech_bounds(frames, width, chans, thresh=0.02, hop=0.01, rate=22050):
    """First and last sample index where the signal is above ~-34 dBFS."""
    import array
    if width != 2:
        return 0, len(frames) // (width * chans)
    s = array.array("h", frames)
    if chans > 1:
        s = s[::chans]
    lim = int(32767 * thresh)
    step = max(1, int(hop * rate))
    idx = [i for i in range(0, len(s), step) if max(map(abs, s[i:i + step]), default=0) > lim]
    if not idx:
        return 0, len(s)
    return idx[0], min(len(s), idx[-1] + step)


def piper_tts(text, out_path):
    """Local neural narration. Returns None: piper reports no word timings,
    so beats that need captions must carry an English "subtitle" instead."""
    model = ensure_piper_voice()
    wav = out_path + ".piper.wav"
    subprocess.run(
        [sys.executable, "-m", "piper", "-m", model,
         "--data-dir", PIPER_DATA_DIR,
         "--length-scale", f"{PIPER_LENGTH_SCALE}",
         "--sentence-silence", f"{PIPER_SENTENCE_SILENCE}",
         "-f", wav, "--", text],
        check=True, timeout=900)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav,
         "-codec:a", "libmp3lame", "-b:a", "192k", out_path],
        check=True, timeout=300)
    os.remove(wav)
    return None


def elevenlabs_tts(text, out_path):
    """Synthesise narration. Returns character-level alignment when the API
    provides it, else None (callers fall back to proportional timing)."""
    import base64

    voice_id = resolve_voice_id()
    headers = {"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json"}
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.75},
    }

    # with-timestamps gives us captions for free from the same synthesis call.
    ts_url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
    r = requests.post(ts_url, json=payload, headers=headers, timeout=600)
    if r.ok:
        try:
            data = r.json()
            with open(out_path, "wb") as f:
                f.write(base64.b64decode(data["audio_base64"]))
            align = data.get("normalized_alignment") or data.get("alignment")
            if align and align.get("characters"):
                print(f"  narration + timings ok ({len(align['characters'])} chars)")
                return align
            print("  narration ok (no timings returned)")
            return None
        except Exception as e:
            print(f"  with-timestamps parse failed ({e.__class__.__name__}); falling back")

    # Fallback: plain synthesis endpoint.
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    r = requests.post(url, json=payload, headers=headers, timeout=600)
    if not r.ok:
        print(f"ElevenLabs error {r.status_code}: {r.text[:2000]}")
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)
    print("  narration ok (plain endpoint, no timings)")
    return None


def media_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


# --------------------------------------------------------------------------- #
# captions
# --------------------------------------------------------------------------- #

def alignment_char_times(align):
    """Normalise the two shapes ElevenLabs has used for alignment payloads."""
    chars = align.get("characters") or []
    starts = (align.get("character_start_times_seconds")
              or align.get("characterStartTimesSeconds") or [])
    ends = (align.get("character_end_times_seconds")
            or align.get("characterEndTimesSeconds") or [])
    n = min(len(chars), len(starts), len(ends))
    return chars[:n], starts[:n], ends[:n]


def caption_lines(text, align, total_duration, max_chars=42):
    """Group narration into short on-screen lines with start/end times."""
    words, cursor = [], 0
    if align:
        chars, starts, ends = alignment_char_times(align)
        joined = "".join(chars)
        # walk words through the aligned character stream
        for w in text.split():
            idx = joined.find(w, cursor)
            if idx == -1:
                words.append((w, None, None))
                continue
            j = min(idx + len(w) - 1, len(ends) - 1)
            words.append((w, starts[idx], ends[j]))
            cursor = idx + len(w)
    else:
        words = [(w, None, None) for w in text.split()]

    # fill any gaps proportionally so a partial alignment still works
    n = len(words)
    for i, (w, s, e) in enumerate(words):
        if s is None:
            s = total_duration * i / max(n, 1)
            e = total_duration * (i + 1) / max(n, 1)
            words[i] = (w, s, e)

    lines, cur, cur_start = [], [], None
    for w, s, e in words:
        if cur_start is None:
            cur_start = s
        candidate = " ".join(cur + [w])
        if len(candidate) > max_chars and cur:
            lines.append((cur_start, prev_end, " ".join(cur)))
            cur, cur_start = [w], s
        else:
            cur.append(w)
        prev_end = e
    if cur:
        lines.append((cur_start, prev_end, " ".join(cur)))
    return lines


def _ass_time(t):
    t = max(0.0, float(t))
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def write_subtitles(lines, path):
    """ASS gives control over size/outline that SRT does not."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,DejaVu Sans,64,&H00FFFFFF,&H00000000,&H80000000,-1,0,1,4,2,2,120,120,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header)
        for start, end, text in lines:
            if end is None or end <= start:
                end = start + 1.2
            safe = text.replace("{", "(").replace("}", ")").replace("\n", " ")
            f.write(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Caption,,0,0,0,,{safe}\n")


# --------------------------------------------------------------------------- #
# assembly
# --------------------------------------------------------------------------- #



# --------------------------------------------------------------------------- #
# data cards
# --------------------------------------------------------------------------- #

def build_card_frames(spec, span):
    """Turn one beat's card spec into frames. Returns [] if the spec is empty.

    Card figures come from the SCRIPT, which is sourced. Nothing here invents a
    number -- a wrong figure in 150px type is how this format loses trust.
    """
    import visuals as v

    kind = spec.get("type")
    if kind == "headlines":
        return v.headline_stack_frames(spec["items"], hold_frames=int(1.9 * FPS))
    if kind == "number":
        return v.giant_number_frames(spec["figure"], spec.get("caption", ""),
                                     spec.get("source", ""))
    if kind == "compare":
        items = [dict(i, colour=getattr(v, i.get("colour", "RED"))) for i in spec["items"]]
        return v.comparison_frames(spec.get("title", ""), items)
    if kind == "rows":
        rows = [dict(r, colour=getattr(v, r.get("colour", "WHITE"))) for r in spec["rows"]]
        total = spec.get("total")
        if total:
            total = dict(total, colour=getattr(v, total.get("colour", "RED")))
        return v.metric_rows_frames(spec.get("title", ""), rows, total)
    raise SystemExit(f"Unknown card type {kind!r}. Have: headlines, number, "
                     f"compare, rows.")


CARD_SCALE = 0.84


def render_card_segment(frames, span, out_path):
    """Render a card sequence to exactly `span` seconds."""
    import render_cards as rc
    import shutil

    seq = out_path + ".seq"
    shutil.rmtree(seq, ignore_errors=True)
    want = max(int(round(span * FPS)), 2)

    # Stretch or squeeze the holds so the cards fill the beat exactly.
    natural = sum(min(h, int(rc.MAX_STILL * FPS)) for _, h in frames) or 1
    k = want / natural
    scaled = [(img, max(6, int(min(h, int(rc.MAX_STILL * FPS)) * k))) for img, h in frames]

    n = rc.write_sequence(scaled, seq)
    # trim/pad to land on the exact frame count
    files = sorted(os.listdir(seq))
    while len(files) > want:
        os.remove(os.path.join(seq, files.pop()))
    if len(files) < want and files:
        last = os.path.join(seq, files[-1])
        for j in range(len(files), want):
            shutil.copy(last, os.path.join(seq, f"f_{j:06d}.png"))

    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", str(FPS), "-i", os.path.join(seq, "f_%06d.png"),
        "-t", f"{span:.3f}", "-an",
        # Cards are drawn for the full frame and put labels near the bottom.
        # Now that subtitles burn over cards too, the card is set at
        # CARD_SCALE, top-anchored, so the bottom band belongs to the
        # subtitle. Padding is the canvas edge colour, which the card's own
        # vignette already fades to.
        "-vf", (f"scale={int(WIDTH * CARD_SCALE) // 2 * 2}:-2,"
                f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:10:color=0x0B1116,"
                f"fps={FPS},setsar=1"),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
        "-pix_fmt", "yuv420p", out_path,
    ], check=True, timeout=1200)
    shutil.rmtree(seq, ignore_errors=True)
    return out_path


SCENE_ASSETS = os.path.join(OUTPUT_DIR, "scene_assets")


ART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art", "png")


def build_scene_library():
    """Asset library for the scene engine: the finished art in art/png.

    placeholders.build() still runs first because it writes the manifest
    (every asset's size and pivot). Every one of its grey placeholders is then
    overwritten by the real PNG of the same name, and the run stops if any
    name has no art -- so no placeholder can reach a published frame. bg_canvas
    (the data cards' own background) is added for the art-free scenes.
    """
    import placeholders
    import visuals
    from PIL import Image
    placeholders.build(SCENE_ASSETS)
    man_path = os.path.join(SCENE_ASSETS, "manifest.json")
    with open(man_path) as fh:
        man = json.load(fh)
    missing = []
    for name, entry in man.items():
        src = os.path.join(ART_DIR, name + ".png")
        if not os.path.exists(src):
            missing.append(name)
            continue
        size = Image.open(src).size
        if list(size) != list(entry["size"]):
            raise SystemExit(f"art/png/{name}.png is {size}, the rig expects "
                             f"{tuple(entry['size'])}. Re-export it at that size.")
        shutil.copyfile(src, os.path.join(SCENE_ASSETS, entry["file"]))
    if missing:
        raise SystemExit(f"No finished art for {len(missing)} assets "
                         f"({', '.join(sorted(missing)[:6])}...). Refusing to "
                         f"publish placeholders.")
    visuals.canvas().convert("RGBA").save(
        os.path.join(SCENE_ASSETS, "bg_canvas.png"))
    man["bg_canvas"] = {"file": "bg_canvas.png", "pivot": [WIDTH // 2, HEIGHT // 2],
                        "size": [WIDTH, HEIGHT]}
    with open(man_path, "w") as fh:
        json.dump(man, fh, indent=2, sort_keys=True)
    return SCENE_ASSETS


def render_scene_segment(spec, slot, out_path, assets, speech=()):
    """Render one scene to exactly `slot` seconds at the pipeline FPS.

    speech  (start, end) seconds, relative to the start of this segment, when
            the narrator is actually speaking. Piper gives no word timings, so
            a talking character's mouth moves through each measured sentence
            and closes in the pauses between them.
    """
    import scene as engine
    import scenes
    params = {k: v for k, v in spec.items() if k != "type"}
    if spec["type"] not in scenes.PUBLISHABLE:
        raise SystemExit(f"Scene {spec['type']!r} has no finished art. "
                         f"Publishable: {', '.join(sorted(scenes.PUBLISHABLE))}.")
    if spec["type"] == "compare_two":
        params.setdefault("bg", "bg_canvas")
    frames = max(int(round(slot * FPS)), 2)
    words = [{"word": "", "start": a, "end": b} for a, b in speech if b > a]
    sc = scenes.CATALOGUE[spec["type"]](words, frames / FPS, **params)
    sc["fps"] = FPS
    # The engine's own caption layer would print the words in a box; the
    # pipeline burns its own subtitles, so it goes.
    sc["layers"] = [l for l in sc["layers"]
                    if l.get("kind") != "caption" and l.get("id") != "caption"]
    engine.render_parallel(sc, assets, out_path, frames=frames, log=None)
    return out_path


def validate_item(item):
    """Fail before any narration is spent: every beat needs a visual."""
    import scenes
    for i, b in enumerate(item.get("beats") or []):
        if not (b.get("card") or b.get("scene")):
            raise SystemExit(f"Beat {i+1} has no card and no scene. Stock "
                             f"footage is gone; give it one or the other.")
        sc = b.get("scene")
        if sc and sc.get("type") not in scenes.PUBLISHABLE:
            raise SystemExit(f"Beat {i+1}: scene {sc.get('type')!r} has no "
                             f"finished art. Use one of "
                             f"{', '.join(sorted(scenes.PUBLISHABLE))}.")


def beat_slots(spans, duration):
    """Screen time for each beat: from its start to the NEXT beat's start.

    Slots used to be the beat's audio length alone, which left out the
    0.35s breath between beats. Over 9 beats the pictures ran 2.8s short of
    the audio, every visual led its narration by a growing margin, and
    -shortest cut the last 2.8s of the final sentence off the video.
    """
    # Cut on whole frames, placed cumulatively: truncating each slot to whole
    # frames on its own lost up to a frame per beat, and those losses add up
    # (0.16s short over 9 beats in the run-49 test).
    edges = [round(s * FPS) for s, _ in spans] + [round(duration * FPS)]
    return [(edges[i + 1] - edges[i]) / FPS for i in range(len(spans))]


def build_visual_plan(beats, spans, item, out_dir, duration, parts=None):
    """Every beat is a data card or a scene. Nothing is fetched."""
    slots = beat_slots(spans, duration)
    seg_starts = [round(s * FPS) / FPS for s, _ in spans]
    assets = None
    plan = []
    for i, ((_, beat), slot) in enumerate(zip(beats, slots)):
        seg = os.path.join(out_dir, f"beat_vis_{i:03d}.mp4")
        if beat.get("card"):
            frames = build_card_frames(beat["card"], slot)
            render_card_segment(frames, slot, seg)
            what = f"{beat['card']['type']} card"
        else:
            assets = assets or build_scene_library()
            # Sentence speech spans are relative to the beat's audio; the
            # segment starts on the nearest whole frame to that.
            shift = spans[i][0] - seg_starts[i]
            speech = [(a + shift, b + shift)
                      for a, b in ((parts or [{}] * len(beats))[i].get("sentences") or [])]
            render_scene_segment(beat["scene"], slot, seg, assets, speech)
            what = f"{beat['scene']['type']} scene"
        plan.append({"kind": "segment", "src": seg, "slot": slot})
        print(f"  beat {i+1}: {what} ({slot:.2f}s)")
    return plan


def assemble_video(plan, audio_path, subtitle_path, out_path, duration):
    """Concatenate the pre-rendered beat segments, burn subtitles, mix audio.

    Every segment is already exactly its slot long (cards and scenes are both
    rendered to a stated frame count), so no concat `duration` directives.
    """
    segments = []

    for entry in plan:
        # Cards and scenes arrive rendered at full size and already moving.
        segments.append(entry["src"])

    list_file = os.path.join(OUTPUT_DIR, "concat_list.txt")
    with open(list_file, "w") as f:
        for s in segments:
            f.write(f"file '{os.path.abspath(s)}'\n")

    vf_final = "null"
    if CAPTIONS and subtitle_path and os.path.exists(subtitle_path):
        esc = subtitle_path.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        vf_final = f"subtitles='{esc}'"

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stats",
           "-f", "concat", "-safe", "0", "-i", list_file,
           "-i", audio_path]

    gain = loudness_gain(audio_path)

    if MUSIC:
        # Procedurally generated bed: no third-party track, so no Content ID
        # claim and no licence to track. Deliberately sparse for this format.
        cmd += ["-f", "lavfi", "-i",
                f"sine=frequency=55:duration={duration:.2f},"
                f"aformat=channel_layouts=stereo"]
        # amix normalises by input count unless told not to, which costs exactly
        # 6 dB on a two-input mix. Left on, the finished video played ~13 dB
        # below everything else on YouTube, which does not raise quiet uploads.
        filter_a = (f"[1:a]volume={gain:.2f}dB[v];"
                    f"[2:a]volume={MUSIC_GAIN_DB + gain:.2f}dB,afade=t=in:d=3,"
                    f"afade=t=out:st={max(duration-4,0):.2f}:d=4[m];"
                    f"[v][m]amix=inputs=2:duration=first:normalize=0:"
                    f"dropout_transition=0[mx];"
                    f"[mx]alimiter=limit=0.891:level=false[a]")
        cmd += ["-filter_complex", filter_a, "-map", "0:v:0", "-map", "[a]"]
    else:
        filter_a = (f"[1:a]volume={gain:.2f}dB,"
                    f"alimiter=limit=0.891:level=false[a]")
        cmd += ["-filter_complex", filter_a, "-map", "0:v:0", "-map", "[a]"]

    cmd += ["-vf", vf_final,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k",
            "-t", f"{duration:.2f}", "-shortest",
            out_path]

    subprocess.run(cmd, check=True, timeout=3600)


LOUDNESS_TARGET = float(os.environ.get("LOUDNESS_TARGET", "-14"))


def loudness_gain(path, target=None):
    """dB of flat gain needed to bring `path` to the target integrated loudness.

    A flat gain, not loudnorm's dynamic mode and not a compressor. Both of those
    REDUCE loudness range, and loudness range is the thing this format is short
    of -- narration that never changes level is narration with no emphasis in
    it. Peaks are caught by a limiter at the very end instead.
    """
    target = LOUDNESS_TARGET if target is None else target
    try:
        out = subprocess.run(
            ["ffmpeg", "-v", "info", "-nostats", "-i", path,
             "-af", f"loudnorm=I={target}:TP=-1.5:print_format=json",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=900).stderr
        import json as _json
        m = _json.loads(re.search(r"\{[^{}]*input_i.*?\}", out, re.S).group(0))
        gain = target - float(m["input_i"])
    except Exception as exc:
        print(f"  (loudness measurement failed: {exc}; leaving level alone)")
        return 0.0
    gain = max(-12.0, min(18.0, gain))
    print(f"  narration measured {float(m['input_i']):.1f} LUFS "
          f"-> {gain:+.1f} dB to reach {target:.0f} LUFS")
    return gain


def make_thumbnail(title, out_path, spec=None):
    """Delegate to the thumbnail renderer; never fail the run over an image.

    A script can supply a "thumb" object in scripts_queue.json (kicker, number,
    up to three short lines, and an optional document object). Without one the
    renderer falls back to laying out the title, which is a safety net rather
    than a plan -- a title is a sentence and a thumbnail is not.
    """
    try:
        import thumbnail
        thumbnail.render(title, out_path, spec)
    except Exception as exc:
        print(f"  WARNING: thumbnail render failed ({exc}); "
              "falling back to a plain title card")
        img = Image.new("RGB", (1280, 720), (18, 26, 33))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 86)
        except Exception:
            font = ImageFont.load_default()
        draw.rectangle([0, 0, 24, 720], fill=(214, 58, 48))
        draw.multiline_text((80, 160), textwrap.fill(title.upper(), width=15),
                            font=font, fill=(245, 245, 245), spacing=18)
        img.save(out_path, quality=92)


# --------------------------------------------------------------------------- #
# upload
# --------------------------------------------------------------------------- #

def upload_to_youtube(video_path, thumb_path, title, description,
                      publish_at=None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    # .strip() matters: a trailing newline pasted into a GitHub secret makes
    # Google reject the credentials with a misleading "OAuth client not found".
    client_id = os.environ["YT_CLIENT_ID"].strip()
    client_secret = os.environ["YT_CLIENT_SECRET"].strip()
    refresh_token = os.environ["YT_REFRESH_TOKEN"].strip()

    print(f"  YT_CLIENT_ID     = {client_id}")
    print(f"  YT_CLIENT_SECRET = {len(client_secret)} chars")
    print(f"  YT_REFRESH_TOKEN = {len(refresh_token)} chars")
    if not client_id.endswith(".apps.googleusercontent.com"):
        raise SystemExit("YT_CLIENT_ID must end in .apps.googleusercontent.com")

    creds = Credentials(
        None, refresh_token=refresh_token,
        client_id=client_id, client_secret=client_secret,
        token_uri="https://oauth2.googleapis.com/token",
    )
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {"title": title[:100], "description": description[:4900],
                    "categoryId": "22"},
        "status": {"privacyStatus": YT_PRIVACY, "selfDeclaredMadeForKids": False},
    }
    if publish_at:
        # YouTube accepts publishAt only on a private video; at that time it
        # flips the video to public by itself.
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at
    response = yt.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True),
    ).execute()
    video_id = response["id"]

    # Custom thumbnails need a phone-verified channel. Never let this cosmetic
    # step fail the run and cause the script to be re-published next time.
    try:
        yt.thumbnails().set(videoId=video_id,
                            media_body=MediaFileUpload(thumb_path)).execute()
        print("  custom thumbnail set")
    except Exception as e:
        print(f"  WARNING: thumbnail rejected ({e.__class__.__name__}). "
              f"Verify the channel at youtube.com/verify. Video is live regardless.")
    return video_id


# --------------------------------------------------------------------------- #

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    item, queue = load_next_script()
    scheduled = YT_PRIVACY == "public" and bool(PUBLISH_DAYS)
    if scheduled:
        import datetime as dt
        slot = next_publish_slot(queue)
        now = dt.datetime.now(dt.timezone.utc)
        if slot is None or slot - now > dt.timedelta(days=PUBLISH_MAX_AHEAD_DAYS):
            print("Next release slot is already filled "
                  f"({slot_text(slot) if slot else 'none found'} is the next "
                  "free one). Nothing to upload on this run.")
            return
        print(f"Release slot for this video: {slot_text(slot)}")
    audio_path = os.path.join(OUTPUT_DIR,
                              "voice.wav" if TTS_PROVIDER == "piper" else "voice.mp3")
    video_path = os.path.join(OUTPUT_DIR, "final.mp4")
    thumb_path = os.path.join(OUTPUT_DIR, "thumb.jpg")
    subs_path = os.path.join(OUTPUT_DIR, "captions.ass")

    validate_item(item)
    beats = script_beats(item)
    full_text = " ".join(t for t, _ in beats)
    print(f"Producing: {item['title']}  ({len(beats)} beats, {len(full_text.split())} words)")

    parts = synthesise_beats(beats, OUTPUT_DIR)
    gap = BEAT_GAP_SECONDS
    if TTS_PROVIDER == "piper":
        gap = concat_wav([p["path"] for p in parts], audio_path, gap=gap)
    else:
        concat_audio([p["path"] for p in parts], audio_path, gap=gap)
    duration = media_duration(audio_path)
    print(f"  narration duration: {duration/60:.1f} min")

    # Beat spans come from MEASURED audio, not a word-count guess, so the
    # visual cuts land exactly where the narration moves on.
    spans, t0 = [], 0.0
    for p in parts:
        spans.append((t0, t0 + p["dur"]))
        t0 += p["dur"] + gap

    plan = build_visual_plan(beats, spans, item, OUTPUT_DIR, duration, parts)

    if CAPTIONS:
        import captions as cap

        # A beat may carry a "subtitle" that is burned INSTEAD of its narration.
        # Two reasons. First, the burned-in font (DejaVu) contains no Devanagari
        # glyphs AT ALL -- Hindi narration burned as captions renders as a row of
        # empty boxes, verified by rendering it. Second, English subtitles over
        # Hindi audio are readable to more of this audience than either alone.
        def even_spread(text, dur, offset=0.0):
            """Spread text evenly across a span. A translation has no word
            alignment to the audio, so within one sentence this is the best
            available; across sentences it is what made subtitles drift."""
            toks = text.split()
            step = dur / max(len(toks), 1)
            return [(w, offset + i * step, offset + (i + 1) * step)
                    for i, w in enumerate(toks)]

        cards, unrenderable = [], set()
        n_sync = n_quiet = 0
        for i, (p, (start, _)) in enumerate(zip(parts, spans)):
            beat = p["beat"]
            raw_sub = beat.get("subtitle") if isinstance(beat, dict) else None
            if beat.get("card") and not raw_sub:
                # No translation to show: burning the narration itself over a
                # card that already carries its words says the same thing
                # twice. Suppression now applies ONLY to these beats.
                n_quiet += 1
                continue
            sents = p.get("sentences")
            lines = subtitle_lines(beat, len(sents)) if sents else None
            if lines is not None:
                # Sentence-synced: English line k is held for exactly the
                # measured span of Hindi sentence k.
                words = []
                for line, (a, b) in zip(lines, sents):
                    if line:
                        words += even_spread(line, b - a, a)
                n_sync += 1
            elif raw_sub:
                if sents:
                    print(f"  !! SUBTITLE WARNING: beat {i+1} subtitle does not "
                          f"split into {len(sents)} sentences to match the "
                          f"Hindi; spread evenly, so it WILL drift. Write it as a "
                          f"list, one line per Hindi sentence.")
                sub = " ".join(raw_sub) if isinstance(raw_sub, list) else raw_sub
                words = even_spread(sub, p["dur"])
            else:
                words = cap.words_from_alignment(p["text"], p["align"])
                if not words:
                    words = even_spread(p["text"], p["dur"])
            unrenderable |= {c for w, _, _ in words for c in w if ord(c) > 0x24F}
            words = [(w, start + a, start + b) for w, a, b in words]
            cards.extend(cap.group_words(words))

        if unrenderable:
            print("  !! CAPTION WARNING: text contains characters DejaVu cannot "
                  "render; they will burn in as empty boxes: "
                  + "".join(sorted(unrenderable))[:40])
            print("     Add a per-beat \"subtitle\" in English, or install a "
                  "font with those glyphs and change captions.py.")

        # Subtitles are no longer suppressed over data cards when the beat has
        # a "subtitle". That rule was written when narration and cards were
        # both English, so a caption over a card repeated it. The subtitle is
        # now the translation of a Hindi voice; hiding it hid the only English
        # for 110 of 138 caption cards in run 48.
        cap.write_ass(cards, subs_path)
        print(f"  captions: {len(cards)} cards; {n_sync}/{len(parts)} beats "
              f"sentence-synced; {n_quiet} card beats left uncaptioned "
              f"(no subtitle)")

    assemble_video(plan, audio_path, subs_path, video_path, duration)
    print(f"  video assembled: {os.path.getsize(video_path)/1e6:.1f} MB")

    make_thumbnail(item["title"], thumb_path, item.get("thumb"))
    if os.environ.get("NO_UPLOAD") == "1":
        print("  NO_UPLOAD=1: built, not uploaded")
        return
    publish_at = None
    if scheduled:
        # Re-read the slot now the build is done: the lead time counts from
        # the upload, not from the start of the run.
        slot = next_publish_slot(queue)
        if slot is None:
            raise SystemExit("No release slot found in the next two weeks. "
                             "Check PUBLISH_DAYS and PUBLISH_TIME_IST.")
        publish_at = slot.strftime("%Y-%m-%dT%H:%M:%SZ")
    video_id = upload_to_youtube(video_path, thumb_path,
                                 item["title"], item.get("description", ""),
                                 publish_at=publish_at)
    if scheduled:
        mark_used(item, queue, video_id, publish_at)
        print(f"Scheduled: goes public {slot_text(slot)}")
    elif YT_PRIVACY == "public":
        mark_used(item, queue, video_id)
    else:
        print(f"  {YT_PRIVACY} run: script left in the queue for the real publish")
    print(f"Uploaded ({YT_PRIVACY}): https://youtu.be/{video_id}")


if __name__ == "__main__":
    main()
