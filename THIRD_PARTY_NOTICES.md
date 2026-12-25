# Third-party notices

Lena's own code is licensed under the [GNU General Public License v3.0](LICENSE). This repository and the app built from it also include, or are built with, the following third-party material, each under its own licence.

## Included in the repository and the app

| What | Where | Source | Licence |
|---|---|---|---|
| "Hey Lena" wake word model | `android/app/src/main/assets/wakeword/hey_lena.*` | [TaterTotterson/Tater-Wake-Words](https://github.com/TaterTotterson/Tater-Wake-Words) | MIT (copy in `assets/wakeword/licenses/hey_lena-LICENSE.txt`) |
| "Lena" wake word model | `android/app/src/main/assets/wakeword/lena.*` | [TaterTotterson/microWakeWords](https://github.com/TaterTotterson/microWakeWords) | MIT (copy in `assets/wakeword/licenses/hey_lena-LICENSE.txt`) |
| Voice activity model | `android/app/src/main/assets/wakeword/vad.*` | [esphome/micro-wake-word-models](https://github.com/esphome/micro-wake-word-models), Open Home Foundation | Apache 2.0 (licence and NOTICE in `assets/wakeword/licenses/`) |
| "Hey Mycroft", "Alexa" and "Hey Home Assistant" wake word models | `android/app/src/main/assets/wakeword/hey_mycroft.*`, `alexa.*`, `hey_home_assistant.*` | [esphome/micro-wake-word-models](https://github.com/esphome/micro-wake-word-models), Open Home Foundation | Apache 2.0 (licence and NOTICE in `assets/wakeword/licenses/vad-*`). Wake word names may be third parties' trademarks; no affiliation is claimed. |
| "Okay Nabu" wake word and "Stop" models | `android/app/src/main/assets/wakeword/okay_nabu.*`, `stop.*` | [kahrendt/microWakeWord](https://github.com/kahrendt/microWakeWord) releases (the versions Home Assistant Voice uses) | Apache 2.0 (copy in `assets/wakeword/licenses/microWakeWord-LICENSE.txt`) |
| "Hey Jarvis" wake word model and openWakeWord's feature models | `android/app/src/main/assets/wakeword/hey_jarvis_v0.1.tflite`, `melspectrogram.tflite`, `embedding_model.tflite` | [dscripka/openWakeWord](https://github.com/dscripka/openWakeWord) v0.5.1 | Code Apache 2.0; the Hey Jarvis model **CC BY-NC-SA 4.0** (non-commercial) |
| Voice model (Who's talking): 3D-Speaker CAM++, Chinese and English | `android/app/src/main/assets/voices/3dspeaker-campplus-zh-en.tflite` | [3D-Speaker](https://github.com/modelscope/3D-Speaker) by Alibaba ([the model](https://www.modelscope.cn/models/iic/speech_campplus_sv_zh_en_16k-common_advanced)), from the ONNX file of [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx); converted to LiteRT and made 8-bit for Lena | Apache 2.0 (copy in `assets/voices/licenses/3dspeaker-LICENSE.txt`) |
| Weights for how someone sounds | `custom_components/lena/tone.json`, made by `tools/tone_model.py` | Learned from [CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D) (Cao, Cooper, Keutmann, Gur, Nenkova and Verma, 2014), [LibriSpeech](https://www.openslr.org/12) (Panayotov, Chen, Povey and Khudanpur, 2015) and [VOiCES](https://iqtlabs.github.io/voices) by SRI International and Lab41 (Richey and others, 2018). No recording is in it | CREMA-D: Open Database License 1.0; LibriSpeech and VOiCES: CC BY 4.0 |
| Her voice with feeling, recordings | `voice/chatterbox/voices/*.flac` | Spoken by Piper's [`en_US-libritts_r-medium`](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/libritts_r/medium) (speaker 0), trained on [LibriTTS-R](http://www.openslr.org/141/); the bright, sleepy and night recordings were changed from the first in pitch, speed and breath | CC BY 4.0 |
| The voice server's image (`ghcr.io/soullink9/lena-voice`) | Not in the repository: installed into the image by `voice/chatterbox/Dockerfile` | [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI, [PyTorch](https://pytorch.org/), NVIDIA's CUDA libraries, and the packages in `voice/chatterbox/requirements.txt`; its model is downloaded from [Resemble AI](https://huggingface.co/ResembleAI) at the first start | Chatterbox and its model MIT; PyTorch BSD; the CUDA libraries under [NVIDIA's CUDA licence](https://docs.nvidia.com/cuda/eula/index.html); each package's licence is in the image |
| three.js 0.188.0, the 3D engine for a figure of her | `android/app/src/main/assets/figure/engine/three.min.js`, its needed parts made into one file by `tools/figure/make_engine.sh` | [mrdoob/three.js](https://github.com/mrdoob/three.js) | MIT (copy in `assets/figure/engine/three-LICENSE.txt`) |
| TensorFlow Lite Micro audio front end | Ported in `android/app/src/main/java/.../MicroFrontend.java`; original C in `tests/app/frontend_check/vendor/` | [tensorflow/tflite-micro](https://github.com/tensorflow/tflite-micro) | Apache 2.0 (also shipped in the app as `assets/wakeword/licenses/tflite-micro-LICENSE.txt`) |
| KISS FFT (fixed point) | Ported in `MicroFrontend.java`; original C in `tests/app/frontend_check/vendor/` | [mborgerding/kissfft](https://github.com/mborgerding/kissfft) | BSD (shipped in the app as `assets/wakeword/licenses/kissfft-LICENSE.txt`) |
| Debloat package lists and descriptions | The lists at the end of `tools/devices/wall-display-debloat.sh` | [Universal Android Debloater Next Generation](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) | GPL-3.0 |
| Material Icons glyphs | `android/app/src/main/res/drawable/ic_glyph_*`, `ic_shortcut_*`, and the Apps and Settings icons in `android/app/src/main/assets/js/home_assistant.js`; the icons in `docs/One-Page-Guide.html` and its PDF | [google/material-design-icons](https://github.com/google/material-design-icons) | Apache 2.0 |

## Used by the app at build time (downloaded by Gradle, not stored here)

Google's Android Jetpack libraries (Compose, Material 3, WebKit, WorkManager, Glance, Media3), JetBrains' kotlinx.coroutines and Google's LiteRT, all Apache 2.0.

## Used alongside Lena (not included)

llama.cpp (MIT), the Gemma model (Gemma Terms of Use) or whichever model you choose, Home Assistant (Apache 2.0), Piper (MIT), Whisper (MIT), and the LinuxServer.io container images. Their licences apply to your use of them.

## Notes

- **"Hey Jarvis" is for non-commercial use only** (CC BY-NC-SA 4.0). Anyone distributing Lena commercially must remove it.
- J.A.R.V.I.S. is a character from Marvel's *Iron Man*; Lena is an original character, and this project isn't affiliated with Marvel, Google, Home Assistant or llama.cpp.
