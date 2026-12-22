#!/usr/bin/env python3
"""The voice model behind Who's talking: makes the app's copy of it, and measures how well it tells people apart,
which is where the limits in custom_components/lena/speaker.py come from (docs/development/Voices.md).

Only for whoever changes the model or those limits; nothing in CI or in Lena runs it. It downloads the model
(25 MB) and two sets of people reading aloud (LibriSpeech's test sets, 680 MB) from Hugging Face, into a folder you
choose, and uses its own environment:

  python3 -m venv voices && . voices/bin/activate
  pip install ai-edge-litert ai-edge-quantizer kaldi-native-fbank numpy scipy pyarrow soundfile
  python tools/voice_model.py make ~/voice-model       (writes the app's copy, with 8-bit weights)
  python tools/voice_model.py measure ~/voice-model    (a minute or two on four cores)
"""

from collections import Counter, defaultdict
import io
import multiprocessing
from pathlib import Path
import sys
import urllib.request

import numpy as np

REPO = Path(__file__).resolve().parent.parent
APP_COPY = REPO / "android/app/src/main/assets/voices/wespeaker-resnet34-lm.tflite"
SOURCE = "https://huggingface.co/soniqo/WeSpeaker-ResNet34-LM-LiteRT/resolve/main/wespeaker-resnet34.tflite"
SPEECH = "https://huggingface.co/datasets/openslr/librispeech_asr/resolve/main/all/test.{}/0000.parquet"

# speaker.py's limits, as measured here.
SURE, MARGIN, TOO_SHORT_SECONDS, SAME_PERSON = 0.45, 0.10, 0.6, 0.30

RATE = 16_000
FRAMES, MELS = 298, 80  # what the model takes: 3 seconds
TAUGHT = 6  # sentences read to teach her a voice, as in the app
LENGTHS = (0.8, 1.2, 2.0, 3.0, 5.0)  # seconds of sound in a question
ASKED = 8  # recordings of each person to cut questions from


def download(url: str, to: Path) -> Path:
    """The file at url, downloaded once."""
    if not to.exists():
        print(f"Downloading {url}")
        urllib.request.urlretrieve(url, to)  # noqa: S310 (https, and written above)
    return to


def make(folder: Path) -> None:
    """Writes the app's copy of the model, with 8-bit weights."""
    from ai_edge_quantizer import quantizer, recipe

    q = quantizer.Quantizer(str(download(SOURCE, folder / "wespeaker-resnet34.tflite")))
    q.load_quantization_recipe(recipe.dynamic_wi8_afp32())
    q.quantize().export_model(str(APP_COPY), overwrite=True)
    print(f"{APP_COPY}: {APP_COPY.stat().st_size:,} bytes")


# ---- What the app does (VoiceFeatures.kt, SpeakerModel.kt) --------------------------------------


