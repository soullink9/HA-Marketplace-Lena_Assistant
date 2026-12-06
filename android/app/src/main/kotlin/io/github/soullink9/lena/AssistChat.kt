package io.github.soullink9.lena

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Asking Home Assistant's Assist, for everything that asks her: the sheet, quick prompts and scheduled
 * prompts. Each question says which display it's from ([Room]), so Assist knows the room, and goes to her
 * agent: the one chosen in Settings, else the one the Lena integration's setup made ([HomeAssistant.lenaAgent]).
 */
object AssistChat {

    private val said = MutableStateFlow<String?>(null)

    /** The last thing she answered in the ongoing conversation on this device, for the display; null at first. */
    val lastSaid: StateFlow<String?> = said.asStateFlow()

    /**
     * Asks Assist and returns its answer. With [conversation], it continues the ongoing Assist
     * conversation (so the agent remembers what was just said); a scheduled prompt asks on its own. Throws
     * IllegalStateException without Home Assistant, HaAuthException if it refuses the token, and an
     * IOException if it can't be reached.
     */
    suspend fun ask(c: Context, question: String, conversation: Boolean = true): String {
        val ha = HomeAssistant.from(c)
            ?: throw IllegalStateException("Set up Home Assistant in Settings → Connections to talk to Lena.")
        val agent = Prefs.assistAgent(c) ?: runCatching { ha.lenaAgent() }.getOrNull()
        val reply = ha.converse(question, agent, if (conversation) Prefs.assistConversation(c) else null,
            deviceId = Room.info(c).value?.deviceId)
        if (conversation) {
            Prefs.setAssistConversation(c, reply.conversationId)
            if (reply.speech.isNotBlank()) said.value = reply.speech
        }
        return reply.speech.ifBlank { "(Lena didn't say anything.)" }
    }

    /** Starts a new Assist conversation: the next question doesn't carry the earlier ones. */
    fun newConversation(c: Context) {
        Prefs.setAssistConversation(c, null)
    }
}
