#!/usr/bin/env python3
"""Makes reference.txt for voice_check: a short made-up sound and Kaldi's features for it, from
kaldi-native-fbank (Kaldi's own C++). Only needed when VoiceFeatures.kt's settings change; it isn't run in CI.

  pip install kaldi-native-fbank numpy
  python3 tests/app/voice_check/gen.py
"""

from pathlib import Path

import kaldi_native_fbank as knf
import numpy as np

RATE = 16_000
rng = np.random.default_rng(1)
t = np.arange(int(0.6 * RATE)) / RATE
# A gliding, buzzing sound with some noise: something in every band, like a voice.
pitch = np.cumsum(110 + 60 * np.sin(2 * np.pi * 1.5 * t)) / RATE
sound = sum(np.sin(2 * np.pi * pitch * n) / n for n in range(1, 40)) * 3000 + rng.normal(0, 60, len(t))
sound = np.clip(sound, -32768, 32767).astype(np.int16)

options = knf.FbankOptions()
options.frame_opts.samp_freq = RATE
options.frame_opts.dither = 0
options.frame_opts.window_type = "povey"  # as 3D-Speaker trained its models
options.frame_opts.snip_edges = True
options.mel_opts.num_bins = 80
options.use_energy = False
fbank = knf.OnlineFbank(options)
fbank.accept_waveform(RATE, sound.astype(np.float32).tolist())
fbank.input_finished()
rows = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
rows -= rows.mean(axis=0)
lines = [" ".join(map(str, sound))] + [" ".join(f"{x:.4f}" for x in row) for row in rows]
Path(__file__).with_name("reference.txt").write_text("\n".join(lines) + "\n")
print(f"{len(sound)} samples, {rows.shape[0]} rows")
