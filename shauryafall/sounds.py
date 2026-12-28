"""Sound for video edits: repairing the recorded sound, and music and effects made from nothing, so nobody else owns them.
Sound files the user already has are used when they fit."""
import re
from fractions import Fraction
from pathlib import Path

import numpy as np

RATE = 48000
LATE = 1200                    # samples by which the noise filter holds the sound back
AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg")
MOODS = {        # beats a minute, chords (semitones from A), drums, brightness
    "calm": (76, ((0, 3, 7), (-4, 0, 3), (3, 7, 10), (-2, 2, 5)), 0.0, 0.35),
    "upbeat": (118, ((3, 7, 10), (-2, 2, 5), (0, 3, 7), (-4, 0, 3)), 0.9, 0.7),
    "tense": (92, ((0, 3, 7), (0, 3, 8), (-2, 3, 7), (-1, 2, 5)), 0.6, 0.45),
    "dreamy": (84, ((-4, 0, 3, 7), (3, 7, 10, 14), (-2, 2, 5, 9), (0, 3, 7, 10)), 0.25, 0.5),
}
EFFECTS = ("whoosh", "hit", "pop", "riser")
_MEANS = {"whoosh": r"whoosh|swoosh|swish", "hit": r"\bhit\b|impact|boom", "pop": r"\bpop\b|click", "riser": r"riser|rise\b|build ?up"}


def clean(path, target, stopped):
    """Less rumble and hiss, and an even loudness. Written to a file, piece by piece, however long it is."""
    import av
    with av.open(str(path)) as c, av.open(str(target), "w", format="wav") as out:
        shape = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
        g = av.filter.Graph()
        src = last = g.add_abuffer(sample_rate=RATE, format="fltp", layout="stereo", time_base=Fraction(1, RATE))
        for name, options in (("highpass", {"f": "80"}), ("highpass", {"f": "80"}), ("afftdn", {"nr": "20", "nf": "-35"}),
                              ("atrim", {"start_sample": LATE}), ("dynaudnorm", {"f": "500", "g": "31", "p": "0.85", "m": "3"}),
                              ("aformat", {"sample_fmts": "s16", "channel_layouts": "stereo", "sample_rates": str(RATE)}), ("abuffersink", {})):
            node = g.add(name, **options)
            last.link_to(node)
            last = node
        g.configure()
        o = out.add_stream("pcm_s16le", rate=RATE, layout="stereo")
        at, made = 0, 0

        def take():
            nonlocal made
            while True:
                try:
                    f = last.pull()
                except (av.BlockingIOError, av.EOFError):
                    return
                f.pts, f.time_base = made, Fraction(1, RATE)
                made += f.samples
                out.mux(o.encode(f))

        def give(f):
            nonlocal at
            f.pts, f.time_base = at, Fraction(1, RATE)
            at += f.samples
            src.push(f)
            take()
        first = True
        for frame in c.decode(audio=0):
            if stopped.is_set():
                return None
            if first and frame.time and frame.time > 0.001:        # sound that begins later stays later
                quiet = av.AudioFrame.from_ndarray(np.zeros((2, int(frame.time * RATE)), "float32"), format="fltp", layout="stereo")
                quiet.sample_rate = RATE
                give(quiet)
            first = False
            for f in shape.resample(frame):
                give(f)
        for f in shape.resample(None):
            give(f)
        tail = av.AudioFrame.from_ndarray(np.zeros((2, LATE), "float32"), format="fltp", layout="stereo")
        tail.sample_rate = RATE
        give(tail)
        src.push(None)
        take()
        out.mux(o.encode(None))
    return target


def _low(x, k):
    """A soft low-pass: the mean over k samples."""
    s = np.cumsum(np.pad(x, (k, 0)))
    return ((s[k:] - s[:-k]) / k)[:len(x)]


def _add(out, at, x, pan=0.5):
    n = min(len(x), out.shape[1] - at)
    if n > 0:
        out[0, at:at + n] += x[:n] * (1 - pan)
        out[1, at:at + n] += x[:n] * pan


