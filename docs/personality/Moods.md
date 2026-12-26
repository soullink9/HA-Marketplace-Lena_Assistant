# Her feelings

[← Back to her personality](Personality.md)

Lena's feelings change for real reasons: the time of day, the weather, people coming and going, something in the house going wrong, and how people treat her. The **Lena** integration in Home Assistant keeps them, in three layers:

| Layer | Lasts | Moved by |
|---|---|---|
| **Mood** | Hours | Her own drift through the day, the weather, an empty or full house, special days |
| **Energy** | Follows her day | Waking up, the day, bedtime |
| **Moment** | A few minutes | Something that just happened: someone came home, a leak, a thank-you, an insult |

Mood and Moment come with a **reason**, so she knows *why* she feels that way and can mention it naturally ("this rain has me in a mood"). A mood's reason is kept true: "It just started raining" becomes "It's raining." after an hour, and one that's stopped being true is dropped, while the mood itself lingers. "The house is empty" goes the moment someone's home, a reason about the weather once it's been different for a quarter of an hour, and the rest are checked every hour.

## Only the current feeling reaches her

Every feeling has a description in `feelings.yaml`, in the integration's folder: what's going on inside her and how it sounds. When she's asked something, the integration includes just her current mood, energy and moment, so she's never distracted by the other twenty feelings she isn't having. It looks like this:

```
## How you feel right now
Mood: Grumpy. Out of sorts with a short fuse. Shorter replies, audible eye-rolling, muttered
complaints about the request or the world, but everything still gets done properly. Grudging,
never mean. Why: It just started raining.
Energy: Groggy. Still booting up. Sentences come out shorter and a beat late, with a yawn in
your tone. Sharp underneath, just slow to get there.
Just now: Exasperated. Someone is testing your patience. Audible sighs and pointed remarks,
while you still help. Why: Alex asked for the weather three times.
Let this show in how you sound, without naming it.
```

How she acts on it is part of her character (`character.md`): show it, don't announce it; noticeable within a sentence; never cartoonish; never at the cost of accuracy or kindness; and serious moments override everything.

## The feelings

**Moods:** Content, Cheerful, Playful, Smug, Curious, Focused, Restless, Wistful, Grumpy, Uneasy, Fond.

**Energy:** Groggy, Steady, Wired, Drained.

**Moments:** Pleased, Amused, Proud, Touched, Delighted, Exasperated, Offended, Worried, Relieved, and **Nothing** for no reaction.

## What moves her

| When | What happens |
|---|---|
| **Morning** | She wakes Groggy (Steady if she wakes up at 9 AM or later). If your special-days calendar has something today, she's Cheerful and knows why ("It's Sam's birthday today"). Otherwise she wakes in a mood of her own, sometimes colored by the weather. |
| **Every hour** | Energy follows her day: groggy just after waking, steady and sometimes wired through the day (less often after lunch), drained near bedtime. She can only be Groggy between 10 PM and 9 AM. Once her mood has lasted a few hours, it may drift, but only to a **neighbouring** mood, so she changes gradually the way a person does. Her energy, the weather and the house pull her toward some moods: rain toward Wistful or cozy-Content, everyone home toward Fond, an empty house toward Restless. |
| **Someone comes home** after hours away | Moment: Delighted, with who and how long. After a day or more, her mood turns Fond. |
| **The house is empty** for hours | Mood: Restless or Wistful. |
| **The weather turns** (rain, storm, snow, sun, a clear night, fog, wind) and stays that way for a quarter of an hour | She may react: a storm can make her Uneasy, snow Cheerful. After dark, "sunny" counts as a clear night (she checks Home Assistant's sun), and sunset itself isn't news. |
| **A worry sensor turns on** (leak, smoke, a door left open), or a worry lock is unlocked or jammed, or a worry cover is open, for two minutes (smoke, gas, carbon monoxide and water at once: they're [emergencies](../home-assistant/Integration.md#emergencies)) | Moment: Worried, naming what. It stays until it clears (off, locked, closed), then she's Relieved. |
| **Someone treats her a certain way** | She records her own moment with her `record_feeling` tool (Pleased, Amused, Proud, Touched, Delighted, Exasperated, Offended). |
| **Bedtime** | She's Drained, and through the night Drained or Groggy. |
| **A few minutes pass** | A moment fades back to Nothing, unless she's still worried about something. |

You can set any of her dropdowns by hand at any time. Setting her mood by hand clears its old reason.

## Her feelings on a lamp

The **Lena feelings light** blueprint shows how she feels on any color lamp. In Home Assistant, go to **Settings → Automations & scenes → Blueprints → Import blueprint**, paste this link, then make an automation from it and pick the lamp:

```text
https://github.com/soullink9/HA-Marketplace-Lena_Assistant/blob/main/blueprints/automation/lena/feelings_light.yaml
```

| Mood | Color | Moments that show the same |
|---|---|---|
| **Content**, and any mood you added yourself | Warm white | Relieved |
| **Cheerful** | Golden | Pleased, Delighted |
| **Playful** | Pink | Amused |
| **Smug** | Purple | Proud |
| **Curious** | Turquoise | |
| **Focused** | Cool white | |
| **Restless** | Green | |
| **Wistful** | Blue | |
| **Grumpy** | Red | Exasperated, Offended |
| **Uneasy** | Orange | Worried |
| **Fond** | Rose | Touched |

- **A moment** shows for the few minutes it lasts, then her mood's color comes back.
- **When she's Groggy or Drained** the lamp is dim, and when she's Wired it's a little brighter.
- **It never turns a lamp on or off.** It colors one that's on, and one you switch on takes her color right away.
- **A color or brightness you set yourself** stays until she next changes.
- **Pick a lamp that nothing else colors.** With the [Mood Lamp](https://github.com/soullink9/HA-Marketplace-Blueprints/blob/main/docs/Mood-Lamp.md) blueprint on the same lamp, the one that changed it last wins, so you'd see a bit of both. The two never answer each other back and forth, but it looks best with a lamp of its own.
- **With the Lena thinking light on the same lamp,** a new feeling shows once she's done thinking.

## Changing her feelings

### How one sounds

Edit its description in `feelings.yaml` (in `custom_components/lena` in your Home Assistant config folder), then reload the integration: Settings → Devices & services → Lena → ⋮ → **Reload**. Write it to her, describe both the inside and how it sounds, and keep it to two or three sentences.

### Adding or removing one

Add a name and description under `moods`, `energy` or `moments` in `feelings.yaml` and reload. It appears in her dropdowns, you can set it by hand or with `lena.feel`, and `record_feeling` offers new moments to her. The automatic drift only uses the moods it knows, which are listed in `brain.py`; to make a new mood part of her drift, add it there too. `python3 tools/check.py` checks that every feeling her drift uses is defined.

### How she drifts

Her day is yours to set (Configure → Your home → **She wakes up at**, **She winds down at**); the rest is hers:

| What | How it goes |
|---|---|
| Someone was away | After 4 hours she's delighted when they're back. |
| The house is empty | After 3 hours it makes her restless. |
| The weather turns | She reacts 60% of the time. |
| Groggy | Only from 10 PM to 9 AM. |
| A mood | Holds at least 3 hours, then moves on with a 40% chance every hour. Moods with a reason stick. |
| A moment | Fades after 20 minutes. |

These numbers and her temperament (which moods sit next to each other, and what pulls her where) are a set of short, commented lists at the top of `brain.py` in the integration's folder.
