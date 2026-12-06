# Performance tuning

[← Back to her personality](../personality/Personality.md)

A voice assistant needs to answer in a few seconds. This page lists what affects speed, in the order worth checking.

> **Status:** With the earlier Qwen 9B model, a short request took about 34 seconds in Home Assistant on the author's setup, and thinking mode was the leading suspect. The model is now Gemma 4 12B, which only thinks when asked; speed with it hasn't been measured yet. Treat the checks below as a diagnosis procedure.

## 1. Is the model fully on the GPU?

```
ollama ps
```

Check these columns:

- **PROCESSOR** should say `100% GPU`. A split such as `18%/82% CPU/GPU` means the model plus its context does not fit in VRAM, and everything slows down. Lower `num_ctx`, choose a smaller model, or stop other things using the GPU (speech-to-text, for example).
- **CONTEXT** should match her agent's context window (32768). If a request asks for a different size than the loaded model has, Ollama reloads the model. The example watchdog warms her model up with the same size.
- **UNTIL** should say `Forever` if you want it to stay loaded.

## 2. Thinking mode

Some models write a long hidden chain of thought before answering. For voice this is pure delay. Compare, on the Ollama machine:

```
ollama run gemma4:12b --verbose --think=false "I need you to do me a favor. Can you do that?"
ollama run gemma4:12b --verbose --think=true  "I need you to do me a favor. Can you do that?"
```

Compare total duration and the eval rate (tokens per second). If the first is a couple of seconds and the second is much longer, thinking is the cause. Her agent has **Think before responding** off; check it's still off in the agent's options. Gemma 4 doesn't think unless asked, so this should already be fast.

## 3. Raw generation speed

If both runs above are slow, read the eval rate. A 12B model fully on a modern 16 GB card should generate far faster than speech. A low rate points to hardware, drivers, or part of the model on the CPU.

## 4. Context size

Every request carries her character, Home Assistant's list of exposed entities and the tool definitions. A bigger context costs VRAM and time.

- Her agent uses 32768: her character, the house and a conversation come to about 8,000 tokens before anyone speaks, and tool results add more. If `ollama ps` shows part of the model on the CPU, try 16384 in the agent's **Context window size**, and set `CONTEXT` in the watchdog to match. Ticking **Set up Lena's voice assistant** again puts 32768 back.
- Expose fewer entities. Under about a hundred is better.
- Keep her memory list short; it's added to every request.

## 5. Let Home Assistant handle simple commands (optional)

Her pipeline has **Prefer handling commands locally** off, so every request reaches her and she answers in her own voice. Turn it on (Settings → Voice assistants → Lena) and "turn on the light" is handled instantly without the model, at the cost of Home Assistant's plain "Turned on the light" instead of her.

## 6. Keep the model loaded

`OLLAMA_KEEP_ALIVE=-1` on the Ollama server keeps models loaded. Clients that send their own keep-alive value override it, so her agent sends -1 itself (setup sets it). The watchdog in `ollama/docker-compose.example.yml` is a safety net that reloads the model if it ever drops out.

## 7. Choosing a model

Smaller and faster models follow a persona less richly but answer sooner; larger ones the reverse. Models that always reason first (the gpt-oss family, for example) are a poor fit for voice. Try two or three with your own test lines (`tools/personality_check.py --model <name>` asks each the same things), then pick the model in Lena → Configure → **Her voice assistant**. Nothing smaller than `gemma4:12b`: her character is written for that size and up.

## 8. Share the GPU carefully

Speech-to-text and the model share the same VRAM if they run on the same GPU. Leave headroom. `OLLAMA_FLASH_ATTENTION=1` reduces the memory used by long contexts.
