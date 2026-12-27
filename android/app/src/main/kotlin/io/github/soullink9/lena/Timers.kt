package io.github.soullink9.lena

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Alarm
import androidx.compose.material.icons.outlined.NotificationsActive
import androidx.compose.material.icons.outlined.PauseCircle
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit
import java.util.Date
import java.util.Locale
import java.util.UUID

/**
 * A timer (rings after a while), an alarm (rings at a time of day), or a reminder (says something at a
 * time, set by her set_reminder tool).
 */
enum class CountdownKind { TIMER, ALARM, REMINDER }

/**
 * One of Lena's timers or alarms: when it rings ([at], wall-clock milliseconds), what it's for, and for a
 * timer how long it was set for.
 */
data class Countdown(
    val id: String,
    val kind: CountdownKind,
    val at: Long,
    val label: String = "",
    val durationMs: Long = 0,
    /** For a copy of one of Home Assistant's timers: its id there, so cancelling here cancels it there too. */
    val haId: String = "",
    /** For a paused timer: how much was left (milliseconds). 0 while it runs. */
    val pausedLeft: Long = 0,
    /** For an alarm that repeats: the days it rings on. Empty for one that rings once. */
    val repeat: Set<DayOfWeek> = emptySet(),
    /** For an alarm that repeats: its time of day, in minutes after midnight ([at] can be late, after a restart). */
    val minuteOfDay: Int = 0,
    /** For an alarm that repeats: the days it leaves out. */
    val skip: Set<LocalDate> = emptySet(),
    /** An alarm that has rung and was snoozed: it's still that alarm, only later. */
    val snoozed: Boolean = false,
) {
    /** Whether it's paused: kept and shown, but it doesn't ring until it's resumed. */
    val paused: Boolean get() = pausedLeft > 0

    /** How long is left at [now], which stands still while it's paused. */
    fun left(now: Long): Long = if (paused) pausedLeft else at - now

    /** "10 minute timer", "pasta timer", "7:30 AM alarm": how she speaks of it. */
    fun name(c: Context): String = when (kind) {
        CountdownKind.TIMER -> Commands.timerName(label, durationMs)
        CountdownKind.ALARM -> (if (snoozed) "snoozed alarm" else "${Timers.clock(c, at)} alarm") + if (label.isNotBlank()) " ($label)" else ""
        CountdownKind.REMINDER -> "Reminder: $label"
    }
}

/**
 * Lena's own timers and alarms, on this device: set by voice (see [Commands]) or in Settings → Alarms &
 * timers. They ring here ([Ringing]) with the alarm sound, show on the dashboards and the screensaver,
 * and she can say how long is left or cancel them.
 *
 * Each is set with Android's alarm clock (AlarmManager.setAlarmClock), the same as a clock app's, so it
 * rings on time even while the tablet sleeps; they're set again after a restart ([BootReceiver]). The
 * list is kept in the app's preferences.
 */
object Timers {
    private const val PREFS = "lena_timers"
    private const val KEY = "countdowns"
    const val EXTRA_ID = "countdown_id"

    /** Soonest first; the paused ones, which have no time to ring at, after them. */
    private val ORDER = compareBy<Countdown>({ it.paused }, { if (it.paused) it.pausedLeft else it.at })

    private val list = MutableStateFlow<List<Countdown>?>(null)

    /** Every timer and alarm still to ring, soonest first, then the paused ones, for screens to show. */
    fun items(c: Context): StateFlow<List<Countdown>?> {
        if (list.value == null) list.value = read(c)
        return list
    }

    /** What's set now, soonest first, then the paused ones. */
    fun all(c: Context): List<Countdown> = items(c).value.orEmpty()

    /**
     * Whether Android lets Lena set alarms that ring on time. It does by itself (USE_EXACT_ALARM in the
     * manifest, SCHEDULE_EXACT_ALARM on Android 12, nothing needed on Android 11); where someone has turned
     * that off, she says so ([Commands], Settings → Alarms and timers) rather than setting one that never rings.
     */
    fun allowed(c: Context): Boolean =
        !Compat.asksForExactAlarms || c.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()

