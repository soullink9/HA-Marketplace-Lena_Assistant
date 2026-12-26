# Troubleshooting

[← Back to Home Assistant installation](Installation.md)

Problems met while building this project, with their fixes.

## Debug logging and diagnostics

To see what she's doing, turn on debug logging: Settings → Devices & services → **Lena** → ⋮ → **Enable debug logging**, make it happen, then turn it off again and Home Assistant downloads the log. For a bug report, also attach **Download diagnostics** from the same menu: her settings and state, with the people, phones, household and users in her settings, the reasons for her feelings and her memories' text left out.

## She sounds like a generic assistant

Example: "Sure thing! How can I help you today?" Her character isn't reaching the model.

1. Check the voice assistant you're using is **Lena** (Settings → Voice assistants), and that its conversation agent is the **Lena** agent on your llama.cpp server.
2. Open that agent's options: **Device control** and **Lena** should both be ticked under Control Home Assistant, and its Instructions should be the one line setup wrote ("You are Lena..."). Empty Instructions make Home Assistant send its own generic "You are a voice assistant" text. Configure → **Her voice assistant** in the Lena integration puts all of this back.
3. Look at what was sent in the assistant's debug view (Settings → Voice assistants → Lena → ⋮ → Debug): her character should come after the device list, under the line 'Follow these instructions for tools from "lena"'. If tool names there start with `assist__` or `lena__`, two APIs bring the same tools: update Lena, then Configure → **Her voice assistant** puts her agent right.
4. If you edited `custom_components/lena/character.md`, restart Home Assistant after copying it in.
5. Make sure the context window is large enough (see [Performance tuning](Performance-Tuning.md)). A window too small for her character, the house and the conversation cuts off the start of what's sent, which is where her character is.

## Lena isn't in the Add integration list

The folder isn't where Home Assistant looks, or Home Assistant hasn't restarted since you copied it. It must be at `config/custom_components/lena/` with `manifest.json` directly inside. Restart, then refresh the browser page. Settings → System → Logs shows any error loading it.

## Lena shows "icon not available" instead of her logo

Check `config/custom_components/lena/brand/` came across with the rest of the folder, restart, then hard-refresh the browser (or clear the companion app's cache): images are cached for a long time.

## There's no Lena under Control Home Assistant

Add the Lena integration first (Settings → Devices & services → Add integration → Lena). The choice appears once it's set up.

## Setting up her voice assistant failed

- **No llama.cpp server, or "That llama.cpp server isn't set up in Home Assistant any more":** add Home Assistant's **llama.cpp** integration first, then Lena → Configure → **Her voice assistant**.
- **"The Lena agent didn't appear":** the llama.cpp integration isn't loaded (llama-server didn't answer when Home Assistant started). Check it under Settings → Devices & services, reload it, and set her voice assistant up again (Lena → Configure → **Her voice assistant**).
- **She was set up but doesn't answer:** the model isn't on the llama.cpp server. Check her agent's model is spelled exactly as `curl http://<llama-server>:8080/v1/models` lists it.
- **No pipeline was made:** Home Assistant had no speech-to-text or text-to-speech yet. Add Whisper and Piper (or others), then set her voice assistant up again; her agent is kept and the pipeline is added.

## Her memory tidy fails with "Unable to get response"

Home Assistant's log says "Lena didn't tidy her memory: Her model didn't answer: conversation agent (…) failed: Unable to get response." and Home Assistant's own conversation log says "Last content in chat log is not an AssistantContent". The model wrote no answer, almost always because llama-server lets it think first and the thinking used up the agent's maximum tokens (3000 by default) before the answer started: rewriting a long memory takes a lot of thinking. Use Lena → Configure → **Her voice assistant**: it makes **Lena writing**, an agent with room to think, or puts its settings back. Then run **Lena: Tidy memory** to check. See [Thinking before answering](Performance-Tuning.md#3-thinking-before-answering) for how to tell whether it thinks.

## Her feelings don't change

- Open **Configure** on the Lena integration and check **Your home** (people, her day, weather) and **Worries and alerts**.
- A mood lasts at least three hours, and then moves on with a 40% chance every hour. Set **Lena Mood** by hand to see her react straight away.
- Settings → System → Logs, filtered for `lena`, shows what moved her if you turn on debug logging for the integration (Settings → Devices & services → Lena → ⋮ → Enable debug logging).

## Alerts don't arrive

