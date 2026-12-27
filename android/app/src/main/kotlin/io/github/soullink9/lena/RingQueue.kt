package io.github.soullink9.lena

/**
 * Everything that's ringing, the one on the screen first ([front]). Each has its own Stop: what comes while something
 * already rings waits behind it and has its turn next, so nothing is stopped by somebody who never saw it. A timer or an
 * alarm goes before a reminder, which only chimes once and shows for a minute.
 *
 * It never changes; [with] and [without] return the next one. Plain Kotlin, checked by tests/app/commands_check.
 */
class RingQueue(private val entries: List<Entry> = emptyList()) {

    /** One that rings, and since when (elapsed milliseconds). */
    data class Entry(val item: Countdown, val since: Long)

    /** What the screen shows and Stop stops, or null when nothing rings. */
    val front: Countdown? get() = entries.firstOrNull()?.item

    /** What rings behind it, in the order they'll have their turn. */
    val behind: List<Countdown> get() = entries.drop(1).map { it.item }

    val items: List<Countdown> get() = entries.map { it.item }

    /** With [item], which begins to ring at [now]. */
    fun with(item: Countdown, now: Long): RingQueue {
        val (reminders, ringing) = (entries + Entry(item, now)).partition { it.item.kind == CountdownKind.REMINDER }
        return RingQueue(ringing + reminders)
    }

    /**
     * Without the ones [meant], and without those nobody has stopped for [most] milliseconds at [now]: they've rung along
     * all that time, so they don't begin again once it's their turn. A reminder makes no sound while it waits, so it stays.
     */
    fun without(now: Long, most: Long, meant: (Countdown) -> Boolean): RingQueue = RingQueue(
        entries.filterNot { meant(it.item) || (it.item.kind != CountdownKind.REMINDER && now - it.since >= most) },
    )

    /** How much longer the one in front may ring at [now], when it may [most] milliseconds in all. */
    fun left(now: Long, most: Long): Long = entries.firstOrNull()?.let { (most - (now - it.since)).coerceAtLeast(0) } ?: 0
}
