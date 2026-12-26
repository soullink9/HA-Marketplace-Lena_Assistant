# Her 3D figure

[← Back to Development](Development.md)

Lena can have a body: a 3D model of her on a wall display that listens, thinks, talks, shows how she feels, flies around, sits on the dashboard's cards and points at what she's talking about. It's being tried out for future use, and it's off by default.

## Another model

The one that comes with Lena is `custom_components/lena/lena.glb`, made for her by this project's author. To use another:

One file, named exactly `lena.glb`, in one of two places:

| Where | For whom |
|---|---|
| `lena/lena.glb` in Home Assistant's configuration folder (next to `configuration.yaml`; make the `lena` folder) | Your own home. It stays when Lena is updated, and wins over the other. |
| `custom_components/lena/lena.glb` in this repository | Everybody who installs Lena, with the next release. Someone else's work also needs its license in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). |

Nothing has to be restarted: every display picks a new file up within about a minute. Taking your own away brings back the one that comes with Lena.

It has to be a 3D model that can move. A finished picture or video from Blender can't be used, because she has to turn, blink and move her mouth to her own voice as it happens.

## What the model needs

Only the first part is a must. Whatever else is missing is made up for or left out: the nearest animation is used, and hovering, leaning and nodding are done by the app.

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
| `Idle` | Nobody needs her. The most important one. | She only hovers |
| `Listening` | Someone is talking to her | Idle, leaning toward them |
| `Thinking` | Working on an answer | Idle, looking around |
| `Talking` | Speaking | Idle, nodding with her words |
| `Flying` | On her way across the screen. She's turned the way she flies by the app, so animate it facing the front. | Idle, leaning into the flight |

These are played once, so each starts and ends in the pose of `Idle`. Left and right are the viewer's. Without one, she leaves it out.

| Name | When |
|---|---|
| `TakeOff`, `Land` | Before and after a flight, when there's no hurry |
| `SitDown`, `Sit`, `StandUp` | On the top of a card. `Sit` loops, and the other two lead into it and out of it. The edge she sits on is taken to be under her knees (bones called `shin`, `calf`, `knee` or `lowerleg`). To look up at the photos on the screen saver she turns the bones called `chest`, `neck` and `head`. On the clock she lifts her lower wings (`lower_scapula_L`, `lower_scapula_R`) and her skirt (`skirt…`) off the digits. She needs no motion for lying asleep: that pose is made from `Idle` with the bones `ASLEEP` in `figure.js` names (`thigh_01_L`, `shin_01_L`, `upper_arm_01_L`, `scapula_L` and so on). |
| `PointLeft`, `PointRight`, `PointUp`, `PointDown` | At the card she's talking about, and now and then at another |
| `Greeting`, `Curtsy`, `Nod`, `ShakeHead`, `Shrug`, `Laugh`, `Cheer`, `Startled`, `Wink`, `Twirl` | With her words ("Good morning", "Sorry, I couldn't"), or when something happens |
| `LookLeft`, `LookRight`, `Yawn` | Now and then, while nobody needs her |

There can also be one for a feeling, played while nobody needs her: by one of the expressions below (`Sleepy`, `Annoyed`), or by any of her feelings' own names in [feelings.yaml](../../custom_components/lena/feelings.yaml) (`Grumpy`, `Delighted`).

### Expressions

Shape keys, on any of her meshes. A key with the same name on several meshes (face, lashes, teeth) moves them together.

| Name | What it does |
|---|---|
| `MouthOpen` | Opens with her voice while she speaks. The most important one. |
| `Blink` | Both eyes shut; the app blinks for her |
| `Happy`, `Sad`, `Annoyed`, `Worried`, `Sleepy`, `Smug`, `Curious` | Her moods. All her feelings are made from these seven ([faces.json](../../android/app/src/main/assets/figure/faces.json) says how). |
| `MouthWide`, `MouthRound`, `MouthPress`, `MouthSmile` | "ee", "oo" and "mm" while she speaks, and a smile while she does it in a good mood |
| `Surprised`, `Afraid`, `Disgusted`, `Contemptuous`, `Shy`, `Tender`, `Determined`, `Angry` | For a moment, with her words or when something happens |

- A key named after a feeling itself, such as `Grumpy` or `Wistful`, is used for that feeling instead of the mix.
- A face with **ARKit**'s 52 blend shapes (`jawOpen`, `eyeBlinkLeft`, `mouthSmileLeft` and so on) works as it is.
- The app puts her face together from her mood, her mouth and blinking. An animation can move these keys too (a wink in `Wink`): that goes on top.

## Trying a model on a computer

```sh
python3 tools/figure/preview.py lena.glb            # opens it in your browser, with a button for everything she does and feels
python3 tools/figure/preview.py lena.glb --check    # only says what's missing or too heavy
```

