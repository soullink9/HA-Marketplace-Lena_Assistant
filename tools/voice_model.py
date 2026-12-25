#!/usr/bin/env python3
"""The voice model behind Who's talking: makes the app's copy of it, and measures how well it tells people apart,
which is where the limits in custom_components/lena/speaker.py come from (docs/development/Voices.md).

Only for whoever changes the model or those limits; nothing in CI or in Lena runs it. It downloads the model (28 MB)
from sherpa-onnx's releases, and for measuring SRI's and Lab41's VOiCES recordings: 100 people played in four
furnished rooms, with microphones close by and across the room, with and without a TV or people talking (29 GB to
download, of which 2.4 GB is kept). They go into a folder you choose. It uses its own environment:

  python3 -m venv voices && . voices/bin/activate          (Python 3.12: TensorFlow has no newer one)
  pip install tensorflow onnx ai-edge-litert ai-edge-quantizer kaldi-native-fbank numpy soundfile
  python tools/voice_model.py make ~/voice-model       (writes the app's copy, with 8-bit weights)
  python tools/voice_model.py measure ~/voice-model    (a few minutes on four cores, after the download)
"""

from collections import defaultdict
from collections.abc import Callable
import hashlib
import multiprocessing
from pathlib import Path
import re
import sys
import tarfile
import urllib.request

import numpy as np

REPO = Path(__file__).resolve().parent.parent
APP_COPY = REPO / "android/app/src/main/assets/voices/3dspeaker-campplus-zh-en.tflite"
MODEL = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"
SOURCE = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL}"
SHA256 = "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"
RECORDINGS = "https://lab41openaudiocorpus.s3.amazonaws.com/VOiCES_devkit.tar.gz"

# speaker.py's limits, as measured here.
STRETCH_SURE, STRETCH_MARGIN = 0.30, 0.10
SURE, MAYBE, MARGIN = 0.42, 0.32, 0.07
CLEARLY, CLEARLY_AHEAD, CLEARLY_SECONDS, LATEST = 0.50, 0.10, 1.5, 20

RATE = 16_000
STRETCH, STEP = RATE, RATE // 2  # SpeakerModel.stretches: each second of speech, every half second
FRAMES, MELS = 200, 80  # what the app's copy takes: 2 seconds
ROOMS = ("rm1", "rm2", "rm3", "rm4")
NOISES = {"none": "quiet", "tele": "TV on", "babb": "people talking"}
TAUGHT = 4  # sentences of 4 seconds that teach her a voice; no more fit in one reading
QUIET_MICROPHONES = (None, 150, 80)  # how loud a voice is at most (None: as recorded)


def make(folder: Path) -> None:
    """Writes the app's copy of the model, with 8-bit weights."""
    from ai_edge_quantizer import quantizer, recipe
    import tensorflow as tf

    source = folder / MODEL
    if not source.exists():
        print(f"Downloading {SOURCE}")
        urllib.request.urlretrieve(SOURCE, source)  # noqa: S310 (https, and written above)
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA256:
        raise SystemExit(f"{source} isn't the file this was made for")
    whole = folder / "whole.tflite"
    converter = tf.lite.TFLiteConverter.from_concrete_functions([network(source).get_concrete_function()])
    whole.write_bytes(converter.convert())
    q = quantizer.Quantizer(str(whole))
    q.load_quantization_recipe(recipe.dynamic_wi8_afp32())
    q.quantize().export_model(str(APP_COPY), overwrite=True)
    print(f"{APP_COPY}: {APP_COPY.stat().st_size:,} bytes")


