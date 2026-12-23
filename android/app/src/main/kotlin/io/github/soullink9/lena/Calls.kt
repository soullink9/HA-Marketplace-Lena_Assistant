package io.github.soullink9.lena

import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.SystemClock
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import org.json.JSONObject

/** A room that can be called. [state]: why it can't be right now, "away" or "busy"; "quiet" when it's better to ask first; or "". */
data class CallPlace(val name: String, val state: String)

/**
 * Calls between rooms: talking with whoever is at another of Lena's displays, through both of them ([CallActivity]).
 *
 * Who can call whom is up to the Lena integration (its calls.py): any device can call, only a wall display can be
 * called. This side keeps the promise that matters most: the microphone and the camera of a display never open because
 * somebody called it, only once somebody there answers. There's no setting for a display that answers by itself, since
 * that would be one that listens in on a room.
 */
object Calls {
    /** A call ringing on this wall display. [softly]: it should be quiet here, and whoever calls knows that. */
    data class Ring(val id: String, val title: String, val video: Boolean, val softly: Boolean)

    /** A call she was asked for on this device, which the integration keeps until its screen is there. */
    data class Next(val call: String, val place: String, val video: Boolean)

    private val current = MutableStateFlow<Ring?>(null)

    /** What's ringing here, or null. */
    val ringing: StateFlow<Ring?> = current

    /** The call to start next, until the sheet is done speaking and opens it. */
    val waiting = MutableStateFlow<Next?>(null)

    /** Whether the call screen is there. */
    @Volatile var showing = false

    /** The last one that was declined, answered or missed here: the integration may say once more that it rings. */
    @Volatile private var done: String? = null

    private var told = 0L

    /** How long since the integration last said what's ringing, on the clock that doesn't jump. */
    val silentFor: Long get() = SystemClock.elapsedRealtime() - told

    /** Whether this device could have calls: something to hear with, and not on a wrist or in the car. */
    fun possible(c: Context): Boolean = !Watch.isWatch(c) && !Car.talking && Room.info(c).value != null &&
        (c.packageManager.hasSystemFeature(PackageManager.FEATURE_MICROPHONE) ||
            c.getSystemService(AudioManager::class.java).getDevices(AudioManager.GET_DEVICES_INPUTS).isNotEmpty())

    /** Whether it can: [possible], and not switched off in Settings. */
    fun can(c: Context): Boolean = Prefs.roomCalls(c) && possible(c)

    /** She was asked to call a room from here: the sheet on screen opens the call once she's done speaking. */
    fun begin(c: Context, next: Next) {
        if (next.call.isBlank() || showing) return
        when {
            Storytime.sheets > 0 -> waiting.value = next
            AppVisible.now -> c.startActivity(CallActivity.calling(c, next))
            else -> Logs.i("Call", "Asked for a call, but Lena isn't on screen any more")
        }
    }

    /**
     * What the integration says is ringing here now, or null. Its screen opens by itself, but not in the middle of a
     * conversation with her or over an alarm: it goes on ringing for a while, so it opens after that.
     */
    fun update(c: Context, answer: JSONObject?) {
        told = SystemClock.elapsedRealtime()
        val ring = answer?.let {
            Ring(it.optString("id"), it.optString("title"), it.optBoolean("video"), it.optBoolean("softly"))
        }?.takeIf { it.id.isNotBlank() && it.id != done && Prefs.roomCalls(c) }
        current.value = ring
        if (ring == null || showing || Busy.talking || Ringing.now.value != null || Emergencies.now.value != null) return
        Logs.i("Call", ring.title)
        c.startActivity(CallActivity.ringing(c, ring))
    }

    /** [call] was answered, declined or missed here, so it doesn't ring here any more. */
    fun over(call: String) {
        done = call
        if (current.value?.id == call) current.value = null
    }

    /** Whatever rings here stops. */
    fun quietHere() {
        current.value?.let { over(it.id) }
    }

    /** Tells whoever is calling that nobody here answers, also while the screen closes. */
    fun decline(c: Context, call: String) {
        over(call)
        val ha = HomeAssistant.from(c) ?: return
        val display = Room.id(c)
        CoroutineScope(Dispatchers.IO).launch {
            runCatching { ha.declineCall(display, call) }.onFailure { Logs.w("Call", "Couldn't decline a call", it) }
        }
    }
}