- The phone must be chosen under Configure → Worries and alerts → **Phones to tell**; it's in the list once the Home Assistant companion app is signed in on it. Test it from Developer tools → Actions with `notify.mobile_app_…`.
- The sensor has to stay on for two minutes before she worries, so a quick blip doesn't wake anyone. Smoke, gas, carbon monoxide and water don't wait ([Emergencies](Integration.md#emergencies)).
- Alerts, or what she says when you walk in, in plain words instead of hers: Home Assistant's log says why, once until it works again ("Lena couldn't write something in her own words, so she says it plainly"). Check that **Lena writing** answers in Developer tools → Actions → `conversation.process`.

## A phone or display stays quiet in an emergency

Run **Lena: Rehearse an emergency** and read the notification afterwards: it says who was reached and what's missing.

- **A phone gets it without a sound:** allow critical notifications (iPhone), or let the Home Assistant app's **alarm_stream** category override Do not disturb and check the alarm volume (Android). See [Calling the phones](Integration.md#calling-the-phones).
- **A display said nothing:** its screen was off, or another app was in front. As the tablet's home screen, Lena stays in front.
- **The water isn't shut off:** choose the valve under **Configure → Emergencies → Water shut-off**, and try it by hand from Home Assistant. She leaves it open with smoke or gas about, and in a rehearsal.
- **A sensor does nothing:** it needs the right type in Home Assistant (open its settings and look at **Show as**: smoke, gas, carbon monoxide or moisture), or be chosen under **Configure → Emergencies → More emergency sensors**. A rain or soil sensor counts only when it's chosen there. And it counts only once it has been off.

## A display shows unavailable

Only wall displays go unavailable, after a minute without syncing. Check the tablet is on, on Wi-Fi, and showing Lena (not another app or a screen saver). It comes back by itself at its next sync; Home Assistant's log notes when it stopped and when it's back. See [When a display is unavailable](Integration.md#when-a-display-is-unavailable).

## Something under Repairs mentions Lena

Lena only raises a repair for a setting you need to change: the agent that writes for her can control the house (or is gone), or a phone to tell is gone. Fix the setting under Lena → Configure and the repair goes away by itself. See [Repairs](Integration.md#repairs).

## Her feelings don't show in the app

Check Settings → Connections → Home Assistant → **Test connection** in the app. Open `https://<your Home Assistant>/api/lena/context` with the app's token to test: a 403 means that user isn't an admin and isn't chosen under the integration's Configure → Privacy and memory → **Who may use Lena**.

## I edited feelings.yaml and nothing changed

Reload the integration (Settings → Devices & services → Lena → ⋮ → Reload). If it then fails to load, the file isn't valid YAML any more: the log says where. Keep the two-space indents and the `>-` after each name.

## She overdoes a mood

Make its description in `feelings.yaml` calmer, or lower **Chance per hour a mood moves on** so big moods are rarer. If she names her mood out loud a lot ("I'm feeling grumpy"), take the mood's name out of its own description.

## She records feelings all the time, or never

- All the time: smaller models over-use tools. Use Gemma 4 12B or larger.
- Never: check **Device control** and **Lena** are both ticked under Control Home Assistant on her agent. She's told to use it only when something genuinely lands, so a plain request won't trigger it.

## She says she saved a memory but nothing is in the list

The model didn't call the tool. Check **Lena** is ticked under Control Home Assistant on her agent, then try again. Some small models claim success without calling the tool.

## Wrong light turns on, or she cannot find a device

Give every exposed entity a distinct name. Several entities called "Light Switch" in different rooms confuse the model. Rename them to "Kitchen Light", "Office Light" and so on, and expose fewer entities.

## The voice has background noise

See [Piper](../voice/Piper.md).

## She says her AI server isn't answering

Home Assistant can't get an answer from llama-server, so she only does simple things ([Without her AI server](Integration.md#without-her-ai-server)). Check that its container runs, and its log. Under Settings → Devices & services → **llama.cpp**, Home Assistant says whether it's connected; it keeps trying by itself. If the server is fine but behind a reverse proxy, open the address in the llama.cpp integration with `/models` after it. She's back with the next thing you say once it answers.

If she's still slow or silent while the server runs, it's busy: something else is using it, or it's loading the model. See [Performance tuning](Performance-Tuning.md).

## Replies are slow

See [Performance tuning](Performance-Tuning.md).