    /** Sets a timer that rings after [durationMs]. */
    fun addTimer(c: Context, durationMs: Long, label: String = "", haId: String = ""): Countdown =
        add(c, Countdown(UUID.randomUUID().toString(), CountdownKind.TIMER, System.currentTimeMillis() + durationMs, label.trim(), durationMs, haId))

    /**
     * A Home Assistant timer that changed (more time, paused, resumed): its copy here follows. One this
     * device has no copy of (it was paused before the app kept paused timers, say) is added, so a timer that
     * runs in Home Assistant always rings here.
     */
    fun updateFromHa(c: Context, haId: String, secondsLeft: Long, active: Boolean, label: String) {
        if (haId.isBlank()) return
        val left = secondsLeft.coerceAtLeast(1) * 1000
        val old = all(c).firstOrNull { it.haId == haId }
            ?: Countdown(UUID.randomUUID().toString(), CountdownKind.TIMER, 0, label.trim(), left, haId)
        replace(c, if (active) old.running(left) else old.copy(pausedLeft = left))
    }

    /** Pauses a timer: it stays in the list with the time it had left, and doesn't ring. */
    fun pause(c: Context, id: String) {
        val item = all(c).firstOrNull { it.id == id && it.kind == CountdownKind.TIMER && !it.paused } ?: return
        replace(c, item.copy(pausedLeft = item.left(System.currentTimeMillis()).coerceAtLeast(1_000)))
    }

    /** Resumes a paused timer: it rings once the time it had left has passed. */
    fun resume(c: Context, id: String) {
        val item = all(c).firstOrNull { it.id == id && it.paused } ?: return
        replace(c, item.running(item.pausedLeft))
    }

    /**
     * Pauses or resumes one from its buttons. A copy of a Home Assistant timer changes there first and here
     * only once that worked, so the two never disagree about whether it's running; throws when it didn't.
     */
    suspend fun setPaused(c: Context, item: Countdown, paused: Boolean) {
        if (item.haId.isNotBlank()) {
            val ha = HomeAssistant.from(c) ?: throw java.io.IOException("Home Assistant isn't set up")
            ha.pauseHaTimer(item.haId, paused)
        }
        if (paused) pause(c, item.id) else resume(c, item.id)
    }

    /** Gives a timer [left] milliseconds from now, or once it's resumed ("add 5 minutes to the timer"). */
    fun leave(c: Context, id: String, left: Long) {
        val item = all(c).firstOrNull { it.id == id && it.kind == CountdownKind.TIMER } ?: return
        replace(c, if (item.paused) item.copy(pausedLeft = left) else item.running(left))
    }

    /** What rang ([item]) rings again in [ms], as what it was: an alarm can be snoozed once more, and is still "my alarm". */
    fun snooze(c: Context, item: Countdown, ms: Long): Countdown = when (item.kind) {
        CountdownKind.TIMER -> addTimer(c, ms, item.label)
        CountdownKind.ALARM -> add(c, Countdown(UUID.randomUUID().toString(), CountdownKind.ALARM, System.currentTimeMillis() + ms, item.label, snoozed = true))
        CountdownKind.REMINDER -> addReminder(c, System.currentTimeMillis() + ms, item.label)
    }

    /** The same timer, running, with [left] milliseconds to go. */
    private fun Countdown.running(left: Long) = copy(at = System.currentTimeMillis() + left, pausedLeft = 0)

    /** Puts [item] in place of the one with its id, and sets or clears its alarm to match. */
    private fun replace(c: Context, item: Countdown) {
        disarm(c, item.id)
        save(c, all(c).filterNot { it.id == item.id } + item)
        if (!item.paused) arm(c, item)
    }