def speech(sound: np.ndarray) -> np.ndarray:
    """Only the speech in a recording, at most eight seconds of it."""
    block = RATE // 50
    n = len(sound) // block
    if n == 0:
        return sound[:0]
    blocks = sound[: n * block].reshape(n, block)
    levels = np.sqrt((blocks.astype(float) ** 2).mean(axis=1))
    by_level = np.sort(levels)
    room, voice = by_level[n // 10], by_level[min(n * 95 // 100, n - 1)]
    line = max(200.0, min(room * 2.5, voice / 4))
    keep = np.convolve(levels > line, np.ones(11), "same") > 0
    return blocks[np.flatnonzero(keep)[: 8 * 50]].reshape(-1)


def features(sound: np.ndarray) -> np.ndarray:
    """80 log-mel numbers every 10 ms, each band's average taken away."""
    import kaldi_native_fbank as knf

    options = knf.FbankOptions()
    options.frame_opts.dither = 0
    options.frame_opts.window_type = "hamming"
    options.mel_opts.num_bins = MELS
    options.use_energy = False
    fbank = knf.OnlineFbank(options)
    fbank.accept_waveform(RATE, sound.astype(np.float32).tolist())
    fbank.input_finished()
    rows = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
    return rows - rows.mean(axis=0)


def unit(v: np.ndarray) -> np.ndarray:
    """v made length 1."""
    return v / np.linalg.norm(v)


_loaded = {}


def voiceprint(sound: np.ndarray) -> tuple[np.ndarray | None, float]:
    """The voiceprint of whoever speaks, and how many seconds of speech it's from."""
    if not _loaded:
        from ai_edge_litert.interpreter import Interpreter

        model = Interpreter(str(APP_COPY), num_threads=1)
        model.allocate_tensors()
        _loaded.update(
            model=model, into=model.get_input_details()[0]["index"], out=model.get_output_details()[0]["index"]
        )
    said = speech(sound)
    seconds = len(said) / RATE
    if seconds < 0.5:
        return None, seconds
    rows = features(said)
    steps = (len(rows) - 1) // FRAMES
    starts = [i * (len(rows) - FRAMES) // steps for i in range(steps + 1)] if len(rows) > FRAMES else [0]
    total = np.zeros(256)
    for start in starts:
        stretch = rows[(start + np.arange(FRAMES)) % len(rows)]
        _loaded["model"].set_tensor(_loaded["into"], stretch[None].astype(np.float32))
        _loaded["model"].invoke()
        total += unit(_loaded["model"].get_tensor(_loaded["out"])[0].copy())
    return unit(total), seconds


# ---- Measuring ----------------------------------------------------------------------------------


def heard_by(sound: np.ndarray, rng: np.random.Generator, far: bool) -> np.ndarray:
    """The sound as a tablet's microphone would get it: with echo, noise and a narrower range; close by in a quiet
    room, or from across a lively one.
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


def listen(job: tuple[int, bool, bytes, int]) -> list[tuple]:
    """The voiceprints from one recording: a sentence that teaches her, or questions of every length."""
    import soundfile

    person, teaches, recording, seed = job
    rng = np.random.default_rng(seed)
    sound, _ = soundfile.read(io.BytesIO(recording), dtype="int16")
    if teaches:
        return [(person, None, False, *voiceprint(heard_by(sound[: 4 * RATE], rng, False)))]
    found = []
    for far in (False, True):
        for length in LENGTHS:
            size = int(length * RATE)
            if len(sound) >= size * 1.1:
                start = rng.integers(0, len(sound) - size)
                question = heard_by(sound[start : start + size], rng, far)
                found.append((person, length, far, *voiceprint(question)))
    return found


def recordings(folder: Path) -> list[tuple[int, bool, bytes, int]]:
    """Everyone's recordings: the ones that teach her are from another reading than the questions where there is one."""
    import pyarrow.parquet as parquet

    jobs = []
    for part in ("clean", "other"):
        rows = parquet.read_table(download(SPEECH.format(part), folder / f"test.{part}.parquet")).to_pylist()
        people = defaultdict(lambda: defaultdict(list))
        for row in rows:
            people[row["speaker_id"]][row["chapter_id"]].append(row["audio"]["bytes"])
        rng = np.random.default_rng(1)
        for person, chapters in people.items():
            by_size = sorted(chapters.values(), key=len)
            teaching = by_size[0] if len(by_size) > 1 and len(by_size[0]) >= TAUGHT else by_size[-1]
            rest = [r for c in by_size if c is not teaching for r in c] or teaching[TAUGHT:]
            jobs += [(person, True, r) for r in teaching[:TAUGHT]]
            jobs += [(person, False, rest[i]) for i in rng.permutation(len(rest))[:ASKED]]
    return [(*job, seed) for seed, job in enumerate(jobs)]


def measure(folder: Path) -> None:
    """Prints how often she'd be right, unsure and wrong in households of four."""
    with multiprocessing.Pool() as pool:
        found = [f for many in pool.imap_unordered(listen, recordings(folder), 8) for f in many]
    taught, asked = defaultdict(list), defaultdict(list)
    for person, length, far, voice, seconds in found:
        if length is not None:
            asked[length, far].append((person, voice, seconds))
        elif voice is not None:
            taught[person].append(voice)
    known = {person: unit(sum(voices)) for person, voices in taught.items()}
    people = sorted(known)
    print(f"{len(people)} people")

    refused = sum(
        any(unit(sum(voices[:i] + voices[i + 1 :])) @ v < SAME_PERSON for i, v in enumerate(voices))
        for voices in taught.values()
    )
    mixed = [unit(sum(taught[a][1:])) @ taught[b][0] < SAME_PERSON for a in people for b in people if a != b]
    print(f"Teaching: {refused} refused wrongly; one sentence by someone else noticed {np.mean(mixed):.1%}")

    rng = np.random.default_rng(0)
    for alike in (False, True):
        print("Households of the four most alike voices" if alike else "Any four people")
        for (length, far), questions in sorted(asked.items(), key=lambda q: (q[0][1], q[0][0])):
            count, tries = Counter(), 1 if alike else 20
            for person, voice, seconds in questions:
                others = sorted((p for p in people if p != person), key=lambda p: -(known[p] @ known[person]))
                for _ in range(tries):
                    four = others[:4] if alike else list(rng.choice(others, 4, replace=False))
                    for lives_here, house in ((True, [*four[:3], person]), (False, four)):
                        answer = "unsure"
                        if voice is not None and seconds >= TOO_SHORT_SECONDS:
                            (best, name), (second, _), *_ = sorted(((known[p] @ voice, p) for p in house), reverse=True)
                            if best >= SURE and best - second >= MARGIN:
                                answer = "right" if name == person else "wrong"
                        count[lives_here, answer] += 1
            n = len(questions) * tries / 100
            print(
                f"  {length} s, {'across a lively room' if far else 'close by':20}  right {count[True, 'right'] / n:5.1f}%"
                f"  unsure {count[True, 'unsure'] / n:5.1f}%  wrong {count[True, 'wrong'] / n:5.2f}%"
                f"  a stranger taken for someone {count[False, 'wrong'] / n:5.2f}%"
            )


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("make", "measure"):
        sys.exit(__doc__)
    where = Path(sys.argv[2]).expanduser()
    where.mkdir(parents=True, exist_ok=True)
    {"make": make, "measure": measure}[sys.argv[1]](where)
