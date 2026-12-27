package io.github.soullink9.lena

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.ZonedDateTime

/**
 * The days someone named for an alarm: "tomorrow" ([date]), "on Saturday" ([on]: the next one, once), "every weekday"
 * ([every]: again and again). [used] is which of their words that took, so what's left holds only the time. [unclear]: they
 * said something about days that this can't do ("every other Friday", "on March 3rd"), so no alarm may be set by it.
 *
 * Plain Kotlin, checked by tests/app/commands_check. English only, as [Commands] is.
 */
data class AlarmDays(
    val every: Set<DayOfWeek> = emptySet(),
    val on: Set<DayOfWeek> = emptySet(),
    val date: LocalDate? = null,
    val used: Set<Int> = emptySet(),
    val unclear: Boolean = false,
    /** "Next Saturday": said on a Saturday, that isn't today. */
    private val notToday: Boolean = false,
) {
    /** Whether any day was named at all. */
    val named: Boolean get() = every.isNotEmpty() || on.isNotEmpty() || date != null

    /**
     * The dates of an alarm at [hour]:[minute] that rings once on each day named, soonest first. Empty when none was, or
     * only today: that's an alarm for the next time the clock shows it.
     */
    fun dates(hour: Int, minute: Int, now: ZonedDateTime): List<LocalDate> = date?.let { if (it == now.toLocalDate()) emptyList() else listOf(it) } ?: on.map { day ->
        val from = if (notToday && now.dayOfWeek == day) now.toLocalDate().plusDays(1).atStartOfDay(now.zone) else now
        next(setOf(day), hour, minute, from).toLocalDate()
    }.sorted()

    companion object {
        val ALL: Set<DayOfWeek> = DayOfWeek.entries.toSet()
        val WEEKEND: Set<DayOfWeek> = setOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY)
        val WEEKDAYS: Set<DayOfWeek> = ALL - WEEKEND

        private val NAMES = DayOfWeek.entries.associateBy { it.name.lowercase() }
        private val PARTS = setOf("morning", "afternoon", "evening", "night")
        private val UP_TO = setOf("to", "through", "thru", "till", "until")

        /** What's said about days that isn't understood here; whoever answers gets the whole sentence instead. */
        private val BEYOND = setOf(
            "other", "except", "but", "not", "unless", "week", "weeks", "fortnight", "month", "months", "year", "days", "st", "nd", "rd", "th",
            "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
            "christmas", "xmas", "easter", "thanksgiving", "halloween", "eve", "holiday", "holidays", "birthday",
        )

        /** Until this hour it's still the night before to somebody who's up: their "tomorrow" is the morning that's coming. */
        private const val NIGHT_ENDS = 4L

        /** Finds the days in a sentence's [words] ([Commands.words]), said at [now]. */
        fun of(words: List<String>, now: ZonedDateTime): AlarmDays {
            val today = now.toLocalDate()
            val days = mutableSetOf<DayOfWeek>()
            val used = mutableSetOf<Int>()
            var repeats = false
            var date: LocalDate? = null
            var notToday = false
            var i = 0
            while (i < words.size) {
                val word = words[i]
                val before = words.getOrNull(i - 1)
                val after = words.getOrNull(i + 1)
                val day = NAMES[word.removeSuffix("s")]
                // "week days" and "week end", as some speech-to-text writes them
                val joined = if (word == "week" && after in setOf("day", "days", "end", "ends")) word + after else word
                var last = i
                when {
                    word == "every" || word == "each" -> {
                        repeats = true
                        if (after == "single") last++
                        // "Every morning" is every day; the morning itself says which time is meant.
                        if (words.getOrNull(last + 1) == "day") last++
                        else if (words.getOrNull(last + 1) !in PARTS) {
                            used += i..last
                            i = last + 1
                            continue
                        }
                        days += ALL
                    }
                    word == "everyday" || word == "daily" -> { repeats = true; days += ALL }
                    joined.startsWith("weekday") || joined.startsWith("weekend") -> {
                        if (joined != word) last++
                        // "This weekend" comes once.
                        if (!joined.startsWith("weekend") || before !in setOf("this", "the")) repeats = true
                        days += if (joined.startsWith("weekday")) WEEKDAYS else WEEKEND
                    }
                    day != null -> {
                        if (word.endsWith("ays")) repeats = true // "Saturdays", or "Saturday's": only cancelling is about that
                        if (before == "next" && day == today.dayOfWeek) notToday = true
                        val end = if (after in UP_TO) words.getOrNull(i + 2)?.let { NAMES[it.removeSuffix("s")] } else null
                        if (end != null) {
                            repeats = true
                            days += generateSequence(day) { if (it == end) null else it.plus(1) }
                            last = i + 2
                        } else days += day
                    }
                    word == "tomorrow" || word == "tomorrows" -> {
                        val dayAfter = i >= 2 && words[i - 1] == "after" && words[i - 2] == "day"
                        if (dayAfter) used += i - 2 until i
                        date = now.minusHours(NIGHT_ENDS).toLocalDate().plusDays(if (dayAfter) 2 else 1)
                    }
                    word == "today" || word == "todays" -> date = today
                    word.removeSuffix("s") in PARTS && word.endsWith("s") -> { // "Saturday mornings", "in the mornings"
                        repeats = true
                        if (words.none { NAMES[it.removeSuffix("s")] != null || it.startsWith("week") }) days += ALL
                        i++
                        continue
                    }
                    else -> { i++; continue }
                }
                used += i..last
                i = last + 1
            }
            val left = words.filterIndexed { at, _ -> at !in used }
            val unclear = left.any { it in BEYOND } || (date != null && days.isNotEmpty()) || (repeats && days.isEmpty()) ||
                ("every" in words && "second" in words) // "every second Friday"
            return AlarmDays(if (repeats) days else emptySet(), if (repeats) emptySet() else days, date, used, unclear, notToday)
        }

        /** The next time after [now] that the clock shows [hour]:[minute] on one of [days] (none: any day), leaving out [skip]. */
        fun next(days: Set<DayOfWeek>, hour: Int, minute: Int, now: ZonedDateTime, skip: Set<LocalDate> = emptySet()): ZonedDateTime =
            generateSequence(now.toLocalDate()) { it.plusDays(1) }
                .filter { (days.isEmpty() || it.dayOfWeek in days) && it !in skip }
                .map { it.atTime(hour, minute).atZone(now.zone) }
                .first { it.isAfter(now) }

        /** "every day", "every weekday", "every Saturday and Sunday": how she says what repeats. */
        fun spoken(days: Set<DayOfWeek>): String = when (days) {
            ALL -> "every day"
            WEEKDAYS -> "every weekday"
            else -> "every " + list(days.sorted().map { name(it) })
        }

        /** "Saturday" */
        fun name(day: DayOfWeek): String = day.name.lowercase().replaceFirstChar { it.uppercase() }

        /** "Monday", "Monday and Friday", "Monday, Wednesday and Friday" */
        fun list(words: List<String>): String =
            if (words.size < 2) words.joinToString() else words.dropLast(1).joinToString(", ") + " and " + words.last()
    }
}
