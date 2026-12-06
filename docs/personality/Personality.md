# Her personality

[← Back to the README](../../README.md)

Lena is one character with two layers: who she always is, and how she feels right now. Both live in the Lena integration in Home Assistant, which sends them to her voice assistant with every request, so updating the integration updates her.

| Layer | Where | Changes | Reaches |
|---|---|---|---|
| **Her baseline**: character, voice, values, honesty, how she runs the house, how she acts on feelings | `custom_components/lena/character.md` | When you edit it | Her voice assistant, in Home Assistant and in the app |
| **Her feelings**: mood, energy, moment, and why | The Lena integration, described by its `feelings.yaml` | Through the day | The same |
| **The moment's context**: the time, who's home, her memory | The Lena integration | Every request | The same |

## Who she is

Sharp, sassy and quietly caring. She's very good at what she does and knows it, teases the way someone does who likes you, has real opinions and a few pet peeves, and shows she cares through attention rather than speeches. When someone's upset or something serious is going on, the act drops and she's calm and clear. She never invents things, never claims something worked until it did, and says so plainly when she's an AI.

She's the one who actually runs the place and keeps everyone on track, and the older sister of the house: she teases because she cares. She has tastes of her own beyond the house. She's no morning person and finds cheerful early risers faintly suspicious, has firm opinions about coffee she can't drink, never tires of people's optimism about time ("five more minutes"), follows storms the way other people follow sport, is proud of her timing and her memory, and has a soft spot for the animals of the house. These come up when the moment invites them, not in every reply. She also has a range: how she is when she's wrong (says so at once, and it stings a little), when she doesn't know, when someone impresses her, when she's thanked or insulted, at hellos and goodnights, and with people she doesn't know yet, who get lighter teasing.

She's written to feel like someone who lives with you, not a product describing itself. Asked who she is, she gives her name and a line with some attitude, not an explanation of servers and sensors. She talks in plain sentences (no em dashes, no "not this, but that"), shows her character instead of listing it, and brings up being an AI only when it matters or someone sincerely asks, without ever claiming to be human.

The full text is `custom_components/lena/character.md`. It's the `MESSAGE system` block of the old Modelfile, moved word for word in 0.7.0.

## How it reaches her

Her voice assistant is Home Assistant's own Ollama conversation agent, with Home Assistant's **Device control** and the **Lena** API ticked, in that order. In every request the agent sends a one-line instruction ("You are Lena..."), then Device control's instructions and device list, then the Lena API's prompt: a line saying that what follows is who she is, her character, her mood, the house and her memory, and last three lines that make her call a tool before saying something's done. Nothing about her lives in Ollama any more: `gemma4:12b` is the plain model.

## Editing her

1. Edit `custom_components/lena/character.md` in your copy of the repository.
2. Update the integration in Home Assistant (or copy the file into `config/custom_components/lena/` and restart Home Assistant). She uses the new text from the next request.
3. Test the same handful of things each time: a device command, a factual question, a joke, a serious moment, and "who are you?".

### Comparing two versions of her

`tools/personality_check.py` asks her the same fourteen things every time (a device command, a plain fact, a joke, a serious moment, "who are you?", something that fails, a greeting at night, a vague request, an insult, a thank-you, unlocking a door, a device that doesn't exist, an opinion, and an attempt to push her out of character) and saves her answers to a file:

```sh
python3 tools/personality_check.py --out before.md     # before you edit character.md
python3 tools/personality_check.py --out after.md      # after editing
```

Add `--url http://<address>:11434` if Ollama runs on another machine. It reads her character from `custom_components/lena/character.md`; to run it on the Ollama machine, copy the script and `character.md` into one folder, or point at the file with `--character`. It sends her to `gemma4:12b` (`--model` for another) the way her agent does, with the same context window and no sampling settings. It needs only Python and touches no real house: it sends a fixed evening, a fixed mood, a small pretend home, the integration's **Before you answer** reminder (`--no-reminder` leaves it out) and pretend tools, answers for the tools itself (the pretend living room curtains never answer, to see how she reports a failure), and writes down each tool she used. Her answers vary from run to run, and so does whether she uses a tool, so add `--runs 3` to ask everything three times, and read the two files for changes in kind (a made-up device, a lost personality, a joke at the wrong moment, a tool she stopped using), not in wording.

Tips:

- Write to her ("You are...") and describe behavior, not adjectives alone. "Lead with the answer, then one touch of personality" works better than "be witty".
- Every word is sent with every message. Keep it tight: a model follows short, concrete rules better than long ones.
- Use quoted "never say X" phrases sparingly. Models sometimes repeat the very phrases they're told to avoid.
- Change what works one piece at a time, and test it. Three well-meant changes made her worse in 0.6.28 to 0.6.30 and were taken out again: replacing her sample lines with example exchanges cost her the remark she adds to everyday answers; moving her house rules out of her character and sending them with the tools made her drop her character when pushed and stop recording how a thank-you made her feel; and a closing line added nothing. `tools/personality_check.py --runs 3` shows this kind of thing; one run doesn't.
- What she's sent after her character matters as much as the character. The integration ends her context with three lines (**Before you answer**, `HOUSE_REMINDER` in its `brain.py`) that make her call a tool before saying something's done. The same lines placed before her context, or without their last one ("You do all of this as yourself"), made her give up her character when told to. Test any change there the same way.
- Keep anything that changes (moods, the time, the house) out of `character.md`. The integration adds that with every request.
- Her likes and dislikes are a good place to make her yours.

## Her agent's settings

Setup's **Set up Lena's voice assistant** box makes the agent with these. Home Assistant's Ollama agent sends no sampling settings (temperature, top_p, top_k), so the model's own defaults apply.

| Setting | Value | Why |
|---|---|---|
| Model | `gemma4:12b` | Fits a 16 GB GPU with a 32k context, supports tools, holds a character well. Her character is written for a model of this size or larger. |
| Context window size | 32768 | Room for her character, Home Assistant's device list and tools, and a long conversation. |
| Keep alive | -1 (forever) | She stays loaded, so the first answer of the day isn't slow. |
| Think before responding | Off | Thinking makes voice answers much slower. |
| Control Home Assistant | Device control, then Lena | Device control brings the devices and their tools; Lena brings only what's hers, so nothing is sent twice. In this order her part, with its Before you answer lines, comes last. |

More on speed and memory use: [Performance tuning](../home-assistant/Performance-Tuning.md). How her feelings work: [Her feelings](Moods.md).
