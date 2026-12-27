// Stand-ins for the parts of the app Commands.kt uses, recording what it asked for.
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.TextStyle
import java.util.Locale

class Context

enum class CountdownKind { TIMER, ALARM, REMINDER }

data class Countdown(val id: String, val kind: CountdownKind, val at: Long, val label: String = "", val durationMs: Long = 0,
                     val pausedLeft: Long = 0, val repeat: Set<DayOfWeek> = emptySet(), val minuteOfDay: Int = 0, val skip: Set<LocalDate> = emptySet(),
                     val snoozed: Boolean = false) {
    val paused get() = pausedLeft > 0
    fun left(now: Long) = if (paused) pausedLeft else at - now
    fun name(c: Context) = when (kind) {
        CountdownKind.TIMER -> Commands.timerName(label, durationMs)
        CountdownKind.ALARM -> if (snoozed) "snoozed alarm" else "${Timers.clock(c, at)} alarm"
        CountdownKind.REMINDER -> "Reminder: $label"
    }
}

class State<T>(var value: T)

/** What the last sentence did: "timer 600000 pasta", "alarm 06:45", "alarm 07:00 on 2027-01-02",
 * "alarm 06:30 every weekday", "cancel 2", "skip 2 2027-01-02", "stop", "snooze". */
val did = mutableListOf<String>()

object Ringing {
    const val SNOOZE_MS = 600_000L
    val now = State<Countdown?>(null)
    private var queue = RingQueue()
    fun start(item: Countdown) { queue = queue.with(item, 0); now.value = queue.front }
    fun stop(c: Context, meant: ((Countdown) -> Boolean)? = null) {
        val front = now.value?.id
        queue = queue.without(0, 600_000, meant ?: { it.id == front })
        now.value = queue.front
        did += if (meant == null) "stop" else "stop all"
    }
    fun snooze(c: Context, ms: Long = SNOOZE_MS) {
        val item = now.value!!
        stop(c)
        did.removeLast()
        did += "snooze ${ms / 60_000}"
        Timers.list += Countdown("snoozed ${item.id}", item.kind, System.currentTimeMillis() + ms, item.label, snoozed = item.kind == CountdownKind.ALARM)
    }
}

/** The alarm volume, in this pretend device's 10% steps. */
object AlarmVolume {
    var now = 70
    fun level(c: Context) = now
    fun set(c: Context, percent: Int): Int? { now = (percent / 10 * 10).coerceIn(10, 100); did += "alarm volume $now"; return now }
    fun change(c: Context, louder: Boolean) = set(c, now + if (louder) 10 else -10)
}

object Timers {
    val list = mutableListOf<Countdown>()
    private var n = 0

    /** Whether Android would let an alarm ring (Alarms & reminders in its settings). */
    var allow = true
    fun allowed(c: Context) = allow
    fun all(c: Context) = list.sortedBy { it.at }
    fun addTimer(c: Context, ms: Long, label: String = ""): Countdown =
        Countdown("${n++}", CountdownKind.TIMER, System.currentTimeMillis() + ms, label.trim(), ms)
            .also { list += it; did += "timer $ms ${label.trim()}".trim() }
    fun addAlarm(c: Context, hour: Int, minute: Int, label: String = "", date: LocalDate? = null, repeat: Set<DayOfWeek> = emptySet()): Countdown {
        val now = ZonedDateTime.now()
        val at = date?.atTime(hour, minute)?.atZone(now.zone) ?: AlarmDays.next(repeat, hour, minute, now)
        did += "alarm %02d:%02d".format(hour, minute) + (if (label.isBlank()) "" else " ($label)") + (if (date != null) " on $date" else "") +
            if (repeat.isEmpty()) "" else " ${AlarmDays.spoken(repeat)}"
        return Countdown("${n++}", CountdownKind.ALARM, at.toInstant().toEpochMilli(), label, repeat = repeat, minuteOfDay = hour * 60 + minute).also { list += it }
    }
    fun skip(c: Context, id: String, day: LocalDate): Countdown? {
        did += "skip $id $day"
        change(id) {
            val next = AlarmDays.next(it.repeat, it.minuteOfDay / 60, it.minuteOfDay % 60, ZonedDateTime.now(), it.skip + day)
            it.copy(at = next.toInstant().toEpochMilli(), skip = it.skip + day)
        }
        return list.first { it.id == id }
    }
    fun cancel(c: Context, id: String) { list.removeIf { it.id == id }; did += "cancel $id" }
    private fun change(id: String, to: (Countdown) -> Countdown) = list.replaceAll { if (it.id == id) to(it) else it }
    fun pause(c: Context, id: String) { change(id) { it.copy(pausedLeft = it.left(System.currentTimeMillis())) }; did += "pause $id" }
    fun resume(c: Context, id: String) { change(id) { it.copy(at = System.currentTimeMillis() + it.pausedLeft, pausedLeft = 0) }; did += "resume $id" }
    fun leave(c: Context, id: String, left: Long) {
        change(id) { if (it.paused) it.copy(pausedLeft = left) else it.copy(at = System.currentTimeMillis() + left) }
        did += "leave $id ${(left + 500) / 1000}"
    }
    fun spoken(ms: Long): String = "${(ms + 500) / 1000} s"
    fun clock(c: Context, at: Long): String = java.text.SimpleDateFormat("HH:mm").format(java.util.Date(at))
    fun day(at: Long): String = "on " + Instant.ofEpochMilli(at).atZone(ZoneId.systemDefault()).dayOfWeek.getDisplayName(TextStyle.FULL, Locale.US)
    fun rings(item: Countdown): String = day(item.at)
}

/** Camera mode: on in these checks; opening it is recorded. */
object Cameras {
    var on = true
    fun available(c: Context) = on
    fun open(c: Context, asked: String = "") { did += "cameras" }
}

/** What's on the screen: whether the integration looks after what's asked for it. */
object Shows {
    var hers = false
}

/** Tuning her to a room: opening it is recorded. */
object RoomActivity {
    fun open(c: Context) { did += "tune" }
}
