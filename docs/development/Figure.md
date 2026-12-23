# Her 3D figure

[← Back to Development](Development.md)

Lena can have a body: a 3D model of her that flies around the screen, listens, thinks, talks and shows how she feels. There's no such model yet, so nothing in the app, Home Assistant or the user guides mentions it. Everything around it is built and waiting. Once a model file is in place, every display that runs the Lena app picks it up within about a minute, and **Settings → How she looks and sounds → Lena in 3D** appears, switched off.

## Dropping a model in

One file, named exactly `lena.glb`, in one of two places:

| Where | For whom |
|---|---|
| `lena/lena.glb` in Home Assistant's configuration folder (next to `configuration.yaml`; make the `lena` folder) | Your own home. It stays when Lena is updated, and wins over the other. |
| `custom_components/lena/lena.glb` in this repository | Everybody who installs Lena, with the next release. |

Nothing has to be restarted. A new file over the old one is picked up the same way; taking the file away makes the switch disappear again.

It has to be a 3D model that can move. A finished picture or video from Blender can't be used, because she has to turn, blink and move her mouth to her own voice as it happens.

## What the model needs

Only the first part is a must. Whatever else is missing is made up for: the nearest animation is used, and hovering, leaning and nodding are done by the app.

### The file

- One **glTF Binary** file (`.glb`), glTF 2.0, with its textures inside. In Blender: **File → Export → glTF 2.0**, Format **glTF Binary**, and tick **Animation**, **Shape Keys** and **Skinning**.
- No compression (Draco, Meshopt or KTX2 textures): the decoders aren't in the app. Leave **Compression** off.
- She faces the front view in Blender (Numpad 1). Any size and place will do; she's centered and scaled to fit. Put her in a pose that shows how much room she takes, wings included, since that's what is measured.
- No cameras, lights or background: the app brings its own light and draws her over the screen.
- See-through parts such as wings: alpha blending. Glass-like **transmission** makes a wall tablet draw everything twice.

A display draws her all day, so keep her light:

| | Comfortable | At most |
|---|---|---|
| File | 15 MB | 40 MB (a bigger one is refused, and Home Assistant's log says so) |
| Triangles | 60,000 | |
| Textures | 2048 x 2048 | |

### Animations

Each is an action of its own that loops without a jump. Case, spaces and an armature's name in front (`Armature|Idle`) don't matter.

| Name | When | Without it |
|---|---|---|
| `Idle` | Resting on the edge of the screen. The most important one. | She only hovers |
| `Listening` | Someone is talking to her | Idle, leaning toward them |
| `Thinking` | Working on an answer | Idle, looking around |
| `Talking` | Speaking | Idle, nodding with her words |
| `Flying` | On her way across the screen. She's turned the way she flies by the app, so animate it facing the front. | Idle, leaning into the flight |

There can also be one for a feeling, played while she's resting: by one of the expressions below (`Sleepy`, `Annoyed`), or by any of her feelings' own names in [feelings.yaml](../../custom_components/lena/feelings.yaml) (`Grumpy`, `Delighted`).

### Expressions

Shape keys, on any of her meshes. A key with the same name on several meshes (face, lashes, teeth) moves them together.

| Name | What it does |
|---|---|
| `MouthOpen` | Opens with her voice while she speaks. The most important one. |
| `Blink` | Both eyes shut; the app blinks for her |
| `Happy`, `Sad`, `Annoyed`, `Worried`, `Sleepy`, `Smug`, `Curious` | Her moods. All her feelings are made from these seven ([faces.json](../../android/app/src/main/assets/figure/faces.json) says how). |

- A key named after a feeling itself, such as `Grumpy` or `Wistful`, is used for that feeling instead of the mix.
- A face with **ARKit**'s 52 blend shapes (`jawOpen`, `eyeBlinkLeft`, `mouthSmileLeft` and so on) works as it is.
- The app sets these keys itself, so an animation shouldn't move them. Other shape keys are the animation's own.

## Trying a model on a computer

```sh
python3 tools/figure/preview.py lena.glb            # opens it in your browser, with a button for everything she does and feels
python3 tools/figure/preview.py lena.glb --check    # only says what's missing or too heavy
```

It needs only Python, draws with the app's own code, and reads the file again on every reload, so export over the same file and reload. `tools/figure/stand_in.py` makes a plain gray mannequin with every animation and expression, in Blender's Python (`pip install bpy`), for trying the app without a real model. It isn't in the app, and isn't meant to be her.

To see it in the app, put the file in Home Assistant's `lena` folder, wait a minute, and switch her on.

## How it works

| Part | What it does |
|---|---|
| `custom_components/lena/figure.py` | Finds the model, refuses a file that isn't a whole `.glb`, and serves it at `/api/lena/figure`, to those who may use Lena |
| `figure` in `/api/lena/context` | The model's version, or null while there's none. It changes with the file, so the app knows to download it again. |
| `Figure.kt` | Where she is, how she flies, how far her mouth opens, and when a device gives up. Plain Kotlin, checked by `tests/app/figure_check`. |
| `FigureShow.kt` | Downloads the model and shows her: one see-through web page in a layer over the wall display and the screen for talking to her, handed from one to the other. Touches and the remote go through to what's under it. |
| `assets/figure/figure.js` | Draws her with three.js: animations, expressions, blinking, hovering. Also what the preview uses. |
| `assets/figure/faces.json` | Which expressions make up each feeling. `tools/check.py` compares it with `feelings.yaml`. |
| `assets/figure/engine/three.min.js` | The parts of [three.js](https://threejs.org/) she needs, made by `tools/figure/make_engine.sh`. It's in the app, so nothing is fetched from the internet. |

- **Where she is.** On the wall display she rests at the edges and flies to another spot every four minutes. While you talk to her she's bigger, beside her words. She's away during the screen saver, a story, typing, the apps list and while you show her something.
- **Her mouth** follows the sound that comes out of the speaker at that moment. When a Home Assistant speaker says it, or the phone's own voice, the app can't hear the sound and moves her mouth on its own.
- **The dashboard comes first.** Android runs all of an app's web views on one thread, so time spent on her is taken from the dashboard behind her. She's drawn at most 30 times a second, 20 while she's resting, and never for more than a quarter of the time. A display that still can't keep up draws her less sharp, then less often. On an emulated tablet without a graphics chip, touches got lost before this rule and all arrived with it.
- **A model a device can't take** is given up after three crashes in a row, and one that can't be read at once. The setting says so, the log says why, and switching it on again or a new model starts over.

## When she goes public

With a model that's meant for everyone, also:

- put it at `custom_components/lena/lena.glb`, with its license in THIRD_PARTY_NOTICES.md;
- describe **Lena in 3D** in the [app guide](../app/How-It-Works.md#settings) and `figure` in the [integration](../home-assistant/Integration.md) page, and put both in the changelog;
- try it on a real wall tablet and an Nvidia Shield for a day, looking at how warm they get and how smooth the dashboards stay;
- decide whether the switch should start on: `Settings.figure` in `Prefs.kt`, with an entry in `tools/defaults.py`.
