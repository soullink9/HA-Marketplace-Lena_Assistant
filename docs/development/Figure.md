# Her 3D figure

[← Back to Development](Development.md)

Lena can have a body: a 3D model of her on a wall display that listens, thinks, talks, shows how she feels, dresses for the day, flies around or walks, sits on the dashboard's cards and points at what she's talking about. There's one of her in the house: she's on one display at a time, and goes from one to the next by herself. It's being tried out for future use, and it's off by default.

## Another model

The one that comes with Lena is `custom_components/lena/lena.glb`, made for her by this project's author in Blender, with [her outfits](#outfits) beside it in `custom_components/lena/outfits/`. The Blender files are thousands of times too heavy for a display and aren't in the repository: these are light versions of them, with the fine detail painted on. To use another model:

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
- See-through parts such as wings: alpha blending. To let her go [without her wings](#with-or-without-wings), put them in an object of their own with the custom property `part` = `wings`. Glass-like **transmission** makes a wall tablet draw everything twice.

A display draws her all day, so keep her light:

| | Comfortable | At most |
|---|---|---|
| File | 15 MB | 40 MB (a bigger one is refused, and Home Assistant's log says so) |
| Triangles, with what she wears | 60,000 (the one that comes with Lena has 273,000 to 330,000) | |
| Textures | 2048 x 2048 | |

### Animations

What she holds in some of them (a cup, a book) belongs in the same file. Let an action scale it to 0 while it isn't in her hands: at that size it isn't drawn, so it costs nothing.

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
| `SitDown`, `Sit`, `StandUp` | On the top of a card. `Sit` loops, and the other two lead into it and out of it. The edge she sits on is taken to be under her knees (bones called `shin`, `calf`, `knee` or `lowerleg`). To look up at the photos on the screen saver she turns the bones called `chest`, `neck` and `head`. On the clock she lifts her lower wings (`lower_scapula_L`, `lower_scapula_R`) and her skirt (`skirt…`) off the digits. |
| `PointLeft`, `PointRight`, `PointUp`, `PointDown` | At the card she's talking about, and now and then at another |
| `Greeting`, `Curtsy`, `Nod`, `ShakeHead`, `Shrug`, `Laugh`, `Cheer`, `Startled`, `Wink`, `Twirl` | With her words ("Good morning", "Sorry, I couldn't"), or when something happens |
| `LookLeft`, `LookRight`, `Yawn` | Now and then, while nobody needs her |
| `Wave`, `Goodbye` | Hello and goodbye when she comes and goes by herself. Without them it's `Greeting`. Those shows also use some of the motions above. |
| `WakeUp` | Somebody talks to her while she's asleep: a stretch and a yawn, about 3 seconds. The app gets her up from lying at the same time, so it starts and ends standing, and it's cut short when she speaks. Without it, it's `Yawn`. |

The model that comes with Lena has 119 animations. The app also uses these, and does something else without them:

| Name | When | Without it |
|---|---|---|
| `Walk`, `Run`, `Tiptoe`, `Jump`, `Climb` | Getting around [without wings](#with-or-without-wings). Each loops in place, and `Climb` faces what she climbs. | It's drawn as a flight |
| `SitListening`, `SitThinking`, `SitTalking`, `SitLaugh` | The same as standing, on a card | She sits as she does |
| `LieDown`, `Sleep`, `SleepStir` | On the night clock | Lying down is made from `Idle` with the bones that `ASLEEP` in `figure.js` names |
| `CoverEars`, `Push` | At a ringing timer | Made from the bones in `FUSSES` |
| `Giggle`, `Clap`, `BlowKiss`, `OfferHug`, `HandOnHeart`, `HeartHands`, `EyeRoll`, `Shush`, `TapWrist` | With her words | The nearest of the others, or only an expression |
| `Dance`, `Read`, `Drink`, `Preen`, `PlayWithHair`, `HairFlip`, `Butterfly`, `FairyDust`, `Peekaboo`, `Stretch`, `Dust` and more in `FigureActs.kt` | Now and then, while nobody needs her | She leaves it out |

An animation can bring its own expression, timed with the motion: then that one shows instead of the one for her feeling.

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

### Outfits

A model can keep its clothes in files of their own, so a display only downloads and draws what she wears today. It says so with the custom property `wears` = `outfits` on its first object, and has no clothes itself: it's never shown until it has something on. Each outfit is a `.glb` in the folder `outfits` beside the model, named after it (`fairy-dress.glb`), and made on the model's own joints by the same names. It can bring joints of its own, for what hangs on her. `<configuration folder>/lena/outfits` works too: one there goes over the one with the same name.

A point's color is the cloth's. Its alpha is how much of it is metal, or how much one sees of it, as the material's custom property `alpha` says (`metal` or `seen`), so gold thread and stones need no pictures.

Skin that an outfit covers in every pose can still come through where the two bend differently, such as her shoulders under a tee with her arms up. Make that skin an object of its own in the model, with the custom property `part` (`shoulders`, say). An outfit whose first object has `covers` = `["shoulders"]` then leaves it out while it's on.

### What moves by itself

Hair, skirts and hanging jewels are worked out live (`sway.js`), so they also answer to her turning, flying and sitting down. A joint that hangs has the custom property `sway`:

| | |
|---|---|
| `length`, or `tail` | How long it is, or where its end is, in meters |
| `stiff` | How strongly it goes back to the way it was made, 0 to 1 |
| `drag` | How soon it comes to rest, 0 to 1 |
| `fall` | How much gravity pulls at it |
| `radius` | How thick it is, in meters, when it meets her body |
| `hits` | What of her is in its way: `hair` or `skirt` |

A skirt that has slid off beside a leg may hang there, and being pushed out of her legs or the seat gives cloth no speed. Without either, it never comes to rest while she sits.

Her hands and wrists (`forearm` to `f_middle.03`) aren't in a skirt's way either, or it would tremble against her fingers. Where one lies on it, only what's seen of the cloth goes in under it, softly.

At an inch tall, a texture with fine strands of hair averages out to one flat color, and she looks as if she wore a cap. Give her fewer, wider strands that are real shapes, each with its own tint (vertex colors). Under them she needs a scalp in the color of her hair, or skin shows between them.

## Trying a model on a computer

```sh
python3 tools/figure/preview.py lena.glb            # opens it in your browser, with a button for everything she does and feels
python3 tools/figure/preview.py lena.glb --check    # only says what's missing or too heavy
```

Her outfits and her wings have buttons too. It needs only Python, draws with the app's own code, and reads the file again on every reload, so export over the same file and reload. `tools/figure/stand_in.py` makes a plain gray mannequin with every animation and expression, in Blender's Python (`pip install bpy`), for trying the app without a real model. It isn't in the app, and isn't meant to be her.

To see it in the app, put the file in Home Assistant's `lena` folder and wait a minute.

## How it works

| Part | What it does |
|---|---|
| `custom_components/lena/figure.py` | Finds the model, refuses a file that isn't a whole `.glb`, and serves it at `/api/lena/figure`, to those who may use Lena |
| `figure` in `/api/lena/context` | The version of a model that's whole as it is, or null. It's made from what's in the file, so the app downloads it again when that changes, and only then: not after every update of Lena. She stays as she was until the new one is there. |
| `dressed` in `/api/lena/context` | The same for a model with outfits: its version, what she wears now and that outfit's version, or null. It's apart from `figure` because an older app only knows that one, and would show her without her clothes. |
| `custom_components/lena/wardrobe.py` | [What she wears](#what-she-wears). The outfits are at `/api/lena/figure/outfit/<name>`. |
| `custom_components/lena/looks.py` | [What she knows of her looks](#what-she-knows-of-her-looks) |
| `custom_components/lena/whereabouts.py` | Which display she's on, for the whole house, at `/api/lena/figure/where` ([One of her](#one-of-her)) |
| `FigureWhere.kt` | Whether she's on this display: says what's going on here, and has her come and go as Home Assistant says |
| `FigurePage.kt` | The page she's drawn on, as fine as the screen is, less what she's behind |
| `Figure.kt` | Where on the screen she is: her perches, the cards she can sit on, how she flies, her mouth, and when a device gives up. Plain Kotlin, checked by `tests/app/figure_check`. |
| `FigureActs.kt` | What she does with her hands and face: with her words, when something happens, and by herself. Also which card she's talking about, and the order in which it goes through everything she can do. Plain Kotlin, checked the same way. |
| `FigureTravel.kt` | How she comes in and goes out by herself: a show each time ([Coming and going](#coming-and-going)). Plain Kotlin, checked the same way. |
| `FigureNooks.kt` | Where on a screen she can hide, and what she does there ([Hiding on the screen](#hiding-on-the-screen)). Plain Kotlin, checked the same way. |
| `FigureWays.kt` | How she gets from one place to another without wings: which parts she walks, hops and climbs. Plain Kotlin, checked the same way. |
| `FigureShow.kt`, `FigureCaption.kt` | Downloads the model and shows her: one see-through web page in a layer over the wall display, the screen for talking to her and a ringing timer, handed from one to the other. Touches and the remote go through to what's under it. |
| `window.lena.cards` in `assets/js/home_assistant.js` | Where the dashboard's cards are and what's written on them, twice a second while she's there. It stays in the app. |
| `assets/figure/figure.js` | Draws her with three.js: animations, expressions, blinking, hovering. Also what the preview uses. `wardrobe.js` puts her clothes on, and `sway.js` moves what hangs. |
| `assets/figure/faces.json` | Which expressions make up each feeling. `tools/check.py` compares it with `feelings.yaml`. |
| `assets/figure/engine/three.min.js` | The parts of [three.js](https://threejs.org/) she needs, made by `tools/figure/make_engine.sh`. It's in the app, so nothing is fetched from the internet. |

- **Where on the screen she is.** She's 1.1 inches tall on every device (`FigureStage.TALL`), which takes knowing how big the screen is: what someone chose, else what the device says when that can be right, else a guess, 55 inches for a TV (`ScreenInches`). On the wall display she stands or hovers at the sides or sits on a card, where she's in front of the least, and goes somewhere else every four minutes. She goes along when the card under her shifts a little. When it moves away or goes, she gets up at once and sits down on another once the page is still. When someone taps what's behind her, she gets out of the way. She only acts: she never presses anything, and every tap goes to what's under her.
- **Talking to her.** She stays where she is and talks from there, and the words keep to the other side of the screen. The **Orb** look is a dark screen around her logo, which would hide the dashboard she's on, so with her there it's **Subtitles** instead. On a phone held upright there's no room beside her, so she goes above the words.
- **On the screen saver** she keeps off what's written there: `Modifier.written()` tells her where the time, the date and the rest are. With photos she sits on the bottom edge of the screen with her back to the room and her head up toward the middle of the picture, and looks it over from side to side now and then (`watch` and `along` in `figure.js`). She stays in that seat for as long as the photos last. On the clock she sits on one end of the time, by turns the right and the left, with her legs hanging beside the digits, and glides along when the clock drifts (`FigureStage.onClock`, `perched` in `figure.js`). She sits on the digits themselves, whose outline the clock tells her (`Digits`): on a TV one is bigger than she is, so on an 8 she sits as far in as it takes to have something under her. On the night clock she lies on top of the time, asleep and as dim and warm as the digits, until someone talks to her. All that goes for the wall display's own screen saver, for display mode, and for Android's (`LenaDream`), which a TV box uses when Lena isn't its home screen.
- **When a timer or an alarm rings** she flies to the stopwatch and stands beside it, off the words and the buttons (`FigureStage.atAlarm`). She holds her ears while it rattles, pushes its button when she can reach it, and points at Stop in between. Pushing stops nothing: that's still for you to do. Where there's no room beside it, she isn't there.
- **When someone wakes her** by talking to her, she stretches and yawns on her way up, while she listens already. Woken from another display she's quick to leave it, and does that where she arrives (`woken` in `whereabouts.py`). What she says and hears doesn't wait for it, and a ringing alarm gets no yawn.
- **On a TV she has few dots.** A TV box draws its apps at 1080p, also on a 4K TV, and Android makes that picture bigger: at 1.1 inches on 55 that's 45 dots from head to toe. A surface of its own can have every dot of the TV, which is how a 4K film gets them. So on a 4K TV her page is laid out twice as big and drawn onto one (`FigurePage`, `Dots.finer`), and she has 90, on an 8K one 180. Her size stays the same. Everywhere she's drawn with twice the screen's dots both ways, up to four per point, and less on a display that can't keep up (`keepUp`). Her colors and her face are the model's own at every size.
- **When she's out of sight on her own display:** during a call, a story, a game, typing, the apps list and while you show her something.
- **What she's talking about** is the card with the longest name on it that's in the sentence she's saying. Timers and alarms are at the top of the wall display, so for those she points up.
- **Her mouth** follows the sound that comes out of the speaker at that moment. When a Home Assistant speaker says it, or the phone's own voice, the app can't hear the sound and moves her mouth on its own. Whether it's an "ee", an "oo" or an "mm" is told from how high or low the sound is, which is a guess that's good enough at her size.
- **The dashboard comes first.** Android runs all of an app's web views on one thread, so time spent on her is taken from the dashboard behind her. She's drawn at most 30 times a second, 20 while she's resting, and never for more than a quarter of the time. A display that still can't keep up draws her less sharp, then less often (where she's small anyway, as on a TV, only less often). On an emulated tablet without a graphics chip, touches got lost before this rule and all arrived with it.
- **A model a device can't take** is given up after three crashes in a row, and one that can't be read at once. The log says why, and a new model starts over.

## What she wears

Home Assistant decides, once for all displays, and she changes with a twirl when someone's there to see it. The first of these that fits:

| When | What |
|---|---|
| At night, and while she's asleep | Pajamas |
| New Year's Eve and New Year's Day, Valentine's Day, St. Patrick's Day, Easter, Halloween, December 24 and 25 | That holiday's dress |
| Thanksgiving, where Lena knows the day; Memorial Day and Independence Day with the United States as the country in Home Assistant | That holiday's dress |
| Something with swimming, a pool, the beach or the ocean is on one of the house's calendars today | What she swims in |
| One day in four from March to May, June to August and September to November (half a year later south of the equator) | Woodland, Sunburst and Forest |
| Every other day | Her fairy dress |

The calendars are looked at every 15 minutes. "Carpool" or "pool guy" doesn't count as swimming (`SWIM` in `wardrobe.py`). An outfit that isn't there is passed over. The rules are checked by `tests/home-assistant/tests/test_wardrobe.py`.

## With or without wings

She can have her wings on or leave them off, on each display. Without them she doesn't fly: she stands at the bottom of the screen, walks along it (or runs when there's a hurry), climbs up to a card to sit on it, and hops down again. The shows in which she flies in or out are left out, and nothing hovers.

## What she knows of her looks

Ask her what she looks like or what she's wearing, and she tells you what's really on the screen: her hair, her wings or that she's left them off, the outfit and why she has it on today (`looks.py`). While she isn't switched on for any display, nothing is said to her about looks, so she has no body.

- **She has one body in the whole house.** Asked in the office while she's on the kitchen display, or on a phone she isn't switched on for, she still knows what she looks like, and says that she's in the kitchen. While she hides in hide and seek, she isn't told where she is.
- **It's what the displays were last told she wears,** so it changes with her outfit, about a minute later at most. Each display says with its sync whether she's switched on there, has her wings, and has a second one of her that always stays.
- **She can't change on request,** and says so. What she wears goes by the day.
- **The words are written by hand,** in `HERSELF` and `CLOTHES`. Another look for the model that comes with Lena, or another outfit beside it, needs new ones: `tests/home-assistant/tests/test_looks.py` fails while an outfit has none. Your own model or outfit in the configuration folder isn't described: she says that she doesn't know it in detail, and of an outfit she knows the file's name.

## Coming and going

When she goes from one display to another by herself, she makes a bit of a show of it, another one each time:

| Coming in | Going out |
|---|---|
| Her head pops in from the side, she looks around, spots you, waves and comes in | Waves, leaves, and pops back in for one more look and a wink |
| Her eyes come up over the bottom edge, look left and right and duck, and she jumps up beside there | Waves while she goes down like an elevator |
| Sneaks in backward, looks over her shoulder, and is startled to see you | Crouches, rattles and takes off like a rocket |
| Hangs in upside down from the top, waves, and flips onto her feet | Cartwheels out |
| Cartwheels in, and is dizzy for a moment | Runs into the edge of the screen, shakes it off and slips out |
| Flies in too fast, right out the other side, and looks back in | |

- A show is a list of beats: where she gets to and how fast, how all of her is turned, and a motion and an expression by name. Distances are in her own size, so it looks the same on every screen. The page turns her as a whole and moves her head (`strike` in `figure.js`), so a show needs nothing of a model but its motions, and leaves out those it doesn't have.
- **Nobody waits for it.** It takes two to six seconds, and only happens while nobody needs her. When someone talks to her, there or on another display, it's over at once. While she's on her way out, the display keeps asking Home Assistant, which tells it so (`leaving` in `whereabouts.py`), and the next display gets her only once she's out.
- **Called to another display,** she's quick, but doesn't just vanish: she darts off to the side, shoots up or drops down, and is gone in 380 ms. On the other display she comes in the same kind of way within half a second, and stretches and yawns there if she was asleep. What she hears and says goes on meanwhile (`Dash` in `FigureTravel.kt`).
- On a screen saver she keeps to the ones at the edge of the screen, tired or at night she leaves out the acrobatics, and asleep she just fades. Coming to a display to hide there, she slips in.
- Going through everything she can do ends with all of them.

## Hiding on the screen

In hide and seek she isn't just there on the display she hid on, she's hidden (`FigureNooks.kt`):

| Where | How |
|---|---|
| At the left or the right edge | Leaning in from outside, with only a bit of her to be seen |
| At the bottom | The top of her head and the tips of her wings |
| At the top | The same, upside down |
| Behind a card | The same, over its top edge |
| Behind the time on the clock | The same, over a digit; on a TV, where a digit is bigger than she is, only where its top is about level |

- Every few seconds she peeks out, looks one way and the other, and ducks. After about a minute she's off to another nook of the same screen, so in a home with few displays she's still something to look for.
- A touch on her finds her: she jumps out and cheers. One close by that misses makes her duck, and she's back after a moment. On the screen saver, which takes the first touch to wake the display, that touch counts too.
- She's really behind the card or the digits: everything below their tops is left out of her picture (`cover` in `FigurePage.kt` and `FigureShow.kt`), so nothing is drawn over them. She goes along when the card or the clock moves a little.
- On a screen saver she doesn't peek out in front of what's written there. On the night clock she's as dim as the digits, and awake.

## One of her

She's one person, so she's on one display at a time, out of all those she's switched on for. Home Assistant decides which (`whereabouts.py`); a display only draws her while it has been told that she's there. Both sides need the version that knows this: a display with an older app draws her on its own, and one that finds an older integration doesn't show her.

**Never on two.** Every display keeps one request open that says what's going on there, and it's answered the moment something changes. An answer gives a display Lena for 10 seconds, counted from when it asked, so its time is always over before Home Assistant thinks it is. To go somewhere else, she first leaves the display she's on; the other gets her only once the first has said that she's gone, or, when it lost its connection, once its time is up. After Home Assistant started nobody gets her for those 10 seconds, unless a display says that it still has her.

**Where she goes,** the first of these that applies:

| | Where | For how long |
|---|---|---|
| She's hiding, in a game of [hide and seek](../home-assistant/Integration.md#hide-and-seek) | While they count, a few displays to look for a spot, then the one she hides on, whatever goes on elsewhere: coming to whoever asks for a hint would give her away | Until she's found, or the game is over some other way. Then she stays 2 minutes. |
| Something's happening on a display: someone talks to her there, she speaks, a timer rings, its camera is on her or on a call | There, at once: she's off [in one quick move](#coming-and-going), in under half a second | Until all of it is over. A second display waits its turn, and she goes there afterward if it's still busy. |
| An announcement or an alarm on several displays | One of them, in a room with someone in it | Until it's over |
| It just ended | She stays | 2 minutes |
| She's asleep | A bedroom with someone in it, else another room with someone in it, else an empty bedroom, else anywhere | She follows once someone has been in the other room for 5 minutes. With people in two bedrooms she stays. |
| By day | Always another room. Half of the time one with someone in it, if there's one besides hers, else exploring. Rooms she hasn't been in for a while are likelier, up to three hours back. In a room with a tablet and a TV it's the tablet 9 in 10 times, and so it is between empty rooms with one and with the other. | 15 to 45 minutes with someone who's there when she comes, 6 to 20 alone |

- By day she lives there too, rather than following anyone around: she keeps you company, wanders off through the house, and looks in again. Someone who walks out leaves her where she is until she feels like going. In simulated days with one person at home she's with them about half of the time, and in sight within ten minutes after one in four of their moves to another room, some of that by chance.
- In hide and seek she hides where she can be seen when she's switched on for displays in two rooms or more besides the one she's asked in, or for all there are. Touching her there finds her, also if it's just beside her (`caught` in `Figure.kt`, `hiding` in the answer to a display). With fewer she'd always be in the same place, so then she picks among all displays, as in a home without her figure, and is only to be seen when it's one of hers.
- **While they count, she looks for a spot.** She flies from one display to another, comes in, looks around, tries an edge of the screen and shakes her head: up to five displays, about four seconds each (`looking` in the answer to a display). Peeking doesn't help. The displays and their order are drawn by lot and have nothing to do with where she'll hide, which can be one she has looked at, the last one too, or another. She does the same on each, and in between she's nowhere for a moment. After 22 seconds at most she's in her hiding place.
- What she says and hears never waits for her figure. The display you talk to answers, whether she's there yet or not.
- She only goes to displays that are on and could show her right now. No screen is turned on for her.
- On a phone she's there only while something happens on it, because a phone is with someone rather than in a room.
- Which rooms have someone in them comes from the same sensors as everything else she does by room. The bedrooms are the ones chosen in Configure. Where there's only a motion sensor, someone lying still counts as gone.

The rules are checked by `tests/home-assistant/tests/test_whereabouts.py`, which also runs a house of displays through thousands of random moments, with requests that get lost or come late and Home Assistant restarting, and looks for a second one of her at every step.