    /**
     * Cancels one, here and, for a copy of a Home Assistant timer, there too (in the background: if Home
     * Assistant can't be reached, it simply never rings here).
     */
    fun cancelEverywhere(c: Context, id: String) {
        val item = all(c).firstOrNull { it.id == id }
        cancel(c, id)
        val ha = HomeAssistant.from(c)
        if (item != null && item.haId.isNotBlank() && ha != null) {
            kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.Dispatchers.IO).launch {
                runCatching { ha.cancelHaTimer(item.haId) }.onFailure { Logs.w("Timers", "Couldn't cancel it in Home Assistant too", it) }
            }
        }
    }

    /**
     * Sets an alarm for [hour]:[minute]: on [date], or again and again on the days in [repeat]; with neither, the next
     * time the clock shows it (today if it's still to come, otherwise tomorrow). A date that's gone counts as none.
     */
    fun addAlarm(c: Context, hour: Int, minute: Int, label: String = "", date: LocalDate? = null, repeat: Set<DayOfWeek> = emptySet()): Countdown {
        val now = ZonedDateTime.now()
        val at = date?.atTime(hour, minute)?.atZone(now.zone)?.takeIf { it.isAfter(now) && repeat.isEmpty() }
            ?: AlarmDays.next(repeat, hour, minute, now)
        return add(c, Countdown(UUID.randomUUID().toString(), CountdownKind.ALARM, at.toInstant().toEpochMilli(), label.trim(),
            repeat = repeat, minuteOfDay = hour * 60 + minute))
    }

    /** Leaves out [day] of an alarm that repeats. Returns it with the next time it rings. */
    fun skip(c: Context, id: String, day: LocalDate): Countdown? {
        val item = all(c).firstOrNull { it.id == id && it.repeat.isNotEmpty() } ?: return null
        return item.copy(skip = item.skip + day).again().also { replace(c, it) }
    }

    /** An alarm that repeats, set to the next time it rings from now. Days it left out that are gone are forgotten. */
    private fun Countdown.again(): Countdown {
        val now = ZonedDateTime.now()
        val left = skip.filterNot { it.isBefore(now.toLocalDate()) }.toSet()
        return copy(at = AlarmDays.next(repeat, minuteOfDay / 60, minuteOfDay % 60, now, left).toInstant().toEpochMilli(), skip = left)
    }

    /** Sets a reminder: [message] said at [at] (wall-clock milliseconds). */
    fun addReminder(c: Context, at: Long, message: String): Countdown =
        add(c, Countdown(UUID.randomUUID().toString(), CountdownKind.REMINDER, at, message.trim()))

    /** Cancels one. */
    fun cancel(c: Context, id: String) {
        disarm(c, id)
        save(c, all(c).filterNot { it.id == id })
    }

    /** Takes one off the list as it rings, or sets it for its next day when it repeats, and returns it as it rings. */
    fun fired(c: Context, id: String): Countdown? {
        val item = all(c).firstOrNull { it.id == id && !it.paused } ?: return null
        if (item.repeat.isNotEmpty()) replace(c, item.again()) else save(c, all(c).filterNot { it.id == id })
        return item
    }

    /**
     * Sets every alarm again (Android forgets them on a restart or an update). Ones that should have rung
     * while the tablet was off ring in a few seconds if they're less than five minutes late, and are dropped
     * otherwise, or wait for their next day when they repeat. They go through the alarm clock too, since Android doesn't let an app start ringing
     * straight from its start-up. Paused ones stay as they are.
     */
    fun rearm(c: Context) {
        val now = System.currentTimeMillis()
        val (missed, coming) = all(c).partition { !it.paused && it.at <= now }
        val (late, gone) = missed.partition { now - it.at < 5 * 60_000 }
        val keep = coming + late.map { it.copy(at = now + 3_000) } + gone.filter { it.repeat.isNotEmpty() }.map { it.again() }
        save(c, keep)
        keep.filterNot { it.paused }.forEach { arm(c, it) }
    }

    private fun add(c: Context, item: Countdown): Countdown {
        save(c, all(c) + item)
        arm(c, item)
        Logs.i("Timers", "Set: ${item.name(c)}")
        Ringing.askForNotifications(c)
        return item
    }

    /** What fires it: [CountdownReceiver], one pending intent per countdown. */
    private fun firing(c: Context, id: String): PendingIntent = PendingIntent.getBroadcast(
        c, id.hashCode(),
        Intent(c, CountdownReceiver::class.java).putExtra(EXTRA_ID, id),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** Android's alarm clock, which also shows the alarm icon and opens Settings → Alarms and timers. */
    private fun arm(c: Context, item: Countdown) {
        val show = PendingIntent.getActivity(
            c, 0, Intent(c, SettingsActivity::class.java).setAction(SettingsActivity.ACTION_ALARMS),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val alarms = c.getSystemService(AlarmManager::class.java)
        try {
            alarms.setAlarmClock(AlarmManager.AlarmClockInfo(item.at, show), firing(c, item.id))
        } catch (e: SecurityException) {
            Logs.e("Timers", "Android didn't allow an exact alarm", e)
        }
    }

    private fun disarm(c: Context, id: String) {
        c.getSystemService(AlarmManager::class.java).cancel(firing(c, id))
    }

    private fun read(c: Context): List<Countdown> {
        val text = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, "[]") ?: "[]"
        val array = runCatching { JSONArray(text) }.getOrDefault(JSONArray())
        return List(array.length()) { i ->
            val o = array.getJSONObject(i)
            Countdown(
                id = o.optString("id"),
                kind = runCatching { CountdownKind.valueOf(o.optString("kind")) }.getOrDefault(CountdownKind.TIMER),
                at = o.optLong("at"),
                label = o.optString("label"),
                durationMs = o.optLong("duration"),
                haId = o.optString("ha_id"),
                pausedLeft = o.optLong("paused_left"),
                repeat = daysOf(o.optJSONArray("repeat")),
                minuteOfDay = o.optInt("minute_of_day"),
                skip = o.optJSONArray("skip")?.let { days -> List(days.length()) { LocalDate.ofEpochDay(days.optLong(it)) }.toSet() }.orEmpty(),
                snoozed = o.optBoolean("snoozed"),
            )
        }.sortedWith(ORDER)
    }

    private fun save(c: Context, items: List<Countdown>) {
        val sorted = items.sortedWith(ORDER)
        val array = JSONArray()
        sorted.forEach {
            array.put(JSONObject().put("id", it.id).put("kind", it.kind.name).put("at", it.at).put("label", it.label)
                .put("duration", it.durationMs).put("ha_id", it.haId).put("paused_left", it.pausedLeft)
                .put("repeat", daysTo(it.repeat)).put("minute_of_day", it.minuteOfDay)
                .put("skip", JSONArray(it.skip.map { day -> day.toEpochDay() })).put("snoozed", it.snoozed))
        }
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, array.toString()).apply()
        list.value = sorted
    }

    /** Days as Home Assistant and the app's preferences have them: 1 for Monday to 7 for Sunday. */
    fun daysTo(days: Set<DayOfWeek>): JSONArray = JSONArray(days.map { it.value }.sorted())

    /** The days in [array] ([daysTo]); anything that isn't one is left out. */
    fun daysOf(array: JSONArray?): Set<DayOfWeek> =
        if (array == null) emptySet() else List(array.length()) { array.optInt(it) }.filter { it in 1..7 }.map { DayOfWeek.of(it) }.toSet()

    // ---- Words ------------------------------------------------------------------------------

    /** "1 hour 5 minutes", "90 seconds", as she says a length of time. */
    fun spoken(ms: Long): String {
        val total = (ms + 500) / 1000
        val h = total / 3600
        val m = (total % 3600) / 60
        val s = total % 60
        val parts = listOfNotNull(
            if (h > 0) "$h hour${if (h == 1L) "" else "s"}" else null,
            if (m > 0) "$m minute${if (m == 1L) "" else "s"}" else null,
            if (s > 0 && h == 0L) "$s second${if (s == 1L) "" else "s"}" else null,
        )
        return parts.joinToString(" ").ifEmpty { "0 seconds" }
    }

    /** "4:05" or "1:02:30", for a countdown on screen. */
    fun countdown(ms: Long): String {
        val total = (ms.coerceAtLeast(0) + 999) / 1000
        val h = total / 3600
        val m = (total % 3600) / 60
        val s = total % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
    }

    /** The time of day in the phone's own format ("7:30 AM" or "07:30"). */
    fun clock(c: Context, at: Long): String = android.text.format.DateFormat.getTimeFormat(c).format(Date(at))

    /** "today", "tomorrow", "on Saturday", or for a day further away "on Saturday, January 2". */
    fun day(at: Long): String = when (daysAway(at)) {
        0L -> "today"
        1L -> "tomorrow"
        in 2L..6L -> "on " + format("EEEE", at)
        else -> "on " + format("EEEE, MMMM d", at)
    }

    /** When an alarm rings, as she says it after the time: "tomorrow", or "every weekday, next on Monday". A snoozed one says so itself. */
    fun rings(item: Countdown): String =
        if (item.repeat.isEmpty()) day(item.at) else "${AlarmDays.spoken(item.repeat)}, next ${day(item.at)}"

    /** The time it rings, short, for a screen: "7:30 AM", with the day when that's after tomorrow ("Sat 7:30 AM"). */
    fun brief(c: Context, at: Long): String = when (daysAway(at)) {
        0L, 1L -> clock(c, at)
        in 2L..6L -> format("EEE", at) + " " + clock(c, at)
        else -> format("MMM d", at) + ", " + clock(c, at)
    }

    /** How many midnights there are until [at]. */
    private fun daysAway(at: Long): Long =
        ChronoUnit.DAYS.between(LocalDate.now(), Instant.ofEpochMilli(at).atZone(ZoneId.systemDefault()).toLocalDate())

    /** In English, as the words around it are. */
    private fun format(pattern: String, at: Long): String = SimpleDateFormat(pattern, Locale.US).format(Date(at))
}

