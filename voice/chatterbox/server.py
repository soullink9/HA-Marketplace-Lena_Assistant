"""Lena's voice with feeling: Resemble AI's Chatterbox behind the Wyoming protocol, which Home Assistant speaks.

    python server.py              serves Home Assistant on port 10304
    python server.py --measure    says a few lines, prints how long they took and how much memory, and stops

It shares the graphics card with Lena's model, and always gives way to it: it starts only when there's room for it with
KEEP_FREE_MB left over, may not take more than its limit, and stops, handing back everything, when the card runs
low. Home Assistant can't reach it then, and Lena speaks with her everyday voice.
"""

import argparse
import asyncio
from contextlib import redirect_stdout
from functools import partial
import io
import logging
import os
from pathlib import Path
import subprocess
import threading
import time

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from chatterbox.models.s3gen import S3GEN_SR
from chatterbox.tts_turbo import ChatterboxTurboTTS, Conditionals
from huggingface_hub import snapshot_download
import numpy as np
import pyloudnorm
from sentence_stream import SentenceBoundaryDetector
import soundfile
import torch
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped

_LOGGER = logging.getLogger("lena_voice")

# Resemble AI's own models, at the exact version this was tried with, and the most each may take of the graphics card
# (MB): what PyTorch may hold ("limit"), and with what NVIDIA's own part takes on top ("needs").
MODELS = {
    "turbo": {
        "repo": "ResembleAI/chatterbox-turbo",
        "revision": "749d1c1a46eb10492095d68fbcf55691ccf137cd",
        "limit": 1700,
        "needs": 2100,
    },
    "nano": {
        "repo": "ResembleAI/chatterbox-nano",
        "revision": "71ccd1d0081b430592cea481f4307e764e07bc64",
        "limit": 1200,
        "needs": 1600,
    },
}
FILES = ["*.json", "*.txt", "t3_*.safetensors", "s3gen_meanflow.safetensors", "ve.safetensors"]
KEEP_FREE_MB = int(os.environ.get("KEEP_FREE_MB", "700"))  # left over after starting, for her model
TOO_LOW_MB = 300  # with less than this free, it stops
LOOK_EVERY = 5  # seconds
VOICES = Path(os.environ.get("VOICES", "/voices"))
OUT = Path("/out")