def network(source: Path) -> Callable:
    """CAM++ as TensorFlow, layer by layer with the original's weights. Converters turn the ONNX file into one with
    hundreds of needless transpositions, which LiteRT in the app can't load. Written for [FRAMES], where its averages
    over 100 steps at a time are those over all of it.
    """
    import onnx
    import tensorflow as tf

    graph = onnx.load(str(source)).graph
    weights = {w.name: onnx.numpy_helper.to_array(w) for w in graph.initializer}
    for node in graph.node:
        if node.op_type == "Constant":
            weights[node.output[0]] = onnx.numpy_helper.to_array(node.attribute[0].t)
        elif node.op_type == "Identity" and node.input[0] in weights:
            weights[node.output[0]] = weights[node.input[0]]

    def convolve(node: onnx.NodeProto, x: tf.Tensor, settings: dict) -> tf.Tensor:
        kernel, pads = weights[node.input[1]], list(settings["pads"])
        strides, dilations = list(settings["strides"]), list(settings["dilations"])
        if kernel.ndim == 3:  # over time only
            kernel, pads = kernel[:, :, None], [0, pads[0], 0, pads[1]]
            strides, dilations = [1, *strides], [1, *dilations]
        reach = [(kernel.shape[2 + i] - 1) * dilations[i] for i in (0, 1)]
        same = all(strides[i] == 1 and pads[i] == pads[i + 2] == reach[i] // 2 for i in (0, 1))
        if not same and any(pads):
            x = tf.pad(x, [[0, 0], [pads[0], pads[2]], [pads[1], pads[3]], [0, 0]])
        x = tf.nn.conv2d(x, kernel.transpose(2, 3, 1, 0), strides, "SAME" if same else "VALID", dilations=dilations)
        return tf.nn.bias_add(x, weights[node.input[2]]) if len(node.input) > 2 else x

    def layer(node: onnx.NodeProto, done: dict[str, tf.Tensor]) -> tf.Tensor | None:
        """One layer's result, from [done]; None for those that only reckon sizes."""
        name, kind = node.output[0], node.op_type
        settings = {a.name: onnx.helper.get_attribute_value(a) for a in node.attribute}
        x = done.get(node.input[0]) if node.input else None
        if x is None:
            return None
        if kind == "Conv":
            return convolve(node, x, settings)
        if kind == "BatchNormalization":
            scale, shift, mean, variance = (weights[w].astype(np.float64) for w in node.input[1:5])
            factor = scale / np.sqrt(variance + settings["epsilon"])
            return x * factor.astype(np.float32) + (shift - mean * factor).astype(np.float32)
        if kind == "Relu":
            return tf.nn.relu(x)
        if kind == "Sigmoid":
            return tf.sigmoid(x)
        if name == "/head/Reshape_output_0":  # from a picture of the sound to one long row per step
            return tf.reshape(tf.transpose(x, [0, 2, 3, 1]), [1, 1, x.shape[2], x.shape[1] * x.shape[3]])
        if name == "/xvector/stats/ReduceMean_output_0":  # the average over time, and the spread
            mean = tf.reduce_mean(x, 2, keepdims=True)
            spread = tf.sqrt(tf.reduce_sum((x - mean) * (x - mean), 2, keepdims=True) / (x.shape[2] - 1))
            done["/xvector/dense/Unsqueeze_output_0"] = tf.concat([mean, spread], -1)
            return mean
        if kind == "ReduceMean" and "/stats/" not in name:
            return tf.reduce_mean(x, 2, keepdims=True)
        if name.endswith("cam_layer/Add_output_0"):  # the average, and that over 100 steps: the same here
            return 2 * x
        if kind in ("Add", "Mul") and all(i in done for i in node.input):
            return x + done[node.input[1]] if kind == "Add" else x * done[node.input[1]]
        if kind == "Concat" and all(i in done for i in node.input):
            return tf.concat([done[i] for i in node.input], -1)
        return None

    @tf.function(input_signature=[tf.TensorSpec([1, FRAMES, MELS], tf.float32)])
    def run(rows: tf.Tensor) -> tf.Tensor:
        done = {"/head/Unsqueeze_output_0": tf.transpose(rows, [0, 2, 1])[..., None]}
        for node in graph.node:
            name = node.output[0]
            if name not in done and (result := layer(node, done)) is not None:
                done[name] = result
            if name == "/xvector/dense/linear/Conv_output_0":
                done["/xvector/dense/Squeeze_output_0"] = tf.reshape(done[name], [1, -1])
        return done["embedding"]

    return run


# ---- What the app does (VoiceFeatures.kt, SpeakerModel.kt) --------------------------------------


def loudness(sound: np.ndarray) -> np.ndarray:
    """How loud each 20 ms of a sound is."""
    blocks = sound[: len(sound) // 320 * 320].reshape(-1, 320).astype(float)
    return np.sqrt((blocks**2).mean(axis=1))


def speech(sound: np.ndarray) -> np.ndarray:
    """Only the speech in a recording, at most eight seconds of it."""
    levels = loudness(sound)
    n = len(levels)
    if n == 0:
        return sound[:0]
    by_level = np.sort(levels)
    room, voice = by_level[n // 10], by_level[min(n * 95 // 100, n - 1)]
    if voice < 200 and voice < room * 3:
        return sound[:0]
    line = max(20.0, min(room * 2.5, voice / 4))
    keep = np.convolve(levels > line, np.ones(11))[5 : 5 + n] > 0.5
    return sound[: n * 320].reshape(n, 320)[np.flatnonzero(keep)[: 8 * 50]].reshape(-1)


def features(sound: np.ndarray) -> np.ndarray:
    """80 log-mel numbers every 10 ms, each band's average taken away."""
    import kaldi_native_fbank as knf

    options = knf.FbankOptions()
    options.frame_opts.dither = 0
    options.frame_opts.window_type = "povey"
    options.mel_opts.num_bins = MELS
    options.use_energy = False
    fbank = knf.OnlineFbank(options)
    fbank.accept_waveform(RATE, sound.astype(np.float32).tolist())
    fbank.input_finished()
    rows = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
    return (rows - rows.mean(axis=0)).astype(np.float32)


def unit(v: np.ndarray) -> np.ndarray:
    """v made length 1."""
    return v / np.linalg.norm(v)


_loaded = {}


def heard(rows: np.ndarray, start: int = 0) -> np.ndarray:
    """What the app's copy makes of FRAMES of [rows] from [start], repeated when there are fewer."""
    if not _loaded:
        from ai_edge_litert.interpreter import Interpreter

        model = Interpreter(str(APP_COPY), num_threads=1)
        model.allocate_tensors()
        _loaded.update(
            model=model, into=model.get_input_details()[0]["index"], out=model.get_output_details()[0]["index"]
        )
    _loaded["model"].set_tensor(_loaded["into"], rows[(start + np.arange(FRAMES)) % len(rows)][None])
    _loaded["model"].invoke()
    return unit(_loaded["model"].get_tensor(_loaded["out"])[0].copy())


def stretches(sound: np.ndarray) -> list[np.ndarray]:
    """The voiceprints of each second of speech, every half second; none when it's too short for two people."""
    said = speech(sound)
    if len(said) < STRETCH + STEP:
        return []
    steps = -((STRETCH - len(said)) // STEP)
    starts = [i * (len(said) - STRETCH) // steps for i in range(steps + 1)]
    return [heard(features(said[start : start + STRETCH])) for start in starts]


def voiceprint(sound: np.ndarray) -> tuple[np.ndarray | None, float]:
    """The voiceprint of whoever speaks, and how many seconds of speech it's from."""
    said = speech(sound)
    seconds = len(said) / RATE
    if seconds < 0.5:
        return None, seconds
    rows = features(said)
    steps = (len(rows) - 1) // FRAMES
    starts = [i * (len(rows) - FRAMES) // steps for i in range(steps + 1)] if len(rows) > FRAMES else [0]
    return unit(sum(heard(rows, start) for start in starts)), seconds


# ---- Measuring ----------------------------------------------------------------------------------


def recordings(folder: Path) -> Path:
    """The test people's recordings, unpacked from the download as it comes in; the rest isn't kept."""
    root, wanted = folder / "voices", re.compile(r"distant-16k/speech/test/rm\d/(none|tele|babb)/.*\.wav$")
    if not (root / "done").exists():
        print(f"Downloading {RECORDINGS} (29 GB)")
        with (
            urllib.request.urlopen(RECORDINGS) as download,  # noqa: S310 (https, and written above)
            tarfile.open(fileobj=download, mode="r|gz") as archive,
        ):
            for file in archive:
                if wanted.search(file.name):
                    archive.extract(file, root, filter="data")
        (root / "done").touch()
    return root / "VOiCES_devkit/distant-16k/speech/test"


def listen(job: tuple[str, str, str, str, Path, bool]) -> list[tuple]:
    """The voiceprints from one recording: sentences that teach her, or questions of 2 and 4 seconds."""
    import soundfile

    person, room, place, noise, file, teaches = job
    sound, _ = soundfile.read(file, dtype="int16")
    if len(sound) < 4 * RATE:
        return []
    if teaches and place == "clo" and noise == "none":
        starts = np.linspace(0, len(sound) - 4 * RATE, TAUGHT).astype(int)
        return [(person, room, "taught", *voiceprint(sound[s : s + 4 * RATE])) for s in starts]
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(file.name.encode()).digest()[:4]))
    found = []
    for length in (2, 4):
        start = rng.integers(0, len(sound) - length * RATE + 1)
        question = sound[start : start + length * RATE]
        for peak in QUIET_MICROPHONES if noise == "none" and not teaches else (None,):
            as_heard = question if peak is None else question * (peak / np.percentile(loudness(question), 95))
            kind = "everyday" if teaches else (place, noise, length, peak)
            found.append((person, room, kind, *voiceprint(np.round(as_heard).astype(np.int16))))
    return found


def answer(voice: np.ndarray, house: dict[str, np.ndarray]) -> tuple[str, float, float]:
    """Whom in a house a voice is most like, how much, and how much more than the next one."""
    (best, name), (second, _), *_ = sorted(((float(v @ voice), p) for p, v in house.items()), reverse=True)
    return name, best, best - second


def one_turn(job: tuple[str, tuple[str, str], list[tuple[str, Path]], int]) -> tuple:
    """The voiceprints of a turn's stretches, and of all of it, for one person or two right after each other."""
    import soundfile

    room, where, who, seed = job
    rng = np.random.default_rng(seed)
    turn = []
    for _, file in who:
        sound, _ = soundfile.read(file, dtype="int16")
        length = int(RATE * (rng.uniform(0.8, 3) if len(who) > 1 else rng.uniform(1.5, 6)))
        tries = [sound[(start := rng.integers(0, len(sound) - length + 1)) : start + length] for _ in range(4)]
        said = max(tries, key=lambda t: len(speech(t)))  # not in the middle of a pause
        if turn:  # up to 0.4 seconds of the room between them, and one of them louder
            pause = np.convolve(loudness(sound), np.ones(20), "valid").argmin() * 320
            turn += [sound[pause : pause + int(RATE * rng.uniform(0, 0.4))], said * 10 ** (rng.uniform(-6, 6) / 20)]
        else:
            turn.append(said)
    sound = np.clip(np.round(np.concatenate(turn)), -32768, 32767).astype(np.int16)
    return room, where, [person for person, _ in who], stretches(sound), voiceprint(sound)[0]


def several(prints: list[np.ndarray], house: dict[str, np.ndarray]) -> list[str]:
    """speaker.several: the two people in a turn, in that order, or nobody."""
    names, clearest = [], STRETCH_MARGIN
    for cut in range(1, len(prints)):
        sides = [answer(unit(sum(part)), house) for part in (prints[:cut], prints[cut:])]
        ahead = min(side[2] for side in sides)
        if sides[0][0] != sides[1][0] and min(side[1] for side in sides) >= STRETCH_SURE and ahead >= clearest:
            names, clearest = [side[0] for side in sides], ahead
    return names


def measure_several(turns: list[tuple], people: list[str], known: dict, everyday: dict) -> None:
    """Prints how often two people in one turn are both named, and one person is taken for two."""
    rng = np.random.default_rng(0)
    for title, better in (("As taught", False), ("Once she has heard them talk for a while", True)):
        count = defaultdict(lambda: np.zeros(6))
        for room, where, who, prints, whole in turns:
            others = [p for p in people if p not in who]
            if whole is None or not set(who) <= set(people):
                continue
            for guest in (False, True) if len(who) > 1 else (False,):  # the second one is somebody she doesn't know
                live_here = who[:1] if guest else who
                house = {
                    p: known[room, p] for p in [*live_here, *rng.choice(others, 4 - len(live_here), replace=False)]
                }
                if better:
                    house = {p: _used_to(p, house, everyday[room, p]) for p in house}
                named = several(prints, house)
                if len(who) == 1 or guest:
                    count[where, "guest" if guest else "one"] += (1, bool(named), 0, 0, 0, 0)
                    continue
                name, alike, ahead = answer(whole, house)
                sure = alike >= SURE and ahead >= MARGIN
                first, second = (sure and name == p for p in who)
                count[where] += (1, named == who, bool(named) and named != who, first, second, not sure)
        print(
            f"{title}, two in one turn: both named / somebody else / by the whole turn: the first, the second, nobody"
        )
        for noise, place in sorted({where for _, where, *_ in turns}, key=lambda where: where[::-1]):
            n = count[noise, place]
            where = f"{'close by' if place == 'clo' else 'across the room'}, {NOISES[noise]}"
            print(f"  {where:24}" + "".join(f"{x / n[0]:9.1%}" for x in n[1:]), end="")
            one, guest = (count[(noise, place), k][1] / count[(noise, place), k][0] for k in ("one", "guest"))
            print(f"   one person taken for two {one:.2%}, one with a guest {guest:.1%}")


def measure(folder: Path) -> None:
    """Prints how often she'd be right, unsure and wrong in households of four who taught her in another room, and how
    well she tells two people in one turn apart.
    """
    jobs = []
    files = defaultdict(list)
    for file in sorted(recordings(folder).rglob("*.wav")):
        # Lab41-SRI-VOiCES-rm1-none-sp0032-ch004137-sg0014-mc01-stu-clo-dg080.wav
        room, noise, person, *_, place, _ = file.stem.split("-")[3:]
        files[person, room, noise, place].append(file)
    for (person, room, noise, place), two in files.items():
        if len(two) == 2 and place in ("clo", "far"):  # one reading teaches her, the other asks
            jobs += [(person, room, place, noise, file, i == 0) for i, file in enumerate(two)]
    asks = {where: two[1] for where, two in files.items() if len(two) == 2 and where[3] in ("clo", "far")}
    rng = np.random.default_rng(0)
    pairs = []
    for noise in ("none", "tele"):
        for place in ("clo", "far"):
            there = [where for where in asks if where[2:] == (noise, place)]
            for n in range(1200):
                one = there[rng.integers(len(there))]
                next_to = [where for where in there if where[1] == one[1] and where[0] != one[0]]
                who = [one, next_to[rng.integers(len(next_to))]] if n % 2 else [one]
                pairs.append((one[1], (noise, place), [(where[0], asks[where]) for where in who], len(pairs)))
    with multiprocessing.Pool() as pool:
        found = [f for many in pool.imap_unordered(listen, jobs, 8) for f in many]
        turns = pool.map(one_turn, pairs, 8)

    taught, everyday, asked = defaultdict(list), defaultdict(list), []
    for person, room, kind, voice, seconds in sorted(found, key=lambda f: (f[0], f[1], str(f[2]), f[4])):
        if kind == "taught":
            taught[ROOMS[ROOMS.index(room) - 1], person].append(voice)  # she's asked in the next room
        elif kind == "everyday":
            everyday[room, person].append((voice, seconds))
        else:
            asked.append((person, room, kind, voice))
    people = sorted({p for r, p in taught if all((room, p) in taught for room in ROOMS)})
    known = {at: unit(sum(voices)) for at, voices in taught.items()}
    print(f"{len(people)} people")

    rng = np.random.default_rng(0)
    for title, better in (("As taught", False), ("Once she has heard them talk for a while", True)):
        count = defaultdict(lambda: np.zeros(6))
        for person, room, kind, voice in asked:
            if person not in people:
                continue
            for _ in range(10):
                four = list(rng.choice([p for p in people if p != person], 4, replace=False))
                for lives_here, house in ((True, [*four[:3], person]), (False, four)):
                    voices = {p: known[room, p] for p in house}
                    if better:
                        voices = {p: _used_to(p, voices, everyday[room, p]) for p in house}
                    who, alike, ahead = answer(voice, voices) if voice is not None else ("", 0.0, 0.0)
                    sure, maybe = (alike >= least and ahead >= MARGIN for least in (SURE, MAYBE))
                    count[kind] += (
                        (1, sure and who == person, maybe and not sure and who == person, sure and who != person, 0, 0)
                        if lives_here
                        else (0, 0, 0, 0, sure, maybe and not sure)
                    )
        print(f"{title}: right / probably right / wrong / a stranger taken for someone / probably")
        for (place, noise, length, peak), n in sorted(count.items(), key=str):
            where = f"{'close by' if place == 'clo' else 'across the room'}, {NOISES[noise]}, {length} s"
            where += f", voice at {peak}" if peak else ""
            print(f"  {where:52}" + "".join(f"{x / n[0]:9.1%}" for x in n[1:]))
    measure_several(turns, people, known, everyday)


def _used_to(person: str, house: dict[str, np.ndarray], turns: list[tuple[np.ndarray | None, float]]) -> np.ndarray:
    """A voice as she knows it after everyday [turns]: those that were very clearly theirs count for half."""
    clear = [
        voice
        for voice, seconds in turns
        if voice is not None and seconds >= CLEARLY_SECONDS
        for who, alike, ahead in [answer(voice, house)]
        if who == person and alike >= CLEARLY and ahead >= CLEARLY_AHEAD
    ][-LATEST:]
    return unit(house[person] + unit(sum(clear))) if clear else house[person]


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("make", "measure"):
        sys.exit(__doc__)
    where = Path(sys.argv[2]).expanduser()
    where.mkdir(parents=True, exist_ok=True)
    {"make": make, "measure": measure}[sys.argv[1]](where)
