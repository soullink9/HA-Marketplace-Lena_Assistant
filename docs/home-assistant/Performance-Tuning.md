# Performance tuning

[← Back to her personality](../personality/Personality.md)

A voice assistant needs to answer in a few seconds. Lena runs on llama.cpp's **llama-server**, through Home Assistant's own **llama.cpp** integration. This page lists what affects speed, in the order worth checking.

## 1. Is the model fully on the GPU, with enough context?

```
curl -H "Authorization: Bearer $LLAMA_API_KEY" http://<llama-server>:8080/props?model=gemma-4-12b-it-qat-q4_0
```

- `n_ctx` is the context window she really got. It must be at least **32768**: her character, the house and a conversation come to about 8,000 tokens before anyone speaks, and tool results add more. More is fine (Gemma 4 goes up to 262144) if your GPU has the memory.
- Set it yourself with `LLAMA_ARG_CTX_SIZE` (see [the example](../../llama-cpp/docker-compose.example.yml)). Left out, llama-server asks for the model's whole trained length and then quietly shrinks it until it fits your GPU memory, as low as 4096, which cuts her prompt without an error. Setting up her voice assistant asks llama-server the same question and stops with an error when it's less than 32768.
- `LLAMA_ARG_N_GPU_LAYERS=99` puts the whole model on the GPU. The container log says how many layers were offloaded when the model loads; anything left on the CPU slows everything down. Lower the context, choose a smaller quantization, or stop other things using the GPU (speech-to-text, for example).

## 2. Raw generation speed

The container log prints the prompt and generation speed (tokens per second) after each request. A 12B model fully on a modern 16 GB card should generate far faster than speech. A low rate points to hardware, drivers, or part of the model on the CPU.

## 3. Thinking before answering

llama-server lets a model think before answering whenever its chat template can, Gemma 4 included, unless it's started with `--reasoning off` (`LLAMA_ARG_REASONING=off`). Lena works either way, so leave it as your other uses of the server need it. Thinking is a delay before each answer. What you say to her out loud skips it: **Lena Talking** asks for each of those answers without it ([Quick answers](Integration.md#quick-answers)). Home Assistant's llama.cpp integration counts thinking against the agent's **Maximum tokens** (3000 with **Recommended** on) and then drops it. Short replies fit easily; a long job like tidying her memory doesn't, which is why her writing agent, **Lena writing**, has 16384. An agent of your own chosen under **Write alerts in her words with** needs the same: untick **Recommended** and raise **Maximum tokens**. To see whether your server thinks, ask for a short reply and look for `reasoning_content` in what comes back:

```
curl -s http://<llama-server>:8080/v1/chat/completions -H "Authorization: Bearer $LLAMA_API_KEY" -H 'Content-Type: application/json' -d '{"model":"gemma-4-12b-it-qat-q4_0","messages":[{"role":"user","content":"Say hi"}]}'
```

To see what thinking costs you in time, and whether she's as good without it, ask her the same things both ways with [the script that compares her](../personality/Personality.md#comparing-two-versions-of-her). Each file starts with how long her first word took:

```sh
python3 tools/personality_check.py --runs 3 --out thinking.md
python3 tools/personality_check.py --runs 3 --quick --out quick.md
```

## 4. Context and prompt size

Every request carries her character, Home Assistant's list of exposed entities and the tool definitions. llama-server reuses the cached start of the prompt between requests, so a prompt that stays the same at the start is fast after the first time.

- Expose fewer entities. Under about a hundred is better.
- Keep her memory list short; it's added to every request.
- `LLAMA_ARG_FLASH_ATTN=on` reduces the memory a long context uses. `LLAMA_ARG_CACHE_TYPE_K` / `_V=q8_0` halve it again, if memory is tight.

## 5. Let Home Assistant handle simple commands (optional)

Her pipeline has **Prefer handling commands locally** off, so every request reaches her and she answers in her own voice. Turn it on (Settings → Voice assistants → Lena) and "turn on the light" is handled instantly without the model, at the cost of Home Assistant's plain "Turned on the light" instead of her.

## 6. Keep the model loaded

In router mode (`LLAMA_ARG_MODELS_DIR`) llama-server loads a model on its first request and keeps it loaded, so only the first request after a restart is slow. If you limit how many models stay loaded (`LLAMA_ARG_MODELS_MAX`), loading another model can push hers out.

## 7. Choosing a model

Smaller and faster models follow a persona less richly but answer sooner; larger ones the reverse. Models that always reason first (the gpt-oss family, for example) are a poor fit for voice. Try two or three with your own test lines (`tools/personality_check.py --model <name>` asks each the same things), then pick the model in Lena → Configure → **Her voice assistant**. Nothing smaller than Gemma 4 12B: her character is written for that size and up.

## 8. Share the GPU carefully

Speech-to-text and the model share the same VRAM if they run on the same GPU. Leave headroom. So does [her voice with feeling](../voice/Chatterbox.md#sharing-the-card-with-her-model), which takes about 2 GB and gives it back when the card runs low.