def music(mood, seconds):
    """Background music in that mood: soft chords, a bass, a plucked line and, for livelier moods, drums."""
    beat_min, chords, drums, bright = MOODS[mood]
    beat = 60 / beat_min
    bar = beat * 4
    whole = int(round(bar * len(chords) * 2 * RATE))
    out = np.zeros((2, whole + 2 * RATE), "float32")
    rng = np.random.default_rng(7)

    def tone(semi, long, attack, fall, parts):
        t = np.arange(int(long * RATE)) / RATE
        f = 220 * 2 ** (semi / 12)
        x = sum(a * np.sin(2 * np.pi * f * k * t + k) for k, a in parts)
        return (x * np.minimum(1, t / attack) * np.exp(-t / fall) * np.minimum(1, (long - t) / 0.05)).astype("float32")
    for b in range(len(chords) * 2):
        chord, at = chords[b % len(chords)], b * bar
        for i, s in enumerate(chord):
            for detune in (-0.06, 0.06):
                _add(out, int(at * RATE), 0.07 * tone(s + detune, bar + 0.8, 0.5, 6, ((1, 1), (2, 0.35 * bright), (3, 0.15 * bright))), 0.3 + 0.2 * i)
        _add(out, int(at * RATE), 0.2 * tone(chord[0] - 24, bar, 0.03, 2.5, ((1, 1), (2, 0.4), (3, 0.15))))
        for k in range(8):
            if mood == "calm" and k % 2 or rng.random() < 0.2:
                continue
            _add(out, int((at + k * beat / 2) * RATE), 0.09 * tone(chord[(k * 2 + b) % len(chord)] + 12, 0.9, 0.004, 0.28, ((1, 1), (2, 0.5 * bright), (4, 0.2 * bright))), 0.35 + 0.3 * (k % 2))
        if drums:
            t = np.arange(int(0.32 * RATE)) / RATE
            kick = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 28)))) * np.exp(-t * 11)
            noise = rng.normal(0, 1, len(t))
            hat, clap = (noise - _low(noise, 5)) * np.exp(-t * 60), _low(noise, 6) * np.exp(-t * 22)
            for k in range(4):
                if mood != "dreamy" or k % 2 == 0:
                    _add(out, int((at + k * beat) * RATE), 0.42 * drums * kick)
                _add(out, int((at + (k + 0.5) * beat) * RATE), 0.07 * drums * hat, 0.6)
                if k % 2:
                    _add(out, int((at + k * beat) * RATE), 0.18 * drums * clap, 0.45)
    out[:, :2 * RATE] += out[:, whole:]                # what rings on at the end belongs to the start of the next round
    loop = out[:, :whole] / (np.abs(out[:, :whole]).max() + 1e-6) * 0.8
    return fitted(loop, int(seconds * RATE))