It needs only Python, draws with the app's own code, and reads the file again on every reload, so export over the same file and reload. `tools/figure/stand_in.py` makes a plain gray mannequin with every animation and expression, in Blender's Python (`pip install bpy`), for trying the app without a real model. It isn't in the app, and isn't meant to be her.

To see it in the app, put the file in Home Assistant's `lena` folder and wait a minute.

## How it works

| Part | What it does |
|---|---|
| `custom_components/lena/figure.py` | Finds the model, refuses a file that isn't a whole `.glb`, and serves it at `/api/lena/figure`, to those who may use Lena |
| `figure` in `/api/lena/context` | The model's version, or null while there's none. It changes with the file, so the app knows to download it again. She stays as she was until the new one is there. |
| `Figure.kt` | Where she is: her perches, the cards she can sit on, how she flies, her mouth, and when a device gives up. Plain Kotlin, checked by `tests/app/figure_check`. |
| `FigureActs.kt` | What she does with her hands and face: with her words, when something happens, and by herself. Also which card she's talking about, and the order in which it goes through everything she can do. Plain Kotlin, checked the same way. |
| `FigureShow.kt`, `FigureCaption.kt` | Downloads the model and shows her: one see-through web page in a layer over the wall display, the screen for talking to her and a ringing timer, handed from one to the other. Touches and the remote go through to what's under it. |
| `window.lena.cards` in `assets/js/home_assistant.js` | Where the dashboard's cards are and what's written on them, twice a second while she's there. It stays in the app. |
| `assets/figure/figure.js` | Draws her with three.js: animations, expressions, blinking, hovering. Also what the preview uses. |
| `assets/figure/faces.json` | Which expressions make up each feeling. `tools/check.py` compares it with `feelings.yaml`. |
| `assets/figure/engine/three.min.js` | The parts of [three.js](https://threejs.org/) she needs, made by `tools/figure/make_engine.sh`. It's in the app, so nothing is fetched from the internet. |

- **Where she is.** She's 1.1 inches tall on every device (`FigureStage.TALL`), which takes knowing how big the screen is: what someone chose, else what the device says when that can be right, else a guess, 55 inches for a TV (`ScreenInches`). On the wall display she stands or hovers at the sides or sits on a card, where she's in front of the least, and goes somewhere else every four minutes. She goes along when the card under her shifts a little. When it moves away or goes, she gets up at once and sits down on another once the page is still. When someone taps what's behind her, she gets out of the way. She only acts: she never presses anything, and every tap goes to what's under her.
- **Talking to her.** She stays where she is and talks from there, and the words keep to the other side of the screen. The **Orb** look is a dark screen around her logo, which would hide the dashboard she's on, so with her there it's **Subtitles** instead. On a phone held upright there's no room beside her, so she goes above the words.
- **On the screen saver** she keeps off what's written there: `Modifier.written()` tells her where the time, the date and the rest are. With photos she sits on the bottom edge of the screen with her back to the room and her head up toward the middle of the picture, and looks it over from side to side now and then (`watch` and `along` in `figure.js`). She stays in that seat for as long as the photos last. On the clock she sits on one end of the time, by turns the right and the left, with her legs hanging beside the digits, and glides along when the clock drifts (`FigureStage.onClock`, `perched` in `figure.js`). On the night clock she lies on top of the time, asleep and as dim and warm as the digits, until someone talks to her. All that goes for the wall display's own screen saver, for display mode, and for Android's (`LenaDream`), which a TV box uses when Lena isn't its home screen.
- **When a timer or an alarm rings** she flies to the stopwatch and stands beside it, off the words and the buttons (`FigureStage.atAlarm`). She holds her ears while it rattles, pushes its button when she can reach it, and points at Stop in between. Pushing stops nothing: that's still for you to do. Holding her ears and pushing need no motion from the model either (`FUSSES` in `figure.js`). Where there's no room beside it, she isn't there.
- **When she's away:** during a story, a game, typing, the apps list and while you show her something.
- **What she's talking about** is the card with the longest name on it that's in the sentence she's saying. Timers and alarms are at the top of the wall display, so for those she points up.
- **Her mouth** follows the sound that comes out of the speaker at that moment. When a Home Assistant speaker says it, or the phone's own voice, the app can't hear the sound and moves her mouth on its own. Whether it's an "ee", an "oo" or an "mm" is told from how high or low the sound is, which is a guess that's good enough at her size.
- **The dashboard comes first.** Android runs all of an app's web views on one thread, so time spent on her is taken from the dashboard behind her. She's drawn at most 30 times a second, 20 while she's resting, and never for more than a quarter of the time. A display that still can't keep up draws her less sharp, then less often. On an emulated tablet without a graphics chip, touches got lost before this rule and all arrived with it.
- **A model a device can't take** is given up after three crashes in a row, and one that can't be read at once. The log says why, and a new model starts over.
