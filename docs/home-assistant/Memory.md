# Memory

[← Back to Home Assistant installation](Installation.md)

Lena has one memory, shared by every display and phone she talks through: the **Lena Memory** to-do list (`todo.lena_memory`) that the integration creates. What you tell her in the kitchen she knows on your phone, and the other way round.

| Where | How she reads it | How she saves and forgets |
|---|---|---|
| Her | Always in her context, through the Lena API on her agent | Her `remember_fact`, `update_fact` and `forget_fact` tools |
| You | The To-do lists panel in Home Assistant, or **What she remembers** in the app (Settings → Talking to Lena) | Edit the list directly |

## How she saves

When someone asks her to remember something, or tells her a lasting fact that clearly matters, she adds one short third-person line, like "Alex likes the office at seventy degrees." She's told not to save passing moods, one-off requests, duplicates or secrets, and to confirm only once it's saved.

A memory can carry a little more, and she fills it in when it fits:

- **Who it's about**: a person in Home Assistant, or someone under Configure → Rooms and household → **Also in the household** ("Yuki (dog)"). When she's talking with someone, their memories come first. It shows in the item's description.
- **When to come back to it**: "Alex has a job interview on Thursday" can carry Friday as its follow-up day (the item's due date). On that day she asks how it went, once, naturally if the moment fits; with Speaking first → **Asking how something went** ticked, a display may ask when only Alex is home. After two days it's dropped quietly. Change or clear the due date on the list to change it.
- **Hers**: her own opinions and running jokes ("Lena thinks the hallway light is too blue"). She has one of them in mind each day (none comes back sooner than Configure → Personality → **Bring one up again after**, 4 days), which keeps her her own person without repeating herself. They're never mixed with facts about the household when she tidies.

**Nicknames aren't memories.** "Remember that the big light is the kitchen ceiling light" saves "the big light" as an alias of that light in Home Assistant instead of a line on the list, so it works in Assist everywhere, Lena or not. See [Around the house](Integration.md#around-the-house).

**A bad day isn't a memory either.** "I'm sick today" makes her gentler with you until the next morning, and is forgotten by itself. See [A bad day](Integration.md#a-bad-day).

If she says she saved something and it isn't on the list, she didn't call the tool: check **Device control** and **Lena** are both ticked under Control Home Assistant on her agent. Check the list after your first few tries.

## Forgetting and tidying

- Ask her to forget something. She removes the saved memory you mean when it's clear which one (your words quote it, or every word that matters is in just that one). When it isn't, she removes nothing and asks which of the closest you meant, because a forgotten memory can't be brought back. Corrections ("Alex moved to the night shift") work the same way.
- Or edit the list yourself: delete an item, reword it, or **tick it off** to retire it. She only reads open items.
- Keep it short. It's added to every request, so one memory can be at most 300 characters: a longer one is refused (from her, an action or the list) with a note to say it shorter, rather than saved or cut off.

## She tidies it herself

Every 7 days by default, at bedtime, Lena tidies her own memory with Home Assistant's **AI Task** (your own model, through **Settings → System → General → AI suggestions**, or the AI Task chosen under Configure → **Tidy it with**). Home Assistant's llama.cpp integration has no AI Task, so on llama.cpp she tidies it with the agent chosen under Configure → **Write alerts in her words with** instead: **Lena writing**, the agent with nothing ticked that setting up her voice assistant makes and chooses there, or a llama.cpp agent of your own with nothing ticked under Control Home Assistant and **Maximum tokens** raised (untick **Recommended**) so a thinking model has room to answer after it thinks ([Performance tuning](Performance-Tuning.md#3-thinking-before-answering)). The tidy:

- **Combines** lines about the same thing ("Alex likes coffee." and "Alex takes it black." become "Alex likes coffee, black.").
- **Clarifies** a vague line into one clear sentence, using only what it says.
- **Retires** lines that are outdated (a date that has passed, a fact a newer line replaces) or were only for a moment, by **ticking them off**: they stay on the list, out of her prompt, as when you tick one off yourself.

She never touches lines you've ticked off, never retires more than half of what she remembers at once, and changes nothing if the model's answer doesn't add up. Afterwards a notification says exactly what changed; the action **Lena: Undo memory tidy** (`lena.undo_memory_tidy`) puts it all back. **Lena: Tidy memory** (`lena.tidy_memory`) runs it now, and so does **Optimize memory** in the Lena app (Settings → tap Software version → Development), which shows what changed with Undo. Set Configure → **She tidies her memory every** to 0 to turn it off.

Who told her is noted too, from the Home Assistant user who asked, so a follow-up goes to the right person.

## Privacy

Everything on the list is shared with everyone who talks to Lena, on every display, and is sent to your own llama.cpp server with their messages. Don't keep passwords, door codes or anything similar in it. She's told to refuse to save those, but don't rely on that.
