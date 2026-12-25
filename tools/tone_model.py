#!/usr/bin/env python3
"""The weights behind How someone sounds (custom_components/lena/tone.json): learns them, and measures how well tone
can be heard (docs/development/Tone.md).

Only for whoever changes the voice model, what the app measures (HowSaid.kt) or the limits; nothing in CI or in Lena
runs it. It uses the environment and the folder of tools/voice_model.py, with scikit-learn added:

  pip install ai-edge-litert kaldi-native-fbank numpy scipy pyarrow soundfile scikit-learn
  python tools/tone_model.py make ~/voice-model       (learns the weights and writes tone.json; a few minutes)
  python tools/tone_model.py measure ~/voice-model    (how often she'd be right, with recordings she didn't learn from)
  python tools/tone_model.py reference                (tests/app/tone_check's numbers, after a change to manner())

It downloads recordings: CREMA-D (91 actors, six ways of saying the same sentences; Open Database License), which the
weights are learned from, and people reading calmly, which teaches them what differs between two days without meaning
anything and sets the limits: how often someone who sounds like themselves may be taken for upset. Those are LibriSpeech
(73 people, each on more than one day; CC BY 4.0) and VOiCES (100 people played in four real rooms, near and far, with
and without a TV or people talking; CC BY 4.0; 29 GB to download, shared with tools/voice_model.py). ESD and Expresso,
which only `measure` uses, are for research and not for commercial use: nothing that ships is learned from them.
"""

from collections import defaultdict
from collections.abc import Callable, Iterator
import hashlib
import io
import json
import multiprocessing
from pathlib import Path
import sys
from typing import Any
import urllib.request

import numpy as np
from voice_model import APP_COPY, NOISES, RATE, REPO, recordings, speech, voiceprint

WEIGHTS = REPO / "custom_components/lena/tone.json"
REFERENCE = REPO / "tests/app/tone_check/reference.txt"
MODEL = APP_COPY.stem  # SpeakerModel.NAME: these weights only fit its voiceprints
FILES = "https://huggingface.co/datasets/{}/resolve/main/{}"
SPEECH = FILES.format("openslr/librispeech_asr", "all/test.{}/0000.parquet")
CREMA = [FILES.format("AbstractTTS/CREMA-D", f"data/train-0000{n}-of-00002.parquet") for n in range(2)]
ESD = [FILES.format("AbstractTTS/ESD_english", f"data/train-0000{n}-of-00003.parquet") for n in range(3)]
EXPRESSO = [FILES.format("ylacombe/expresso", f"read/train-{n:05}-of-00012.parquet") for n in range(12)]

# The feelings she's told of, and which of CREMA-D's each stands for. Calm is the rest.
FEELINGS = {"low": ["SAD"], "upset": ["ANG", "FEA"], "happy": ["HAP"]}
CALM = ["NEU", "DIS", "DAY"]  # DAY is LibriSpeech and VOiCES: the same calm person on another day
FALSE_ALARMS = 0.01  # how often calm speech may be taken for each of them
# tone.py's whispered(): where in the numbers it looks, and from where on it's a whisper.
VOICED, SYLLABLES, UNEVEN, BRIGHT = -7, -5, -4, -3
BREATH, WHISPER_BRIGHT, WHISPER_SYLLABLES, WHISPER_UNEVEN = 0.07, 2.0, 2.5, 4.0
USUAL_TURNS = 6  # tone.py's READY: how many turns someone's usual voice is learned from here
CLOSE = 1.0  # tone.py's CLOSE: upset and happy this near each other are only "stirred"

# ---- What the app measures (HowSaid.kt) ----------------------------------------------------------

HALF = 8000  # pitch is looked for at half the rate
WIDTH, HOP = 320, 80  # 40 ms every 10 ms
SHORTEST, LONGEST = 16, 133  # periods from 500 down to 60 Hz
FFT = 512