def fitted(sound, n):
    """Repeated or cut to n samples, with a soft start and end."""
    out = np.tile(sound, (1, -(-n // sound.shape[1])))[:, :n].copy()
    a, b = min(n // 4, RATE // 2), min(n // 3, int(1.5 * RATE))
    if a and b:
        out[:, :a] *= np.linspace(0, 1, a, dtype="float32")
        out[:, -b:] *= np.linspace(1, 0, b, dtype="float32")
    return out


def effect(kind):
    """(sound, how many samples before the cut it starts)."""
    rng = np.random.default_rng(3)
    long = {"whoosh": 0.6, "hit": 0.9, "pop": 0.12, "riser": 1.6}[kind]
    t = np.arange(int(long * RATE)) / RATE
    noise, u = rng.normal(0, 1, len(t)), t / long
    if kind == "whoosh":
        x, lead = (_low(noise, 12) * u + _low(noise, 60) * 2 * (1 - u)) * np.sin(np.pi * u) ** 2, 0.3
    elif kind == "hit":
        x, lead = np.sin(2 * np.pi * (42 * t + 6 * (1 - np.exp(-t * 20)))) * np.exp(-t * 5) + 0.4 * _low(noise, 8) * np.exp(-t * 30), 0
    elif kind == "pop":
        x, lead = np.sin(2 * np.pi * (420 * t + 1500 * t ** 2)) * np.exp(-t * 45), 0
    else:
        x, lead = (_low(noise, 10) + 0.4 * np.sin(2 * np.pi * (180 * t + 160 * t ** 2))) * u ** 2, long
    edge = np.minimum(1, np.minimum(t, long - t) / 0.004)
    x = (x * edge / (np.abs(x).max() + 1e-6) * 0.8).astype("float32")
    pan = np.linspace(0.25, 0.75, len(x), dtype="float32") if kind == "whoosh" else np.full(len(x), 0.5, "float32")
    return np.stack([x * (1 - pan), x * pan]) * 1.4, int(lead * RATE)


def load(path, longest):
    """A sound file as 48 kHz stereo, at most that many seconds."""
    import av
    shape, got, have = av.AudioResampler(format="fltp", layout="stereo", rate=RATE), [], 0
    with av.open(str(path)) as c:
        for frame in c.decode(audio=0):
            for f in shape.resample(frame):
                got.append(f.to_ndarray())
                have += f.samples
            if have > longest * RATE:
                break
    x = np.concatenate(got, axis=1)[:, :int(longest * RATE)]
    return x / (np.abs(x).max() + 1e-6) * 0.8


def library():
    """Sound files in the user's usual folders. Only looked at by name."""
    home, found = Path.home(), []
    for root in ("Music", "Downloads", "Videos", "Desktop", "Documents", "OneDrive/Desktop", "OneDrive/Documents", "OneDrive/Music"):
        for depth in ("*", "*/*", "*/*/*"):
            try:
                for i, p in enumerate((home / root).glob(depth)):
                    if p.suffix.lower() in AUDIO:
                        found.append(p)
                    if i > 5000 or len(found) > 2000:
                        break
            except OSError:
                continue
    return list(dict.fromkeys(found))


def named(files, request):
    """The user's own song, only when the request says its name."""
    said = " ".join(re.findall(r"\w+", request.lower()))
    for p in files:
        name = " ".join(re.findall(r"\w+", p.stem.lower()))
        if len(name) >= 5 and re.search(rf"\b{re.escape(name)}\b", said):
            return p
    return None


def own_effect(files, kind):
    """The user's own effect of that kind, when a small file is named so."""
    return next((p for p in files if re.search(_MEANS[kind], p.stem.replace("_", " ").replace("-", " "), re.I) and p.stat().st_size < 3_000_000), None)


def mix(voice, tune, hits, n):
    """Speech in front: the music steps back while somebody talks. hits: (sample, sound)."""
    out = np.zeros((2, n), "float32")
    if voice is not None:
        out[:, :voice.shape[1]] += voice[:, :n]
    if tune is not None:
        tune = tune[:, :n]
        if voice is None:
            out[:, :tune.shape[1]] += tune * 0.7
        else:
            step = 2400                                # 50 ms
            loud = np.array([np.abs(voice[:, i:i + step]).max() if i < voice.shape[1] else 0 for i in range(0, n + step, step)])
            talk = np.convolve(np.minimum(1, loud / 0.06), np.ones(9) / 9, "same")
            level = np.interp(np.arange(tune.shape[1]), np.arange(len(talk)) * step, 0.45 - 0.31 * talk).astype("float32")
            out[:, :tune.shape[1]] += tune * level
    for at, x in hits:
        x = x[:, max(0, -at):]
        at = max(0, at)
        k = min(x.shape[1], n - at)
        if k > 0:
            out[:, at:at + k] += x[:, :k] * 0.5
    top = np.abs(out).max() if n else 0
    return out / top * 0.97 if top > 0.97 else out


def save(path, sound):
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(sound, -1, 1).T * 32767).astype("<i2").tobytes())