/** An alarm or timer's time came: it rings. */
class CountdownReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getStringExtra(Timers.EXTRA_ID) ?: return
        val item = Timers.fired(context, id) ?: return
        if (item.kind != CountdownKind.REMINDER) return Ringing.start(context, item)
        // Android waits about ten seconds for this, and lets it ring from the background meanwhile.
        val waiting = goAsync()
        CoroutineScope(Dispatchers.Main).launch {
            try {
                if (DisplaySync.isHere(context, item)) Ringing.start(context, item)
            } finally {
                waiting.finish()
            }
        }
    }
}

/**
 * The next timer or alarm, small, for the dashboards' bar and the screensaver: a timer counts down by
 * the second, an alarm shows its time. A paused timer shows too, beside whatever rings next. Nothing when
 * none is set.
 */
@Composable
fun NextCountdown(
    modifier: Modifier = Modifier,
    color: Color = MaterialTheme.colorScheme.onSurface,
    style: TextStyle = MaterialTheme.typography.labelLarge,
) {
    val context = LocalContext.current
    val items by Timers.items(context).collectAsState()
    val shown = items.orEmpty().let { all -> listOfNotNull(all.firstOrNull { !it.paused }, all.firstOrNull { it.paused }) }
    if (shown.isEmpty()) return
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            now = System.currentTimeMillis()
            delay(1_000)
        }
    }
    Row(verticalAlignment = Alignment.CenterVertically, modifier = modifier) {
        shown.forEachIndexed { i, next ->
            if (i > 0) Spacer(Modifier.width(14.dp))
            Icon(if (next.paused) Icons.Outlined.PauseCircle else countdownIcon(next.kind), null, tint = color, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            val text = when (next.kind) {
                CountdownKind.TIMER -> (if (next.paused) "Paused · " else "") + Timers.countdown(next.left(now)) +
                    if (next.label.isNotBlank()) " · ${next.label}" else ""
                CountdownKind.ALARM -> Timers.brief(context, next.at)
                CountdownKind.REMINDER -> Timers.brief(context, next.at) + " · " + next.label
            }
            Text(text, color = color, style = style, maxLines = 1)
        }
    }
}

/** The icon for a timer, an alarm or a reminder. */
fun countdownIcon(kind: CountdownKind) = when (kind) {
    CountdownKind.TIMER -> Icons.Outlined.Timer
    CountdownKind.ALARM -> Icons.Outlined.Alarm
    CountdownKind.REMINDER -> Icons.Outlined.NotificationsActive
}