def percentile(values: np.ndarray, q: int) -> float:
    """The value q% of the way up, without anything in between."""
    return float(np.sort(values)[(len(values) - 1) * q // 100])


def manner(said: np.ndarray) -> list[float | None] | None:
    """How something was said, from only the speech in it (voice_model.speech): nine numbers, None for one that can't
    be told (a whisper has no pitch), or None for less than about a quarter of a second.
    """
    sound = said.astype(np.float64)
    half = (sound[: len(sound) // 2 * 2 : 2] + sound[1 : len(sound) // 2 * 2 : 2]) / 2
    count = (len(half) - WIDTH - LONGEST) // HOP
    if count < 20:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(half, WIDTH + LONGEST)[::HOP][:count]
    frames = frames - frames.mean(axis=1, keepdims=True)
    # How alike each moment is to itself one period later: the period where it's most alike is the pitch.
    first = frames[:, :WIDTH]
    energy = (first**2).sum(axis=1)
    running = np.concatenate([np.zeros((count, 1)), np.cumsum(frames**2, axis=1)], axis=1)
    periods = np.arange(SHORTEST, LONGEST + 1)
    size = 1024
    spectrum = np.conj(np.fft.rfft(first, size)) * np.fft.rfft(frames, size)
    together = np.fft.irfft(spectrum, size)[:, periods]
    alike = together / np.sqrt(energy[:, None] * (running[:, periods + WIDTH] - running[:, periods]) + 1)
    best = (alike - 0.0008 * (periods - SHORTEST)).argmax(axis=1)  # of two alike, the shorter: not an octave down
    clear = alike[np.arange(count), best]
    loud = np.sqrt(energy / WIDTH)
    voiced = (clear > 0.6) & (loud > 0.1 * percentile(loud, 95))
    pitch = 12 * np.log2(HALF / periods[best] / 100)  # semitones above 100 Hz
    sings = voiced.sum() >= 10

    level = 20 * np.log10(loud + 1)
    smooth = np.array([level[max(0, i - 2) : i + 3].mean() for i in range(count)])
    beats = 0
    for i in range(count):
        before, after = smooth[max(0, i - 6) : i], smooth[i + 1 : i + 7]
        top = (before < smooth[i]).all() and (after <= smooth[i]).all()
        beats += bool(top and smooth[i] - smooth[max(0, i - 12) : i + 13].min() > 4 and smooth[i] > smooth.max() - 25)

    blocks = sound[: len(sound) // FFT * FFT].reshape(-1, FFT)
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(FFT) / (FFT - 1))
    power = np.abs(np.fft.rfft(blocks * window, axis=1)[:, : FFT // 2]) ** 2
    total = power.sum(axis=1)
    average = power[total >= percentile(total, 30)].mean(axis=0)

    def band(low: int, high: int) -> float:
        """How loud it is between two pitches (Hz), in decibels."""
        bins = np.arange(FFT // 2) * RATE / FFT
        return float(10 * np.log10(average[(bins >= low) & (bins < high)].sum() + 1))

    return [
        percentile(pitch[voiced], 50) if sings else None,
        percentile(pitch[voiced], 90) - percentile(pitch[voiced], 10) if sings else None,
        float(voiced.mean()),
        float(clear[voiced].mean()) if sings else None,
        beats * RATE / len(sound),
        float(level.std()),
        band(300, 1000) - band(1000, 3000),
        band(80, 1000) - band(3000, 6000),
        percentile(level, 90) - percentile(level, 20),
    ]


# ---- Recordings ---------------------------------------------------------------------------------

Heard = tuple[str, str, bool, np.ndarray]  # who, how, from afar, and the voiceprint's numbers + 9


def download(url: str, to: Path) -> Path:
    """The file at url, downloaded once."""
    if not to.exists():
        print(f"Downloading {url}")
        urllib.request.urlretrieve(url, to)  # noqa: S310 (https, and written above)
    return to


def heard_by(sound: np.ndarray, rng: np.random.Generator, far: bool) -> np.ndarray:
    """The sound as a tablet's microphone would get it: with echo, noise and a narrower range; close by in a quiet
    room, or from across a lively one. Real rooms are harder than these (VOiCES has those, but nobody with a feeling).
    """
    from scipy.signal import butter, fftconvolve, sosfilt

    echo = rng.uniform(0.3, 0.7) if far else rng.uniform(0.15, 0.3)
    t = np.arange(int(echo * RATE)) / RATE
    walls = rng.normal(size=len(t)) * 10 ** (-3 * t / echo) * (0.03 if far else 0.015)
    walls[0] = 1
    out = fftconvolve(sound.astype(float), walls)[: len(sound)]
    band = [rng.uniform(80, 250), rng.uniform(5000, 7500)]
    out = sosfilt(butter(2, band, "band", fs=RATE, output="sos"), out)
    rumble = np.cumsum(rng.normal(size=len(out) + 400))
    noise = (rumble - np.convolve(rumble, np.ones(400) / 400, "same"))[200 : 200 + len(out)]
    noise += rng.normal(size=len(out)) * noise.std() * 0.3
    quieter = rng.uniform(8, 20) if far else rng.uniform(20, 30)  # decibels
    out += noise / noise.std() * np.sqrt((out**2).mean()) * 10 ** (-quieter / 20)
    return np.clip(out / np.abs(out).max() * 9000, -32768, 32767).astype(np.int16)


def in_a_room(file: Path) -> list[Heard]:
    """What she'd have to go on for two questions cut from one of VOiCES' readings, as a real room's microphone got it."""
    import soundfile

    # Lab41-SRI-VOiCES-rm1-none-sp0032-ch004137-sg0014-mc01-stu-clo-dg080.wav
    _, noise, person, chapter, part, *_, place, _ = file.stem.split("-")[3:]
    sound, _ = soundfile.read(file, dtype="int16")
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(file.name.encode()).digest()[:4]))
    found = []
    for _ in range(2):
        size = min(len(sound), int(rng.uniform(1.5, 4) * RATE))
        start = rng.integers(0, len(sound) - size + 1)
        question = sound[start : start + size]
        voice, _ = voiceprint(question)
        how_said = manner(speech(question))
        if voice is not None and how_said is not None:
            numbers = [np.nan if n is None else n for n in how_said]
            how = f"{'near' if place == 'clo' else 'far'}, {NOISES[noise]}"
            found.append((f"{person}-{chapter}{part}", how, place != "clo", np.concatenate([voice, numbers])))
    return found


def listen(job: tuple[str, str, bytes, int, bool]) -> list[Heard]:
    """What she'd have to go on for one recording, close by in a quiet room and from across a lively one."""
    from scipy.signal import resample_poly
    import soundfile

    who, how, recording, seed, cut = job
    rng = np.random.default_rng(seed)
    sound, rate = soundfile.read(io.BytesIO(recording), dtype="float32")
    if sound.ndim > 1:
        sound = sound.mean(axis=1)
    if rate != RATE:
        shared = np.gcd(rate, RATE)
        sound = resample_poly(sound, RATE // shared, rate // shared)
    if cut:  # a question's length out of a long reading
        size = min(len(sound), int(rng.uniform(1.5, 4) * RATE))
        start = rng.integers(0, len(sound) - size + 1)
        sound = sound[start : start + size]
    if np.abs(sound).max() < 0.002:
        return []
    quiet = np.zeros(int(0.3 * RATE))
    sound = np.concatenate([quiet, sound * 32767, quiet])
    found = []
    for far in (False, True):
        heard = heard_by(sound, rng, far)
        voice, _ = voiceprint(heard)
        how_said = manner(speech(heard))
        if voice is None or how_said is None:
            return []
        numbers = [np.nan if n is None else n for n in how_said]
        found.append((who, how, far, np.concatenate([voice, numbers])))
    return found


def rows(folder: Path, urls: list[str], prefix: str) -> Iterator[dict[str, Any]]:
    """Every row of some parquet files, downloaded once."""
    import pyarrow.parquet as parquet

    for n, url in enumerate(urls):
        for batch in parquet.ParquetFile(download(url, folder / f"{prefix}-{n}.parquet")).iter_batches(200):
            yield from batch.to_pylist()


def heard(name: str, folder: Path) -> list[Heard]:
    """Everything of one set of recordings as she'd hear it; kept in [folder], since it takes a few minutes."""
    kept = folder / f"tone-{name}.npz"
    if not kept.exists():
        kinds: dict[str, Callable[[], Iterator[tuple[str, str, bytes, bool]]]] = {
            "crema": lambda: (
                (r["file"][:4], r["file"].split("_")[2], r["audio"]["bytes"], False)
                for r in rows(folder, CREMA, "crema")
            ),
            "calm": lambda: (
                (f"{r['speaker_id']}-{r['chapter_id']}", "calm", r["audio"]["bytes"], True)
                for part in ("clean", "other")
                for r in rows(folder, [SPEECH.format(part)], f"calm-{part}")
            ),
            "esd": lambda: (
                (r["file"][:4], r["emotion"], r["audio"]["bytes"], False)
                for n, r in enumerate(rows(folder, ESD, "esd"))
                if n % 10 == 0
            ),
            "expresso": lambda: (
                (r["speaker_id"], r["style"], r["audio"]["bytes"], False)
                for n, r in enumerate(rows(folder, EXPRESSO, "expresso"))
                if n % 4 == 0
            ),
        }
        with multiprocessing.Pool() as pool:
            if name == "rooms":
                files = sorted(f for f in recordings(folder).rglob("*.wav") if f.stem.split("-")[-2] in ("clo", "far"))
                found = [one for some in pool.imap(in_a_room, files, 8) for one in some]
            else:
                jobs = ((who, how, sound, seed, cut) for seed, (who, how, sound, cut) in enumerate(kinds[name]()))
                found = [one for some in pool.imap(listen, jobs, 8) for one in some]
        who, how, far, numbers = zip(*found, strict=True)
        np.savez(kept, who=who, how=how, far=far, numbers=np.array(numbers, "f4"))
    data = np.load(kept)
    return list(zip(data["who"], data["how"], data["far"], data["numbers"], strict=True))


# ---- Learning -----------------------------------------------------------------------------------


def unlike_usual(found: list[Heard], calm: str, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """How each recording differs from how that person usually sounds, as tone.py works it out: from a few calm ones,
    near and far mixed, which are left out. Returns who, how, and the differences.
    """
    who, how = np.array([f[0] for f in found]), np.array([f[1] for f in found])
    numbers = np.stack([f[3] for f in found]).astype(float)
    rng = np.random.default_rng(seed)
    differences, taught = np.zeros_like(numbers), np.zeros(len(found), bool)
    for person in np.unique(who):
        theirs = who == person
        some = rng.permutation(np.flatnonzero(theirs & (how == calm)))[:USUAL_TURNS]
        taught[some] = True
        with np.errstate(all="ignore"):
            usual = np.nanmean(numbers[some], axis=0)
        differences[theirs] = np.nan_to_num(numbers[theirs] - usual)  # what can't be told is as usual
    return who[~taught], how[~taught], differences[~taught]


def another_day(found: list[Heard]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """People reading calmly, against their usual voice from another reading: what's different then is no feeling.
    Returns which reading, where it was heard, and the differences.
    """
    readings = defaultdict(list)
    for reading, where, _, numbers in found:
        readings[str(reading)].append((str(where), numbers.astype(float)))
    rng = np.random.default_rng(1)
    which, places, out = [], [], []
    for reading, numbers in readings.items():
        person = reading.split("-")[0]
        others = [
            n for name, some in readings.items() if name != reading and name.split("-")[0] == person for _, n in some
        ]
        if len(others) >= USUAL_TURNS:
            usual = np.nanmean([others[i] for i in rng.permutation(len(others))[:USUAL_TURNS]], axis=0)
            out += [np.nan_to_num(n - usual) for _, n in numbers]
            places += [where for where, _ in numbers]
            which += [reading] * len(numbers)
    return np.array(which), np.array(places), np.stack(out)


Learned = tuple[list[str], np.ndarray, np.ndarray]  # the ways of saying something, their weights, where each starts
Days = tuple[np.ndarray, np.ndarray, np.ndarray]  # another_day()'s


def other_days(folder: Path) -> Days:
    """All the calm people, those in real rooms included."""
    every = [another_day(heard(name, folder)) for name in ("calm", "rooms")]
    which, where, differences = (np.concatenate(parts) for parts in zip(*every, strict=True))
    return which, where, differences


def learn(how: np.ndarray, differences: np.ndarray, days: np.ndarray) -> Learned:
    """The weights that tell the ways of saying something apart, and all of them from just another day."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    differences = np.concatenate([differences, days])
    how = np.concatenate([how, np.full(len(days), "DAY")])
    scale = StandardScaler().fit(differences)
    model = LogisticRegression(C=0.003, max_iter=1000, class_weight="balanced").fit(scale.transform(differences), how)
    weights = model.coef_ / scale.scale_
    return [str(c) for c in model.classes_], weights, model.intercept_ - weights @ scale.mean_


def scores(learned: Learned, differences: np.ndarray) -> np.ndarray:
    """How much more each feeling explains the differences than being calm does (a logarithm), as tone.py does."""
    ways, weights, starts = learned
    each = differences @ weights.T + starts

    def together(some: list[str]) -> np.ndarray:
        return np.logaddexp.reduce(each[:, [ways.index(w) for w in some]], axis=1)

    return np.stack([together(some) for some in FEELINGS.values()], axis=1) - together(CALM)[:, None]


def averaged(groups: np.ndarray, differences: np.ndarray, turns: int, seed: int = 2) -> np.ndarray:
    """Each recording averaged with others of its group: a conversation of a few turns."""
    rng, out = np.random.default_rng(seed), differences.copy()
    for group in np.unique(groups):
        some = np.flatnonzero(groups == group)
        for i in some:
            out[i] = (differences[i] + differences[rng.choice(some, turns - 1)].sum(axis=0)) / turns
    return out


def halves(calm: Days) -> list[np.ndarray]:
    """The calm readers in two halves, so she's never measured on someone she learned from."""
    people = np.array([reading.split("-")[0] for reading in calm[0]])
    first = np.isin(people, np.unique(people)[::2])
    return [first, ~first]


def limits(how: np.ndarray, differences: np.ndarray, calm: Days) -> list[list[float]]:
    """How high each feeling has to score after one, two and three turns, for FALSE_ALARMS."""
    found = []
    for half in halves(calm):
        learned = learn(how, differences, calm[2][half])
        others = calm[0][~half], calm[2][~half]
        found.append([np.quantile(scores(learned, averaged(*others, n)), 1 - FALSE_ALARMS, axis=0) for n in (1, 2, 3)])
    return [[round(float(x), 2) for x in after] for after in np.mean(found, axis=0)]


def make(folder: Path) -> None:
    """Learns the weights and writes tone.json."""
    who, how, differences = unlike_usual(heard("crema", folder), "NEU")
    calm = other_days(folder)
    ways, weights, starts = learn(how, differences, calm[2])
    found = {
        "about": "How someone sounds, against how they usually do. Made by tools/tone_model.py from CREMA-D "
        "(https://github.com/CheyneyComputerScience/CREMA-D, Open Database License), LibriSpeech "
        "(https://www.openslr.org/12, CC BY 4.0) and VOiCES (https://iqtlabs.github.io/voices, CC BY 4.0).",
        "model": MODEL,
        "calm": CALM,
        "feelings": FEELINGS,
        "limits": limits(how, differences, calm),
        "weights": {way: [float(f"{x:.4g}") for x in (*weights[i], starts[i])] for i, way in enumerate(ways)},
    }
    lines = [f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in found.items() if key != "weights"]
    each = [f"    {json.dumps(way)}: {json.dumps(numbers)}" for way, numbers in found["weights"].items()]
    WEIGHTS.write_text("{\n" + ",\n".join(lines) + ',\n  "weights": {\n' + ",\n".join(each) + "\n  }\n}\n")
    print(f"{WEIGHTS}: learned from {len(how)} recordings of {len(set(who))} people; limits {found['limits']}")


# ---- Measuring ----------------------------------------------------------------------------------


def readings_of(found: np.ndarray, high: list[float]) -> np.ndarray:
    """What she'd be told for each row of scores, as tone.py decides."""
    over = found - np.array(high)
    names = np.array([*FEELINGS])
    out = np.where(over.max(axis=1) > 0, names[over.argmax(axis=1)], "nothing")
    near = np.abs(found[:, 1] - found[:, 2]) < CLOSE
    return np.where(near & np.isin(out, ["upset", "happy"]), "stirred", out)


def show(title: str, how: np.ndarray, told: np.ndarray) -> None:
    """One table: what was said how, and what she'd be told."""
    kinds = ["nothing", *FEELINGS, "stirred"]
    print(f"\n{title}\n{'':14}{'':>8}" + "".join(f"{k:>10}" for k in kinds))
    for way in np.unique(how):
        mine = told[how == way]
        print(f"{way:14}{len(mine):8}" + "".join(f"{np.mean(mine == k):10.1%}" for k in kinds))


def measure(folder: Path) -> None:
    """Prints how often she'd be right, with people the weights weren't learned from."""
    from sklearn.model_selection import GroupKFold

    calm = other_days(folder)
    who, how, differences = unlike_usual(heard("crema", folder), "NEU")
    learned = learn(how, differences, calm[2])
    high = limits(how, differences, calm)
    for turns in (1, 3):
        parts = np.zeros((len(how), len(FEELINGS)))
        together = differences if turns == 1 else averaged(np.char.add(who, how), differences, turns)
        for train, test in GroupKFold(5).split(differences, how, who):
            parts[test] = scores(learn(how[train], differences[train], calm[2]), together[test])
        after = f"after {turns} turn{'s' if turns > 1 else ''}"
        show(f"CREMA-D, actors it didn't learn from, {after}", how, readings_of(parts, high[turns - 1]))
        same = calm[2] if turns == 1 else averaged(calm[0], calm[2], turns, seed=3)
        parts = np.zeros((len(same), len(FEELINGS)))
        for half in halves(calm):
            parts[~half] = scores(learn(how, differences, calm[2][half]), same[~half])
        show(
            f"Calm readers it didn't learn from, on another day, {after}",
            calm[1],
            readings_of(parts, high[turns - 1]),
        )
        for name, usual in (("esd", "Neutral"), ("expresso", "default")):
            people, ways, other = unlike_usual(heard(name, folder), usual)
            if turns > 1:
                other = averaged(np.char.add(people, ways), other, turns)
            show(
                f"{name}, none of it learned from, {after}", ways, readings_of(scores(learned, other), high[turns - 1])
            )
    print("\nTaken for a whisper:")
    for name in ("calm", "rooms", "crema", "esd", "expresso"):
        found = heard(name, folder)
        ways, numbers = np.array([f[1] for f in found]), np.stack([f[3] for f in found])
        whispers = (
            (numbers[:, VOICED] < BREATH)
            & (numbers[:, BRIGHT] < WHISPER_BRIGHT)
            & (numbers[:, SYLLABLES] >= WHISPER_SYLLABLES)
            & (numbers[:, UNEVEN] >= WHISPER_UNEVEN)
        )
        print("  " + name, {str(w): f"{np.mean(whispers[ways == w]):.1%}" for w in np.unique(ways)})


def reference() -> None:
    """Writes a short made-up sound and its nine numbers, for tests/app/tone_check."""
    rng = np.random.default_rng(1)
    t = np.arange(int(1.2 * RATE)) / RATE
    # A gliding, buzzing sound that swells four times a second, with some noise: something like a voice.
    pitch = np.cumsum(150 + 50 * np.sin(2 * np.pi * 0.9 * t)) / RATE
    swell = 0.15 + np.abs(np.sin(2 * np.pi * 2 * t))
    sound = sum(np.sin(2 * np.pi * pitch * n) / n for n in range(1, 30)) * 3000 * swell + rng.normal(0, 60, len(t))
    voice = np.clip(sound, -32768, 32767).astype(np.int16)
    breath = np.clip(rng.normal(0, 900, len(t)) * swell, -32768, 32767).astype(np.int16)  # a whisper: no pitch
    lines = []
    for one in (voice, breath):
        numbers = manner(one)
        assert numbers is not None  # noqa: S101 (a second of sound is plenty)
        lines += [" ".join(map(str, one)), " ".join("none" if n is None else f"{n:.5f}" for n in numbers)]
        print(lines[-1])
    REFERENCE.parent.mkdir(exist_ok=True)
    REFERENCE.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["reference"]:
        reference()
    elif len(sys.argv) == 3 and sys.argv[1] in ("make", "measure"):
        where = Path(sys.argv[2]).expanduser()
        where.mkdir(parents=True, exist_ok=True)
        {"make": make, "measure": measure}[sys.argv[1]](where)
    else:
        sys.exit(__doc__)
