package io.github.soullink9.lena

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import org.json.JSONObject
import java.io.IOException

/**
 * Asking Home Assistant's Assist, for everything that asks her: the sheet, quick prompts and scheduled
 * prompts. Each question says which display it's from ([Room]), so Assist knows the room, and goes to her
 * agent: the one chosen in Settings, else the one the Lena integration's setup made. What's spoken goes to the one
 * that answers for it without thinking first, when the integration has it ([LenaAgents.pick]).
 *
 * A spoken question goes through [askStreaming], which hears her answer as it's written, so she can start
 * speaking after her first sentence; everything else through [ask], which waits for the whole answer.
 */
object AssistChat {

    private const val TAG = "Assist"

    /** How long Home Assistant may take over one answer (its own limit for a pipeline run is 5 minutes). */
    private const val ANSWER_SECONDS = 300

    private val said = MutableStateFlow<String?>(null)

    /** The last thing she answered in the ongoing conversation on this device, for the display; null at first. */
    val lastSaid: StateFlow<String?> = said.asStateFlow()

    /**
     * Asks Assist and returns its answer. With [conversation], it continues the ongoing Assist
     * conversation (so the agent remembers what was just said); a scheduled prompt asks on its own. [spoken]: you
     * said it, and are waiting for her to say something back. Throws
     * IllegalStateException without Home Assistant, HaAuthException if it refuses the token, and an
     * IOException if it can't be reached.
     */
    suspend fun ask(c: Context, question: String, conversation: Boolean = true, spoken: Boolean = false): String {
        val ha = HomeAssistant.from(c)
            ?: throw IllegalStateException("Set up Home Assistant in Settings to talk to Lena.")
        val agent = agent(ha, spoken)
        val reply = ha.converse(question, agent, if (conversation) Prefs.assistConversation(c) else null,
            deviceId = Room.info(c).value?.deviceId)
        if (conversation) {
            Prefs.setAssistConversation(c, reply.conversationId)
            if (reply.speech.isNotBlank() && !Game.wasNothing(reply.speech)) said.value = reply.speech
        }
        return reply.speech.ifBlank { nothing(spoken) }
    }

    /**
     * Asks Assist like [ask], and passes each piece of her answer to [onText] as her agent writes it. It runs
     * Home Assistant's Assist pipeline for just the conversation part (assist_pipeline/run, from intent to
     * intent) over its WebSocket API, with her agent as the pipeline (Home Assistant runs a conversation
     * entity given there as a pipeline of its own), the conversation and this display's device; the pipeline
     * reports the agent's reply as it streams ("intent-progress" events). Only what she says counts (the
     * assistant's text, not tool calls or their results), the same text Home Assistant's own voice
     * satellites speak as it streams. An agent that doesn't stream (a llama.cpp server added without
     * streaming) gives nothing until the end; [onText] then never runs and the whole answer is returned as
     * with [ask].
     *
     * When the WebSocket can't be opened or Home Assistant turns the run down before starting it, nothing
     * reached her agent, so the question goes through [ask] instead and [onText] isn't called. Throws as
     * [ask] does once the run has started.
     */
    suspend fun askStreaming(
        c: Context,
        question: String,
        conversation: Boolean = true,
        onText: (String) -> Unit,
    ): String {
        val ha = HomeAssistant.from(c)
            ?: throw IllegalStateException("Set up Home Assistant in Settings to talk to Lena.")
        val agent = agent(ha, spoken = true)
        val socket = try {
            withContext(Dispatchers.IO) { HaSocket.open(c) }
        } catch (e: HaAuthException) {
            throw e
        } catch (e: Exception) {
            Logs.w(TAG, "Couldn't open Home Assistant's WebSocket to hear her answer as it's written; waiting for all of it instead", e)
            return ask(c, question, conversation, spoken = true)
        }
        socket.use {
            val events = Channel<JSONObject>(Channel.UNLIMITED)
            socket.onClosed = { events.close(IOException("The connection to Home Assistant ended")) }
            val run = JSONObject()
                .put("type", "assist_pipeline/run")
                .put("start_stage", "intent")
                .put("end_stage", "intent")
                .put("input", JSONObject().put("text", question))
                .put("timeout", ANSWER_SECONDS)
            if (agent != null) run.put("pipeline", agent)
            if (conversation) Prefs.assistConversation(c)?.let { run.put("conversation_id", it) }
            Room.info(c).value?.deviceId?.let { run.put("device_id", it) }
            try {
                socket.subscribe(run) { event -> events.trySend(event) }
            } catch (e: IOException) {
                // Turned down before it ran (an agent Home Assistant doesn't know as a pipeline): nothing was asked.
                Logs.w(TAG, "Home Assistant didn't start a pipeline run for her answer; waiting for all of it instead", e)
                return ask(c, question, conversation, spoken = true)
            }
            val reply = withTimeout((ANSWER_SECONDS + 10) * 1_000L) {
                follow(events, onText) { id -> if (conversation) Prefs.setAssistConversation(c, id) }
            }
            if (conversation) {
                Prefs.setAssistConversation(c, reply.conversationId)
                if (reply.speech.isNotBlank() && !Game.wasNothing(reply.speech)) said.value = reply.speech
            }
            return reply.speech.ifBlank { nothing(spoken = true) }
        }
    }