def free_mb() -> int | None:
    """What's free on the graphics card, without using any of it to ask. None without a card."""
    try:
        asked = ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"]
        return int(subprocess.run(asked, capture_output=True, text=True, check=True, timeout=20).stdout.split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


class Voice:
    """The model, and each recording in VOICES as a voice."""

    def __init__(self, model: str, device: str) -> None:
        """Loads it. Working out what a recording's voice is like happens on the processor, so that the parts only
        needed for that never take room on the graphics card.
        """
        wanted = MODELS[model]
        folder = snapshot_download(wanted["repo"], revision=wanted["revision"], allow_patterns=FILES)
        self._lock = threading.Lock()
        self._tts = tts = ChatterboxTurboTTS.from_local(folder, "cpu", nano=model == "nano")
        self._half = torch.bfloat16
        self._voices: dict[str, Conditionals] = {}
        recordings = sorted(VOICES.glob("*.flac")) + sorted(VOICES.glob("*.wav"))
        for recording in recordings:
            tts.prepare_conditionals(str(recording))
            self._voices[recording.stem] = tts.conds
        if not self._voices:
            raise SystemExit(f"There are no recordings in {VOICES}")
        first = next(r for r in recordings if r.stem == self.names[0])
        self._loudness = _loudness(*soundfile.read(first)) or -18.0

        # The part that chooses the sounds, at half precision; the part that makes them stays at full.
        tts.t3.to(device=device, dtype=self._half)
        tts.t3.speech_head.register_forward_hook(lambda _module, _args, scores: scores.float())
        tts.s3gen.tokenizer = _Where(device)  # Chatterbox asks its recognizer which device it's on
        tts.s3gen.speaker_encoder = None
        tts.s3gen.to(device)
        tts.ve = None
        tts.device = device
        for conds in self._voices.values():
            conds.to(device)
            conds.t3.speaker_emb = conds.t3.speaker_emb.to(self._half)
        self.say("Hello there.", self.names[0])  # the first time is slow

    @property
    def names(self) -> list[str]:
        """The voices, the usual one first: the one whose name starts the others' ("lena" before "lena-night")."""
        return sorted(self._voices, key=lambda name: (name.count("-"), name))

    def say(self, text: str, voice: str | None) -> np.ndarray:
        """[text] as 16-bit sound at S3GEN_SR, as loud as the recording of the usual voice."""
        with self._lock, torch.inference_mode():
            self._tts.conds = self._voices.get(voice or "") or self._voices[self.names[0]]
            with redirect_stdout(io.StringIO()):  # Chatterbox prints what it's doing
                wave = self._tts.generate(text).squeeze(0).numpy()
        if (now := _loudness(wave, S3GEN_SR)) is not None:
            wave = wave * 10 ** ((self._loudness - now) / 20)
        wave = wave / max(1.0, float(np.abs(wave).max()) / 0.98)
        return (wave * 32767).astype("<i2")


class _Where(torch.nn.Module):
    """Nothing but a place: stands in for a part that isn't needed any more."""

    def __init__(self, device: str) -> None:
        super().__init__()
        self.here = torch.nn.Parameter(torch.zeros(1, device=device), requires_grad=False)


def _loudness(wave: np.ndarray, rate: int) -> float | None:
    """How loud it is (LUFS), or None when it's too short or too quiet to tell."""
    try:
        loudness = pyloudnorm.Meter(rate).integrated_loudness(wave)
    except ValueError:
        return None
    return float(loudness) if np.isfinite(loudness) else None


class Handler(AsyncEventHandler):
    """One connection from Home Assistant: each sentence is said as soon as it's there."""

    def __init__(self, voice: Voice, info: Event, *args, **kwargs) -> None:
        """Speaks with [voice]; [info] is what this is."""
        super().__init__(*args, **kwargs)
        self._voice, self._info = voice, info
        self._sentences: SentenceBoundaryDetector | None = None  # while text is coming in pieces
        self._name: str | None = None
        self._started = False

    async def handle_event(self, event: Event) -> bool:
        """What Home Assistant asks. False ends the connection."""
        try:
            if Describe.is_type(event.type):
                await self.write_event(self._info)
            elif SynthesizeStart.is_type(event.type):
                self._begin(SynthesizeStart.from_event(event).voice)
            elif SynthesizeChunk.is_type(event.type) and self._sentences:
                for sentence in self._sentences.add_chunk(SynthesizeChunk.from_event(event).text):
                    await self._say(sentence)
            elif SynthesizeStop.is_type(event.type) and self._sentences:
                await self._say(self._sentences.finish())
                await self._end()
                await self.write_event(SynthesizeStopped().event())
                self._sentences = None
            elif Synthesize.is_type(event.type) and self._sentences is None:
                # With text in pieces it comes too, for servers that can't take pieces: not for this one.
                asked = Synthesize.from_event(event)
                self._begin(asked.voice)
                for sentence in [*self._sentences.add_chunk(asked.text), self._sentences.finish()]:
                    await self._say(sentence)
                await self._end()
                self._sentences = None
        except (ConnectionError, asyncio.CancelledError):
            raise
        except Exception as error:
            _LOGGER.exception("Couldn't say it")
            await self.write_event(Error(text=str(error), code=type(error).__name__).event())
            return False
        return True

    def _begin(self, voice) -> None:
        self._sentences, self._started = SentenceBoundaryDetector(), False
        self._name = voice.name if voice else None

    async def _say(self, sentence: str) -> None:
        if not sentence.strip():
            return
        sound = await asyncio.to_thread(self._voice.say, sentence, self._name)
        if not self._started:
            self._started = True
            await self.write_event(AudioStart(rate=S3GEN_SR, width=2, channels=1).event())
        for at in range(0, len(sound), S3GEN_SR // 10):
            piece = sound[at : at + S3GEN_SR // 10].tobytes()
            await self.write_event(AudioChunk(rate=S3GEN_SR, width=2, channels=1, audio=piece).event())

    async def _end(self) -> None:
        if not self._started:
            await self.write_event(AudioStart(rate=S3GEN_SR, width=2, channels=1).event())
        await self.write_event(AudioStop().event())


def about(voice: Voice) -> Event:
    """What this is, for Home Assistant."""
    resemble = Attribution(name="Resemble AI", url="https://github.com/resemble-ai/chatterbox")
    voices = [
        TtsVoice(name=name, description=name, attribution=resemble, installed=True, version="1", languages=["en"])
        for name in voice.names
    ]
    program = TtsProgram(
        name="chatterbox",  # not Lena's name: "Lena Voice" is her own entity in Home Assistant, in front of this
        description="Chatterbox, for Lena's voice with feeling",
        attribution=resemble,
        installed=True,
        version="1",
        voices=voices,
        supports_synthesize_streaming=True,
    )
    return Info(tts=[program]).event()


def gives_way() -> None:
    """Stops everything when the graphics card runs low. Ending the program is what gives all of its memory back."""
    while True:
        time.sleep(LOOK_EVERY)
        if (free := free_mb()) is not None and free < TOO_LOW_MB:
            _LOGGER.warning("Only %d MB is free on the graphics card: stopping, to leave it to her model", free)
            os._exit(3)


def wait_for_room(model: str, wait: bool) -> None:
    """Goes on only when there's room on the graphics card for this and for KEEP_FREE_MB more."""
    needs = MODELS[model]["needs"] + KEEP_FREE_MB
    told = False
    while (free := free_mb()) is None or free < needs:
        found = "Can't see a graphics card" if free is None else f"{free} MB is free on the graphics card"
        if not wait:
            raise SystemExit(
                f"{found}, and this needs {needs} MB free (with {KEEP_FREE_MB} MB of it left over). Stopped."
            )
        if not told:
            _LOGGER.warning("%s, and this needs %d MB. It starts when there's room", found, needs)
            told = True
        time.sleep(30)


LINES = [
    ("short", "Done. Kitchen lights are off."),
    ("15 words", "The back door has been open for twenty minutes, and it's getting cold out there now."),
    ("amused", "You set three alarms and slept through all of them. [chuckle] Impressive, honestly."),
    ("sleepy", "Morning. [sigh] Coffee first. Then we can talk about your calendar."),
    ("night", "Everyone's asleep. I've turned the hall light down for you."),
    (
        "long",
        "It's going to rain from about four until late this evening, so the washing had better come in before you "
        "leave, and I'd take the big umbrella, because the small one is still in Sam's car.",
    ),
]


def measure(model: str, device: str) -> None:
    """Says LINES and prints what it took. The recordings go to OUT."""
    before = free_mb()
    start = time.monotonic()
    voice = Voice(model, device)
    print(f"\nModel: {model}, on {torch.cuda.get_device_name() if device == 'cuda' else 'the processor'}")
    print(f"Ready after {time.monotonic() - start:.0f} s\n")
    OUT.mkdir(exist_ok=True)
    lowest = free_mb()
    print(f"{'line':10} {'seconds to first sound':>24} {'seconds of speech':>18}")
    for name, text in LINES:
        wanted = f"{voice.names[0]}-{ {'amused': 'bright'}.get(name, name) }"
        took = []
        for _ in range(3):
            at = time.monotonic()
            sound = voice.say(text, wanted)
            took.append(time.monotonic() - at)
            lowest = min(lowest, free_mb()) if lowest is not None else None
        soundfile.write(OUT / f"{model}-{name.replace(' ', '-')}.wav", sound, S3GEN_SR)
        print(f"{name:10} {min(took):>12.2f} to {max(took):<8.2f} {len(sound) / S3GEN_SR:>18.1f}")
    if before is not None and lowest is not None:
        print(
            f"\nFree on the graphics card: {before} MB before, {lowest} MB at the lowest, so about {before - lowest} MB used"
        )
        print(f"PyTorch's own peak: {torch.cuda.max_memory_reserved() / 2**20:.0f} MB")
    print("\nDone. Everything it used is free again once this has stopped.")


async def serve(voice: Voice, port: int) -> None:
    """Answers Home Assistant until it's stopped."""
    _LOGGER.info("Ready on port %d, with the voices %s", port, ", ".join(voice.names))
    await AsyncServer.from_uri(f"tcp://0.0.0.0:{port}").run(partial(Handler, voice, about(voice)))


def main() -> None:
    """Reads what's asked, waits for room, and starts."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--measure", action="store_true", help="say a few lines, print how long they took, and stop")
    parser.add_argument("--model", choices=MODELS, default=os.environ.get("MODEL", "turbo"))
    parser.add_argument("--device", choices=("cuda", "cpu"), default=os.environ.get("DEVICE", "cuda"))
    parser.add_argument("--port", type=int, default=10304)
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    _LOGGER.setLevel(logging.INFO)
    if args.device == "cuda":
        wait_for_room(args.model, wait=not args.measure)
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(1.0, MODELS[args.model]["limit"] * 2**20 / total))
        threading.Thread(target=gives_way, daemon=True).start()
    if args.measure:
        measure(args.model, args.device)
    else:
        asyncio.run(serve(Voice(args.model, args.device), args.port))


if __name__ == "__main__":
    main()
