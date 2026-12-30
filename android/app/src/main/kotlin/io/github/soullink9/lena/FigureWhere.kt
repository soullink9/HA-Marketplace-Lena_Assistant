package io.github.soullink9.lena

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.UUID

/**
 * Whether her 3D figure is on this display or on another one: there's one of her in the house. The integration decides
 * (whereabouts.py) and [FigureShow] shows her while [here].
 *
 * While a screen of Lena's could show her, this keeps one request open to Home Assistant that says what's going on here,
 * and a new one takes its place the moment that changes. Told to go, she leaves first, and only then is the next request
 * made, which says so. What she says and hears never waits for any of it.
 *
 * Everything here runs on the main thread.
 */
object FigureWhere {
    /** What's going on on this display: she [could] be seen here now, and something's [happening] she's needed for. */
    data class Scene(val could: Boolean, val happening: Boolean)

    /** After a failed request, or an answer that came back at once, how long until the next. */
    private const val AGAIN_MS = 1_000L

    private val main = Handler(Looper.getMainLooper())
    private val scope: CoroutineScope = MainScope()
    private val stay = FigureStay()
    private var scene: Scene? = null
    private var asking: Job? = null

    /** Which start of the app this is, and which of its requests, so the integration can tell an old one that's late. */
    private val run = UUID.randomUUID().toString()
    private var number = 0

    /** Whether she's on this display; not a moment longer than she may be, also right after the device slept. */
    val here: Boolean get() = stay.left(SystemClock.elapsedRealtime()) > 0

    /** Whether she came because something's happening here, rather than by herself. */
    var hurried = false
        private set

    /** Whether that woke her, on the display she was on before. */
    var woken = false
        private set

    /** Whether she's hiding here, in a game of hide and seek: whoever touches her has found her ([found]). */
    var hiding = false
        private set

    /** Whether she's only here to look for a spot to hide, while they count: not for long, and in a hurry when she goes. */
    var looking = false
        private set

    /** When somebody touched her: an answer from before that may still say that she's hiding. */
    private var foundAt = -FOUND_MS
    private const val FOUND_MS = 2_000L

    /** Somebody touched her where she's hiding. Home Assistant has her say so; a second touch isn't another game. */
    fun found(c: Context) {
        hiding = false
        foundAt = SystemClock.elapsedRealtime()
        val app = c.applicationContext
        scope.launch {
            try {
                HomeAssistant.from(app)?.foundHer(Room.id(app))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Still hiding, as Home Assistant says with its next answer, so the next touch tries again.
                Logs.i("Figure", "Couldn't say that she's been found: ${e.message}")
            }
        }
    }

    /** What's going on here [now], or null when no screen here could show her: another app is in front, or she's off. */
    fun says(c: Context, now: Scene?) {
        if (now == scene) return
        scene = now
        asking?.cancel()
        val app = c.applicationContext
        asking = scope.launch { if (now == null) gone(app) else ask(app, now) }
    }

    private val over = Runnable { if (stay.over(SystemClock.elapsedRealtime())) FigureShow.lost() }

    /** Asks for as long as [now] is what's going on here. */
    private suspend fun ask(c: Context, now: Scene) {
        while (true) {
            val asked = SystemClock.elapsedRealtime()
            val answer = try {
                request(c, now)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // A Home Assistant that's down is logged by the rest of the app (Outage). Without it she's nowhere.
                if (e is HaHttpException && e.code == 404) FigureShow.unknown()
                null
            }
            when {
                answer == null -> delay(AGAIN_MS)
                answer.here -> {
                    val had = stay.has // her time here may have run out while this was on its way
                    val hid = hiding
                    hiding = answer.hiding && SystemClock.elapsedRealtime() - foundAt > FOUND_MS
                    looking = answer.looking
                    granted(asked, answer.ms)
                    if (had && hid != hiding) FigureShow.hidesOrNot()
                    if (!had) {
                        hurried = answer.hurry
                        woken = answer.woken
                        FigureShow.comes()
                    }
                }
                stay.has -> {
                    hiding = false
                    if (answer.hurry) goes(hurry = true) else if (!leaves(c, now)) continue
                }
                SystemClock.elapsedRealtime() - asked < AGAIN_MS -> delay(AGAIN_MS) // Lena is stopping there
            }
        }
    }

    /** She may be here for [ms] from when that was [asked]. */
    private fun granted(asked: Long, ms: Long) {
        stay.granted(asked, ms)
        main.removeCallbacks(over)
        main.postDelayed(over, stay.left(SystemClock.elapsedRealtime()))
    }

    /** She leaves, and in the same breath she isn't here any more, or [FigureShow] would have her come right back in. */
    private suspend fun goes(hurry: Boolean) {
        FigureShow.goes(hurry)
        stay.gone()
        main.removeCallbacks(over)
    }

    /**
     * She leaves in her own time, with a show, and Home Assistant is asked all the while: whether she's needed somewhere
     * else by now, and then she's gone at once, and to have her here until she's out. Returns whether she has left; she
     * stays when she's wanted here after all.
     */
    private suspend fun leaves(c: Context, now: Scene): Boolean = coroutineScope {
        val show = launch { goes(hurry = false) }
        var stays = false
        val asks = launch {
            while (true) {
                val asked = SystemClock.elapsedRealtime()
                val answer = try {
                    request(c, now, leaving = true)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    null // without an answer her time here runs out ([over]), and that ends it
                }
                if (!stay.has) return@launch // she got out while this was on its way, and it mustn't bring her back
                if (answer != null && (answer.here || answer.hurry)) {
                    stays = answer.here
                    show.cancel()
                    return@launch
                }
                if (answer?.leaving == true) granted(asked, answer.ms) else delay(AGAIN_MS)
            }
        }
        show.join()
        asks.cancelAndJoin()
        if (show.isCancelled && !stays) goes(hurry = true)
        !stays
    }

    /** Nothing of Lena's is on this screen any more, so neither is she. */
    private suspend fun gone(c: Context) {
        hiding = false
        stay.gone()
        main.removeCallbacks(over)
        // Once is enough: one that doesn't get there is made up for by her time here running out.
        try {
            request(c, null)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Logs.i("Figure", "Couldn't say that she's gone from here: ${e.message}")
        }
    }

    private suspend fun request(c: Context, now: Scene?, leaving: Boolean = false): HomeAssistant.Whereabouts? {
        val house = HomeAssistant.from(c) ?: return null
        if (Room.info(c).value == null) return null // not registered yet
        if (stay.over(SystemClock.elapsedRealtime())) FigureShow.lost() // the device slept, say
        val body = JSONObject().put("id", Room.id(c)).put("run", run).put("number", ++number).put("kind", kind(c))
        if (now == null) body.put("gone", true)
        else body.put("shows", now.could).put("busy", now.happening).put("has", stay.has).put("leaving", leaving)
        return house.whereIsShe(body)
    }

    /** A TV, a tablet or anything that hangs on a wall, or a phone, which is with someone. */
    private fun kind(c: Context): String = when {
        Tv.isTv(c) -> "tv"
        DashboardActivity.isWallDisplay(c) || c.resources.configuration.smallestScreenWidthDp >= 600 -> "tablet"
        else -> "phone"
    }
}