    /**
     * Follows one pipeline run's events to its end: her text as it's written goes to [onText], and the run's
     * result (her whole answer and the conversation) is returned. [onConversation] hears which conversation it is as
     * soon as it starts, so cutting in on her first answer doesn't lose it. An error event throws.
     */
    private suspend fun follow(events: Channel<JSONObject>, onText: (String) -> Unit, onConversation: (String) -> Unit): AssistReply {
        var role: String? = null
        var reply: AssistReply? = null
        for (event in events) {
            val data = event.optJSONObject("data") ?: JSONObject()
            when (event.optString("type")) {
                "run-start" -> data.optString("conversation_id").takeIf { it.isNotBlank() && !data.isNull("conversation_id") }?.let(onConversation)
                "intent-progress" -> {
                    val delta = data.optJSONObject("chat_log_delta") ?: continue
                    delta.optString("role").ifBlank { null }?.let { role = it }
                    val text = if (delta.isNull("content")) "" else delta.optString("content")
                    if (role == "assistant" && text.isNotEmpty()) onText(text)
                }
                "intent-end" -> {
                    val output = data.optJSONObject("intent_output") ?: JSONObject()
                    val speech = output.optJSONObject("response")
                        ?.optJSONObject("speech")
                        ?.optJSONObject("plain")
                        ?.optString("speech")
                        .orEmpty()
                    val conversation = output.optString("conversation_id")
                        .takeIf { it.isNotBlank() && !output.isNull("conversation_id") }
                    reply = AssistReply(speech, conversation)
                }
                "error" -> throw IOException("Assist: ${data.optString("message").ifBlank { data.optString("code") }}")
                "run-end" -> break
            }
        }
        return reply ?: throw IOException("Assist ended without an answer")
    }

    /** What her answer is when she said nothing: with several people talking, just that, because it wasn't for her. */
    private fun nothing(spoken: Boolean): String =
        if (spoken && VoiceId.together.now) "" else "(Lena didn't say anything.)"

    /** Whom to ask ([LenaAgents.pick]). */
    private suspend fun agent(ha: HomeAssistant, spoken: Boolean): String? {
        return runCatching { ha.lenaAgents() }.getOrNull()?.pick(spoken)
    }

    /** Looks up whom to ask while you're still talking, so your question doesn't wait for it. */
    suspend fun prepare(c: Context) {
        HomeAssistant.from(c)?.let { ha -> runCatching { ha.lenaAgents() } }
    }

    /**
     * You cut in on her last answer, having [heard] that much of it: told to the integration before your next
     * question. One without this (older than the app) just carries on as if you'd heard it all.
     */
    suspend fun cutIn(c: Context, heard: String) {
        val conversation = Prefs.assistConversation(c) ?: return
        try {
            HomeAssistant.from(c)?.cutIn(conversation, heard)
        } catch (e: IOException) {
            if (e.message != "HTTP 404") Logs.w(TAG, "Couldn't tell Home Assistant that you cut in, so she thinks you heard her whole answer", e)
        }
    }

    /**
     * Someone else is talking to her now ([VoiceId]). Her own agent for what's spoken is told who it is with every
     * question; any other agent is told only as a conversation starts, so with those a new one starts for them.
     */
    suspend fun someoneElse(c: Context) {
        val hers = HomeAssistant.from(c)?.let { ha -> runCatching { ha.lenaAgents() }.getOrNull() }
        if (hers?.talking == null) newConversation(c)
    }

    /** Starts a new Assist conversation: the next question doesn't carry the earlier ones. */
    fun newConversation(c: Context) {
        Prefs.setAssistConversation(c, null)
    }
}
