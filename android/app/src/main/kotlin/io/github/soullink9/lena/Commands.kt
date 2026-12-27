package io.github.soullink9.lena

import android.content.Context
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.Calendar

/**
 * What Lena handles herself, on this device, before anything goes to Assist: her timers and
 * alarms ([Timers]), and "stop" or "snooze" while one rings ([Ringing]). These answer at once and work
 * without a connection.
 *
 * It only takes a sentence that is plainly about a timer or an alarm ("set a 10 minute pasta timer",
 * "wake me up at 6:45", "how long is left", "cancel my alarm"); anything longer or less clear goes on to
 * whoever answers. For an alarm she has to know every word ([ALARM_TALK]): "the smoke alarm is beeping" or "turn on the
 * house alarm" isn't about an alarm clock, and nobody may be told that they don't have any alarms while there's a fire. When she has to ask back ("For what time?"), the next thing said may be only the
 * answer to that ([Asked]). English only, as the wake words and the stop word are.
 */
object Commands {

    /** Longer than this, it's probably more than a timer request ("…and then remind me to…"): not ours. */
    private const val MAX_WORDS = 16

    private val CANCEL = setOf("cancel", "delete", "remove", "clear", "stop", "dismiss", "end", "kill")
    private val PAUSE = setOf("pause", "hold")
    private val RESUME = setOf("resume", "unpause", "continue", "restart")
    private val TURN = setOf("turn", "switch", "shut")
    private val ASK = setOf("how", "what", "when", "which", "whats", "list", "show", "is", "are", "do", "any")
    private val MINE = setOf("my", "the", "any", "set", "have", "timers", "alarms", "next")
    private val UNITS = mapOf(
        "hour" to 3_600_000L, "hours" to 3_600_000L, "hr" to 3_600_000L, "hrs" to 3_600_000L, "h" to 3_600_000L,
        "minute" to 60_000L, "minutes" to 60_000L, "min" to 60_000L, "mins" to 60_000L, "m" to 60_000L,
        "second" to 1_000L, "seconds" to 1_000L, "sec" to 1_000L, "secs" to 1_000L, "s" to 1_000L,
    )
    private val ONES = mapOf(
        "zero" to 0, "oh" to 0, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5, "six" to 6, "seven" to 7,
        "eight" to 8, "nine" to 9, "ten" to 10, "eleven" to 11, "twelve" to 12, "thirteen" to 13, "fourteen" to 14,
        "fifteen" to 15, "sixteen" to 16, "seventeen" to 17, "eighteen" to 18, "nineteen" to 19,
    )
    private val TENS = mapOf("twenty" to 20, "thirty" to 30, "forty" to 40, "fifty" to 50, "sixty" to 60, "seventy" to 70,
        "eighty" to 80, "ninety" to 90)

    /** What an alarm volume sentence is about, and the words that make it one ([ringVolume]). */
    private val RINGS = setOf("alarm", "alarms", "timer", "timers")
    private val VOLUME = setOf("volume", "loudness", "louder", "quieter", "softer")
    private val QUIETER = setOf("quieter", "softer", "lower", "down", "decrease", "reduce")
    private val LOUDER = setOf("louder", "higher", "up", "raise", "increase")

    /** Asking her to find out how she hears best where this display hangs ([RoomActivity]). */
    private val TUNE = Regex("(hey |lena |please |can you |could you )*(tune|calibrate|adjust) yourself( (to|for|in) (this|the) (room|kitchen|bedroom|living room|office|hallway|bathroom))?( please)?")

    /** Every word such a sentence may have, besides a number. */
    private val VOLUME_TALK = RINGS + VOLUME + QUIETER + LOUDER + setOf(
        "loud", "quiet", "too", "percent", "turn", "set", "make", "change", "put", "ring", "rings", "ringing", "sound",
        "how", "what", "whats", "is", "are", "do", "the", "my", "your", "all", "it", "its", "to", "at", "of", "for", "by",
        "and", "a", "an", "bit", "little", "lot", "much", "please", "hey", "lena", "can", "could", "would", "you", "i", "want",
    )

    /** Words that aren't a timer's name: what's left of "set me a timer for…" once the time is taken out. */
    private val FILLER = setOf(
        "set", "start", "make", "create", "put", "on", "add", "a", "an", "the", "my", "me", "timer", "timers", "for",
        "called", "named", "please", "new", "of", "and", "lena", "hey", "can", "you", "could", "would", "will", "i",
        "want", "need", "to", "give", "up", "okay", "ok", "now", "just", "another", "one", "go", "off", "in",
    )

    /** The words an answer to "For what time?" may have besides the time and the day itself. */
    private val TIME_TALK = setOf(
        "am", "pm", "oclock", "o", "oh", "half", "quarter", "past", "after", "to", "till", "before", "noon", "midday", "midnight",
        "morning", "mornings", "afternoon", "afternoons", "evening", "evenings", "night", "nights", "tonight", "at", "for", "on", "in", "the",
        "and", "this", "next", "make", "it", "lets", "say", "how", "about", "um", "uh", "please", "lena",
    )

    /** What an alarm is changed with. Setting another one isn't that, so her tools do it. */
    private val CHANGE = setOf("change", "move", "push", "shift", "switch", "postpone", "delay")

    /** Every word a sentence about her alarms may have, besides its time, its days and the alarm's own name. */
    private val ALARM_TALK = FILLER + TIME_TALK + RINGS + CANCEL + ASK + MINE + TURN + setOf(
        "wake", "skip", "get", "rid", "ring", "rings", "ringing", "go", "goes", "going", "got", "there", "both", "all", "every", "everything",
        "clock", "time", "will", "from", "today", "thanks", "thank", "alright", "tell",
    )

    /** What gives a timer more time, and what takes some off. */
    private val MORE = setOf("add", "extend", "increase", "lengthen", "give")
    private val LESS = setOf("take", "remove", "subtract", "shorten", "decrease", "reduce", "cut")

    /** Words that begin something else to do: "…and turn on the lights". */
    private val DOING = setOf(
        "turn", "switch", "shut", "play", "open", "close", "lock", "unlock", "dim", "brighten", "remind", "tell", "ask", "call", "text", "show",
        "start", "stop", "set", "put", "add", "make", "find", "announce", "cancel", "pause", "raise", "lower", "arm", "disarm", "read", "wake",
        "run", "get", "let", "check", "what", "whats", "how", "when", "who", "is", "are", "do",
    )

    /**
     * Something she asked back, and what to do with the answer: [finish] gets the words said next, and returns null when
     * they're about something else after all.
     */
    private class Asked(val at: Long, val finish: (List<String>) -> String?)
    private var asked: Asked? = null

    /** How long the next thing said may be the answer: she has to say the question first, and they to think. */
    private const val ANSWER_MS = 60_000L

    /** Asks [question] back, and has [finish] take the answer. */
    private fun ask(question: String, finish: (List<String>) -> String?): String {
        asked = Asked(System.currentTimeMillis(), finish)
        return question
    }

    /**
     * Handles [question] if it's one of hers, and returns what she says back; null when it isn't, so it
     * goes to whoever answers. With [timersHere] false (the display is an Assist satellite, so Home
     * Assistant keeps its timers), timers go on to Assist or her tools, which use Home Assistant's own; the
     * copy that rings here comes back from Home Assistant. With [screens] false (in the car, on a watch), nothing
     * that would open a screen is hers. The cameras are only when [Shows.hers] says that the integration doesn't look after
     * them: it knows every way of asking, which camera is meant and on which display.
     */
    fun handle(c: Context, question: String, timersHere: Boolean = true, screens: Boolean = true): String? {
        val words = words(question)
        if (words.isEmpty() || words.size > MAX_WORDS) return null
        val text = words.joinToString(" ")

        // While one rings: "stop", "snooze", "turn it off".
        if (Ringing.now.value != null) {
            if (text in setOf("stop", "stop it", "ok stop", "okay stop", "stop that", "turn it off", "dismiss", "enough", "thats enough", "cancel")) {
                Ringing.stop(c)
                return "Stopped." + alsoRinging(c)
            }
            if (words.first() == "snooze") {
                // "Snooze", or for as long as they say, up to an hour.
                val long = duration(words)?.first?.takeIf { it in 60_000L..3_600_000L } ?: Ringing.SNOOZE_MS
                Ringing.snooze(c, long)
                return "Snoozed for ${Timers.spoken(long)}." + alsoRinging(c)
            }
        }

        // The answer to what she asked just before ("7 am", "the pasta one"). Only the very next thing said can be.
        val before = asked
        asked = null
        if (before != null && System.currentTimeMillis() - before.at < ANSWER_MS) before.finish(words)?.let { return it }

        // "Show the cameras", "show me the front door camera": camera mode, when it's on here (Settings →
        // Show the house's cameras), with the camera named in the spotlight.
        if (words.any { it == "camera" || it == "cameras" } && words.any { it in setOf("show", "open", "see", "view") }) {
            if (!screens || Shows.hers || !Cameras.available(c)) return null // Home Assistant or her may have something to say about cameras
            Cameras.open(c, asked = text)
            return "Here are the cameras."
        }

        // "Tune yourself to this room": the screen where she does.
        if (screens && TUNE.matches(text)) {
            RoomActivity.open(c)
            return "Let's see how well I can hear you in here."
        }

        ringVolume(c, words)?.let { return it }
        if (words.any { it in VOLUME }) return null // more than she handles here ("in the bedroom"): never an alarm at 7 for "volume to 7"

        val timer = words.any { it == "timer" || it == "timers" }
        val alarm = words.any { it == "alarm" || it == "alarms" } || WAKE_ME.containsMatchIn(text)
        // "How long is left?" names no timer, but means one when one is running.
        if (!timer && !alarm) {
            val howLong = words.first() == "how" && words.any { it == "left" || it == "remaining" || it == "longer" }
            return if (timersHere && howLong && Timers.all(c).any { it.kind == CountdownKind.TIMER }) status(c, CountdownKind.TIMER, words) else null
        }
        if (timer && !timersHere) return null
        // "Remind me…", "turn on the alarm system", "the alarm panel": things for Home Assistant or her, not a clock.
        if (words.any { it in setOf("remind", "reminder", "system", "panel", "security", "arm", "disarm", "armed", "siren", "sensor") }) return null
        // "…and turn on the lights": she does both halves, where this would only do the first.
        if (doesMore(words)) return null

        val first = words.first().let { if (it in setOf("please", "lena", "hey", "can", "could", "would")) words.firstOrNull { w -> w !in FILLER } ?: it else it }
        val off = text.contains("get rid of") || (words.any { it in TURN } && "off" in words)
        val stops = first in CANCEL || first == "skip" || off
        if (alarm && timer) {
            return if (stops && words.all { it in ALARM_TALK }) cancel(c, words, CountdownKind.TIMER) + " " + cancel(c, words, CountdownKind.ALARM) else null
        }
        if (alarm) return when {
            !aboutHers(c, words) || meansTheHouses(c, words, stops) -> null
            stops -> cancel(c, words, CountdownKind.ALARM)
            words.any { it == "left" || it == "remaining" } || (first in ASK && words.any { it in MINE }) -> status(c, CountdownKind.ALARM, words)
            else -> setAlarm(c, words, elsewhere = !timersHere)
        }
        return when {
            changesTimer(first, words) -> changeTimer(c, first, words.filter { it != "more" && it != "extra" })
            stops -> cancel(c, words, CountdownKind.TIMER)
            first in PAUSE -> pause(c, words, true)
            first in RESUME -> pause(c, words, false)
            // A question about hers ("when is my alarm", "what timers do I have"), not about timers in
            // general ("what is a timer circuit", which goes on to whoever answers).
            words.any { it == "left" || it == "remaining" } || (first in ASK && words.any { it in MINE }) -> status(c, CountdownKind.TIMER, words)
            else -> setTimer(c, words)
        }
    }

    private val WAKE_ME = Regex("^((hey|lena|please|can|could|would|will|you) )*wake me\\b")

    /** Whether there's a second thing to do in the sentence ("…and turn on the lights", "…then play some jazz"). */
    private fun doesMore(words: List<String>): Boolean = words.indices.any { i ->
        if (words[i] != "and" && words[i] != "then") return@any false
        val next = words.drop(i + 1).firstOrNull { it !in setOf("then", "also", "please", "can", "could", "you", "to") }
        next in DOING && !(next == "call" && words.getOrNull(words.indexOf("call") + 1) == "it")
    }

    /**
     * Whether every word of a sentence with an alarm in it is one that's said of an alarm clock ([ALARM_TALK]), or is its
     * time, its day or its name. The smoke alarm, the alarm of the house and whatever else is called that are hers to hear.
     */
    private fun aboutHers(c: Context, words: List<String>): Boolean {
        val days = AlarmDays.of(words, ZonedDateTime.now()).used
        val names = Timers.all(c).filter { it.kind == CountdownKind.ALARM }.flatMap { it.label.lowercase().split(" ") }
        val called = nameOf(words)?.second.orEmpty()
        return words.withIndex().all { (i, w) ->
            i in days || i in called || w in ALARM_TALK || w in names || w in UNITS || (w in PLACE_TALK && ("in" in words || "on" in words)) || isTimeTalk(w) || number(words, i) != null
        }
    }

    /**
     * Whether "the alarm" is rather the one of the house: turning it on, or asking whether it's on, isn't said of an alarm
     * clock, and with none set here, "turn off the alarm" can't be about one. "My alarm" and "alarms" are hers.
     */
    private fun meansTheHouses(c: Context, words: List<String>, stops: Boolean): Boolean {
        if ("my" in words || "alarms" in words || words.any { it == "wake" }) return false
        val onOrOff = "on" in words || "off" in words
        if (words.first() in setOf("is", "are") && onOrOff) return true
        val timeOrDay = AlarmDays.of(words, ZonedDateTime.now()).named || words.indices.any { number(words, it) != null || isClock(words[it]) }
        if (!stops && "on" in words && words.any { it in TURN || it == "put" } && !timeOrDay) return true
        val asks = stops || words.first() in ASK
        return asks && Ringing.now.value == null && Timers.all(c).none { it.kind == CountdownKind.ALARM }
    }

    /** "Your eggs timer is ringing too." after what was in front of it has been stopped. */
    private fun alsoRinging(c: Context): String = Ringing.now.value?.let {
        if (it.kind == CountdownKind.REMINDER) " ${it.name(c)}." else " Your ${it.name(c)} is ringing too."
    }.orEmpty()

    /**
     * Whether [said] only means that what's on the screen is to go: "close" or "go away" while something's up, and "stop"
     * as the [first] thing said to her. Once she has answered, "stop" and "thanks" end the conversation and leave the
     * picture where it is.
     */
    fun closesScreen(said: String, somethingUp: Boolean, first: Boolean): Boolean {
        val text = words(said).filter { it !in setOf("lena", "hey", "please", "ok", "okay") }.joinToString(" ")
        return somethingUp && (text in CLOSES || (first && text in STOPS))
    }

    private val CLOSES = setOf("close", "close it", "close that", "close this", "go away", "dismiss", "exit", "take it down", "take that down", "hide it", "hide that")
    private val STOPS = setOf("stop", "stop it", "stop that", "stop showing it", "stop showing that", "enough", "thats enough")

    /** Said instead of setting a timer or alarm that Android wouldn't ring ([Timers.allowed]). */
    private const val NOT_ALLOWED =
        "Android isn't letting me set alarms, so it wouldn't ring. Open my settings, then Alarms and timers, to allow it."

    // ---- Timers --------------------------------------------------------------------------------

    /**
     * What a timer is called: "pasta timer", or how long it was set for when it has no name. Home Assistant's own voice
     * commands and her model sometimes name one "five second timer", so "timer" isn't put behind that again.
     */
    fun timerName(label: String, durationMs: Long): String =
        label.trim().replace(ENDS_IN_TIMER, "").ifEmpty { Timers.spoken(durationMs) } + " timer"

    private val ENDS_IN_TIMER = Regex("(^|\\s+)timer$", RegexOption.IGNORE_CASE)

    /** Whether a sentence changes a timer that runs ("add 5 minutes to the timer") rather than setting one ("add a 5 minute timer"). */
    private fun changesTimer(first: String, words: List<String>): Boolean {
        if (duration(words.filter { it != "more" && it != "extra" }) == null) return false
        val the = words.any { it in setOf("the", "my", "it") } || ("to" in words && "timer" in words)
        return when (first) {
            "add", "give" -> "more" in words || ("to" in words && the)
            in MORE, in LESS -> true
            // "Make the timer 15 minutes": how long it is from now on.
            "make", "change" -> words.getOrNull(words.indexOf(first) + 1) in setOf("the", "my", "it")
            else -> "more" in words && the
        }
    }

    /** "add 5 minutes to the pasta timer", "take two minutes off the timer", "make the timer 15 minutes". */
    private fun changeTimer(c: Context, first: String, words: List<String>): String? {
        val (ms, used) = duration(words) ?: return null
        val timers = Timers.all(c).filter { it.kind == CountdownKind.TIMER }
        if (timers.isEmpty()) return if (first in setOf("make", "change")) setTimer(c, words) else "You don't have any timers."
        fun change(item: Countdown): String {
            val left = item.left(System.currentTimeMillis())
            val to = when (first) {
                in LESS -> left - ms
                "make", "change" -> ms
                else -> left + ms
            }
            if (to < 1_000) return "There's only ${Timers.spoken(left)} left on your ${item.name(c)}."
            if (to > 24 * 3_600_000L) return "Timers can be from a second up to 24 hours."
            Timers.leave(c, item.id, to)
            return "Your ${item.name(c)} has ${Timers.spoken(to)} left now."
        }
        val meant = named(timers, words.filterIndexed { i, _ -> i !in used }).ifEmpty { timers }
        if (meant.size > 1) return ask("You have ${meant.size}: " + meant.joinToString(", ") { it.name(c) } + ". Which one?") { answer ->
            which(c, meant, answer)?.let { if (it.isEmpty()) LEFT_ALONE else change(it.first()) }
        }
        return change(meant[0])
    }

    /**
     * "set two timers for 5 and 10 minutes", "timers for 5 minutes and 10 minutes": how long each is. A number without its
     * own unit has the next one's. Empty when that isn't what was said, null when it doesn't add up.
     */
    private fun severalLengths(words: List<String>): List<Long>? {
        val at = words.indexOf("timers")
        if (at < 0) return emptyList()
        val count = words.indices.firstOrNull { number(words, it)?.second == at }?.let { number(words, it)!!.first.toInt() }
        val rest = if (count == null) words else words.drop(at + 1)
        val lengths = mutableListOf<Double>()
        var waiting = emptyList<Double>() // numbers still without a unit
        var i = 0
        while (i < rest.size) {
            val n = number(rest, i)
            val unit = n?.let { rest.getOrNull(it.second) }?.let { UNITS[it] }
            when {
                n == null -> i++
                unit == null -> { waiting = waiting + n.first; i = n.second }
                else -> {
                    lengths += (waiting + n.first).map { it * unit }
                    waiting = emptyList()
                    i = n.second + 1
                }
            }
        }
        if (waiting.isNotEmpty() || lengths.isEmpty()) return null
        if (count != null && lengths.size == 1) return List(count.coerceIn(1, 5)) { Math.round(lengths[0]) }
        return if (count != null && lengths.size != count) null else lengths.map { Math.round(it) }
    }

    /** "set a 10 minute pasta timer", "timer for an hour and a half", "5 min timer". */
    private fun setTimer(c: Context, words: List<String>): String? {
        if ("timers" in words && duration(words) != null) {
            val several = severalLengths(words) ?: return null
            if (several.any { it < 1_000 || it > 24 * 3_600_000L }) return "Timers can be from a second up to 24 hours."
            if (!Timers.allowed(c)) return NOT_ALLOWED
            several.forEach { Timers.addTimer(c, it, "") }
            return AlarmDays.list(several.map { timerName("", it) }).replaceFirstChar { it.uppercase() } + ", starting now."
        }
        val (ms, used) = duration(words) ?: return if (words.size > 4) null else
            ask("For how long? Say, for example, “set a 10 minute timer”.") { answer ->
                // A number by itself is minutes.
                val long = if (duration(answer) == null && answer.size <= 2 && number(answer, 0)?.second == answer.size) answer + "minutes" else answer
                val length = duration(long)?.second
                if (length == null || long.filterIndexed { i, _ -> i !in length }.any { it !in FILLER && it !in TIME_TALK }) null
                else setTimer(c, words + long.filterIndexed { i, _ -> i in length })
            }
        if (ms < 1_000 || ms > 24 * 3_600_000L) return "Timers can be from a second up to 24 hours."
        if (!Timers.allowed(c)) return NOT_ALLOWED
        // "5 or 10 minutes": which one, she had better ask.
        if (words.indices.any { it !in used && words[it].toDoubleOrNull() != null }) return null
        val label = nameOf(words)?.first ?: words.filterIndexed { i, w -> i !in used && w !in FILLER && w !in UNITS }.joinToString(" ")
        Timers.addTimer(c, ms, label)
        val name = timerName(label, ms)
        val said = if (label.isNotBlank()) "$name, ${Timers.spoken(ms)}, starting now." else "$name, starting now."
        return said.replaceFirstChar { it.uppercase() }
    }

    /**
     * Finds a length of time in the words: "10 minutes", "an hour and a half", "1 hour 30 minutes",
     * "half an hour", "90 seconds". Returns it and which words it took, or null if there's none.
     */
    private fun duration(words: List<String>): Pair<Long, Set<Int>>? {
        var total = 0.0
        val used = mutableSetOf<Int>()
        var i = 0
        while (i < words.size) {
            // "a quarter of an hour", "three quarters of an hour"
            if (words[i] == "quarter" || words[i] == "quarters") {
                val hour = words.drop(i + 1).takeWhile { it in setOf("of", "a", "an") }.size + i + 1
                if (hour > i + 1 && words.getOrNull(hour) == "hour") {
                    val three = words[i] == "quarters" && words.getOrNull(i - 1) in setOf("three", "3")
                    total += (if (three) 0.75 else 0.25) * UNITS.getValue("hour")
                    used += (if (three || words.getOrNull(i - 1) in setOf("a", "one")) i - 1 else i)..hour
                    i = hour + 1
                    continue
                }
            }
            // "half an hour"
            if (words[i] == "half" && i + 2 < words.size && words[i + 1] in setOf("a", "an") && words[i + 2] in UNITS) {
                total += 0.5 * UNITS.getValue(words[i + 2])
                used += i..i + 2
                i += 3
                continue
            }
            val n = number(words, i)
            if (n != null) {
                val (value, next) = n
                if (next < words.size && words[next] in UNITS) {
                    val unit = UNITS.getValue(words[next])
                    total += value * unit
                    used += i..next
                    i = next + 1
                    // "an hour and a half"
                    if (i + 2 < words.size && words[i] == "and" && words[i + 1] == "a" && words[i + 2] == "half") {
                        total += 0.5 * unit
                        used += i..i + 2
                        i += 3
                    }
                    // "2 minutes 30", "1 hour 30": of the next smaller unit
                    val more = number(words, i)
                    if (more != null && unit > 1_000L && more.first % 1 == 0.0 && more.first < 60 && words.getOrNull(more.second).let { it == null || it in RINGS }) {
                        total += more.first * unit / 60
                        used += i until more.second
                        i = more.second
                    }
                    continue
                }
                // "one and a half hours"
                if (next + 3 < words.size && words[next] == "and" && words[next + 1] == "a" && words[next + 2] == "half" && words[next + 3] in UNITS) {
                    total += (value + 0.5) * UNITS.getValue(words[next + 3])
                    used += i..next + 3
                    i = next + 4
                    continue
                }
            }
            i++
        }
        return if (used.isEmpty()) null else Math.round(total) to used
    }

    /**
     * A number starting at [i]: digits ("10", "1.5"), words ("twenty five"), or "a"/"an" before a unit.
     * Returns it and the index after it.
     */
    private fun number(words: List<String>, i: Int): Pair<Double, Int>? {
        val w = words.getOrNull(i) ?: return null // past the last word: "wake me up at 7" ends with the hour
        w.toDoubleOrNull()?.let { return it to i + 1 }
        if ((w == "a" || w == "an") && i + 1 < words.size && words[i + 1] in UNITS) return 1.0 to i + 1
        if (w == "couple" || (w == "a" && words.getOrNull(i + 1) == "couple")) {
            val at = if (w == "a") i + 2 else i + 1
            return 2.0 to if (words.getOrNull(at) == "of") at + 1 else at
        }
        TENS[w]?.let { tens ->
            val one = words.getOrNull(i + 1)?.let { ONES[it] }
            return if (one != null && one in 1..9) (tens + one).toDouble() to i + 2 else tens.toDouble() to i + 1
        }
        ONES[w]?.let { if (w != "oh") return it.toDouble() to i + 1 }
        if (w == "hundred") return 100.0 to i + 1
        return null
    }

    // ---- Alarms --------------------------------------------------------------------------------

    /**
     * "wake me up at 6:45", "set an alarm for 7 pm", "alarm at half past six", "alarm for noon", with the days it rings
     * on, if any ([AlarmDays]). What it can't take whole, it leaves to her and her tools rather than setting half of it: a
     * day it doesn't know, a second time, or another room ([elsewhere]: this display knows of the others).
     */
    private fun setAlarm(c: Context, words: List<String>, elsewhere: Boolean, answering: Boolean = false): String? {
        val now = ZonedDateTime.now()
        val days = AlarmDays.of(words, now)
        // What it's for isn't searched for the time: "called studio 54".
        val name = nameOf(words)
        val rest = words.filterIndexed { i, _ -> i !in days.used && i !in name?.second.orEmpty() }
        if (days.unclear || words.first() in CHANGE || duration(rest) != null || (elsewhere && namesPlace(rest))) return null
        val time = time(rest, morning = rest.joinToString(" ").contains("wake me"), dayNamed = days.named && days.date != now.toLocalDate())
            ?: return if (words.size > 5 && !answering) null else ask("For what time? Say, for example, “wake me up at 6:30”.") { answer ->
                val day = AlarmDays.of(answer, now)
                val said = answer.filterIndexed { i, _ -> i !in day.used }
                if ((!day.named && time(said, morning = true) == null) || said.indices.any { number(said, it) == null && !isTimeTalk(said[it]) }) null
                else setAlarm(c, words + answer, elsewhere, answering = true)
            }
        val (hour, minute) = time
        // "6 and 7", "7 on weekdays and 9 on weekends": two alarms, or more.
        if (rest.indices.any { it !in time.used && (number(rest, it) != null || rest[it] in setOf("noon", "midday", "midnight")) }) return null
        if (!Timers.allowed(c)) return NOT_ALLOWED
        if (days.every.isNotEmpty()) {
            val item = Timers.addAlarm(c, hour, minute, name?.first.orEmpty(), repeat = days.every)
            return "Alarm set for ${Timers.clock(c, item.at)} ${AlarmDays.spoken(days.every)}, starting ${Timers.day(item.at)}."
        }
        val items = days.dates(hour, minute, now).map { Timers.addAlarm(c, hour, minute, name?.first.orEmpty(), date = it) }
            .ifEmpty { listOf(Timers.addAlarm(c, hour, minute, name?.first.orEmpty())) }
        val alarm = if (items.size == 1) "Alarm" else "Alarms"
        return "$alarm set for ${Timers.clock(c, items.first().at)} ${AlarmDays.list(items.map { Timers.day(it.at) })}."
    }

    /**
     * What a timer or an alarm is for, and which words say so: "…called pasta", "…and call it pasta", or for an alarm "wake
     * me up at 7 for school". Null when it isn't said, or isn't clear.
     */
    private fun nameOf(words: List<String>): Pair<String, Set<Int>>? {
        val called = words.indexOfFirst { it in setOf("called", "named", "labeled", "labelled") }
            .let { if (it >= 0) it else words.indices.firstOrNull { i -> words[i] == "call" && words.getOrNull(i + 1) == "it" } ?: -1 }
        if (called >= 0) {
            val from = if (words[called] == "call") called + 2 else called + 1
            val name = words.drop(from).takeWhile { it !in setOf("for", "at", "on", "every", "tomorrow", "in") }
            return if (name.isEmpty()) null else name.joinToString(" ") to (called until from + name.size).toSet()
        }
        // Only at the end, after the time: "for school at 7" may be another day than one thinks.
        val at = words.lastIndexOf("for")
        if (at < 3 || words.none { it == "alarm" || it == "wake" }) return null
        val name = words.drop(at + 1).dropWhile { it in setOf("my", "the", "a", "an", "our") }
        val days = AlarmDays.of(words, ZonedDateTime.now())
        val timed = words.take(at).let { before -> before.indices.any { number(before, it) != null || isClock(before[it]) } }
        if (!timed || name.isEmpty() || name.size > 2 || (at until words.size).any { it in days.used }) return null
        if (name.any { it in ALARM_TALK || it in UNITS || isTimeTalk(it) || number(listOf(it), 0) != null }) return null
        return name.joinToString(" ") to (at until words.size).toSet()
    }

    /** What's said of where an alarm rings, which [namesPlace] looks at. */
    private val PLACE_TALK = setOf("here", "room", "kitchen", "bedroom", "bathroom", "office", "living", "tablet", "display", "phone", "tv")

    /** "6:45" */
    private fun isClock(word: String) = Regex("""\d{1,2}[:.]\d{2}""").matches(word)

    private fun isTimeTalk(word: String) = word in TIME_TALK || isClock(word)

    /** Whether a room or a device is named: "in the bedroom", "on the kitchen tablet"; not "in the morning" or "in here". */
    private fun namesPlace(words: List<String>): Boolean = words.indices.any { i ->
        val at = if (words[i] == "in" || words[i] == "on") words.drop(i + 1).firstOrNull { it !in setOf("the", "my", "our", "a", "an") } else null
        at != null && !isTimeTalk(at) && at !in RINGS && at !in setOf("here", "this") && number(listOf(at), 0) == null
    }

    /** A time of day: the hour (0 to 23), the minute, and which words it took. */
    private data class Time(val hour: Int, val minute: Int, val used: Set<Int>)

    /**
     * Finds a time of day: "6:45", "6 45", "six forty five", "7 pm", "seven o'clock", "half past six",
     * "quarter to seven", "noon", "midnight". Without am or pm it picks the sooner of the two; with [morning] ("wake
     * me up") the morning; and for a day that was named ([dayNamed]), where the sooner one means nothing, five to
     * eleven are the morning and the rest the afternoon. Null when there's none.
     */
    private fun time(words: List<String>, morning: Boolean, dayNamed: Boolean = false): Time? {
        val text = words.joinToString(" ")
        words.indexOfFirst { it == "noon" || it == "midday" }.let { if (it >= 0) return Time(12, 0, setOf(it)) }
        words.indexOf("midnight").let { if (it >= 0) return Time(0, 0, setOf(it)) }
        val pm = Regex("""\b(pm|evenings?|tonight|afternoons?|nights?)\b""").containsMatchIn(text)
        val am = Regex("""\b(am|mornings?)\b""").containsMatchIn(text)

        var hour: Int? = null
        var minute = 0
        val used = mutableSetOf<Int>()
        // "half past six", "quarter past seven", "quarter to seven", "ten to seven", "twenty five past six"
        for (at in 1 until words.size - 1) {
            val way = words[at]
            if (way !in setOf("past", "after", "to", "till", "before")) continue
            val (h, end) = number(words, at + 1)?.let { (n, end) -> n.toInt() to end } ?: continue
            val before = words[at - 1]
            var start = at - 1
            val m = when {
                before == "half" -> 30
                before == "quarter" -> 15
                at >= 2 && words[at - 2] in TENS && (ONES[before] ?: 0) in 1..9 -> {
                    start = at - 2
                    TENS.getValue(words[at - 2]) + ONES.getValue(before)
                }
                else -> number(words, at - 1)?.takeIf { it.second == at }?.first?.toInt()
            } ?: continue
            if (h !in 0..23 || m !in 1..59) continue
            if (way in setOf("past", "after")) {
                hour = h; minute = m
            } else {
                hour = (h + 23) % 24; minute = 60 - m
            }
            used += start until end
            break
        }
        if (hour == null) {
            // "6:45", "6.45", "645" and "6 45", "six forty five", "seven o'clock"
            val colon = words.indexOfFirst { Regex("""\d{1,2}[:.]\d{2}""").matches(it) }
            if (colon >= 0) {
                val (h, m) = words[colon].split(':', '.')
                hour = h.toInt(); minute = m.toInt()
                used += colon
            } else {
                val start = words.indexOfFirst { it in setOf("at", "for", "up") }.let { if (it < 0) 0 else it + 1 }
                var i = start
                while (i < words.size && hour == null) {
                    val n = number(words, i)
                    if (n != null && n.first.toInt() in 0..23 && n.first % 1 == 0.0 && words.getOrNull(n.second) !in UNITS) {
                        hour = n.first.toInt()
                        var next = n.second
                        if (words.getOrNull(next) in setOf("oclock", "o")) next++
                        // "six oh five"
                        if (words.getOrNull(next) == "oh") number(words, next + 1)?.let { (m, end) -> minute = m.toInt(); next = end }
                        else number(words, next)?.let { (m, end) -> if (m.toInt() in 0..59 && m % 1 == 0.0) { minute = m.toInt(); next = end } }
                        used += i until next
                    } else if (n != null && n.first.toInt() in 100..2359 && words[i].length in 3..4) {
                        // "645", "1830"
                        hour = n.first.toInt() / 100; minute = n.first.toInt() % 100
                        used += i
                    }
                    i++
                }
            }
        }
        val h = hour ?: return null
        if (h !in 0..23 || minute !in 0..59) return null
        val (at, past) = when {
            h > 12 || h == 0 -> h to minute
            pm -> (if (h == 12) 12 else h + 12) to minute
            am -> (if (h == 12) 0 else h) to minute
            morning -> (if (h == 12) 0 else h) to minute
            dayNamed -> (if (h in 5..12) h else h + 12) to minute
            else -> sooner(h, minute)
        }
        return Time(at, past, used)
    }

    /** Without am or pm: whichever of h and h + 12 comes first from now. */
    private fun sooner(h: Int, minute: Int): Pair<Int, Int> {
        val now = Calendar.getInstance()
        val nowMinutes = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE)
        val morning = (if (h == 12) 0 else h) * 60 + minute
        val evening = morning + 12 * 60
        fun wait(at: Int) = (at - nowMinutes - 1 + 24 * 60) % (24 * 60) + 1 // this very minute has begun: that's tomorrow's
        return if (wait(morning) <= wait(evening)) (morning / 60) to minute else (evening / 60) to minute
    }

    // ---- How loud they ring --------------------------------------------------------------------

    /**
     * "set the alarm volume to 40", "make the timers quieter", "turn the alarm down", "the alarm is too loud",
     * "how loud is my alarm" ([AlarmVolume]); while one rings, "turn it down" too. Only when every word is
     * about that: anything more (another room, a second request) is null.
     */
    private fun ringVolume(c: Context, words: List<String>): String? {
        if (Ringing.now.value == null && words.none { it in RINGS }) return null
        val at = words.indices.firstOrNull { number(words, it) != null }
        val number = at?.let { number(words, it) }
        val rest = if (at == null || number == null) words else words.subList(0, at) + words.subList(number.second, words.size)
        if (!rest.all { it in VOLUME_TALK }) return null
        val tooMuch = "too" in rest
        val quieter = rest.any { it in QUIETER } || (tooMuch && "loud" in rest)
        val louder = rest.any { it in LOUDER } || (tooMuch && "quiet" in rest)
        if (number == null && quieter == louder) {
            if (rest.none { it in VOLUME || it == "loud" }) return null
            return if (rest.first() in ASK) "Alarms and timers ring at ${AlarmVolume.level(c)}% here."
            else ask("How loud? Say, for example, “set the alarm volume to 40”, or “make the alarms quieter”.") { answer ->
                ringVolume(c, listOf("alarm", "volume") + answer)
            }
        }
        if (number != null && rest.none { it in VOLUME || it in QUIETER || it in LOUDER || it == "percent" }) return null
        val now = if (number != null) AlarmVolume.set(c, number.first.toInt()) else AlarmVolume.change(c, louder)
        return if (now == null) "This device's volume is fixed. Change it on the TV or speaker."
        else "Alarms and timers ring at $now% now."
    }

    // ---- Asking and cancelling -----------------------------------------------------------------

    /** "how long is left", "how long is left on the pasta timer", "when is my alarm", "what timers do I have". */
    private fun status(c: Context, kind: CountdownKind, words: List<String>): String {
        val all = Timers.all(c).filter { it.kind == kind }
        // "Do I have any alarms on Saturday?": only that day's.
        val days = if (kind == CountdownKind.ALARM) AlarmDays.of(words, ZonedDateTime.now()) else AlarmDays()
        val items = if (days.named && !days.unclear) ringingOn(all, days).keys.toList().ifEmpty { return "You don't have an alarm then." }
            else named(all, words).ifEmpty { all }
        val now = System.currentTimeMillis()
        return when (kind) {
            CountdownKind.TIMER -> when (items.size) {
                0 -> "You don't have any timers."
                1 -> "${Timers.spoken(items[0].left(now))} left on your ${items[0].name(c)}${if (items[0].paused) ", which is paused" else ""}."
                else -> "You have ${items.size} timers: " + items.joinToString("; ") { "${it.name(c)}, ${Timers.spoken(it.left(now))} left${if (it.paused) " (paused)" else ""}" } + "."
            }
            CountdownKind.REMINDER, CountdownKind.ALARM -> when (items.size) {
                0 -> "You don't have any alarms."
                1 -> if (items[0].snoozed) "Your alarm is snoozed until ${Timers.clock(c, items[0].at)}."
                    else "Your alarm is set for ${Timers.clock(c, items[0].at)} ${Timers.rings(items[0])}."
                else -> "You have ${items.size} alarms: " + items.joinToString("; ") {
                    if (it.snoozed) "one snoozed until ${Timers.clock(c, it.at)}" else "${Timers.clock(c, it.at)} ${Timers.rings(it)}"
                } + "."
            }
        }
    }

    /** "pause the timer", "pause the pasta timer", "resume the timer", "resume all timers". */
    private fun pause(c: Context, words: List<String>, pause: Boolean): String {
        val timers = Timers.all(c).filter { it.kind == CountdownKind.TIMER }
        if (timers.isEmpty()) return "You don't have any timers."
        val could = timers.filter { it.paused != pause }
        if (could.isEmpty()) return if (pause) "It's already paused." else "Nothing is paused."
        val all = words.any { it == "all" || it == "every" || it == "timers" }
        val meant = if (all) could else named(could, words).ifEmpty { could }
        if (meant.size > 1 && !all) return ask("You have ${meant.size}: " + meant.joinToString(", ") { it.name(c) } + ". Which one?") { answer ->
            which(c, meant, answer)?.let { if (it.isEmpty()) LEFT_ALONE else pauseThese(c, it, pause) }
        }
        return pauseThese(c, meant, pause)
    }

    /** Pauses or resumes [meant], and says so. */
    private fun pauseThese(c: Context, meant: List<Countdown>, pause: Boolean): String {
        val now = System.currentTimeMillis()
        meant.forEach { if (pause) Timers.pause(c, it.id) else Timers.resume(c, it.id) }
        if (meant.size > 1) return if (pause) "Paused all ${meant.size} timers." else "All ${meant.size} timers are running again."
        val left = Timers.spoken(meant[0].left(now))
        return if (pause) "Paused your ${meant[0].name(c)} with $left left." else "Your ${meant[0].name(c)} is running again, $left left."
    }

    /**
     * "cancel the timer", "cancel all alarms", "stop the pasta timer", "turn my alarm off", "cancel my weekday alarm".
     * An alarm that repeats is only left out on a day that's named ("cancel tomorrow's alarm"), or the next time with "skip
     * my alarm", and rings again after it.
     */
    private fun cancel(c: Context, words: List<String>, kind: CountdownKind): String? {
        // Saying it while one rings means that one.
        Ringing.now.value?.let { ringing ->
            if (ringing.kind == kind) {
                if (words.any { it in setOf("all", "both", "everything", "timers", "alarms") }) Ringing.stop(c) { it.kind == kind } else Ringing.stop(c)
                return "Stopped." + alsoRinging(c)
            }
        }
        val items = Timers.all(c).filter { it.kind == kind }
        val noun = if (kind == CountdownKind.TIMER) "timer" else "alarm"
        if (items.isEmpty()) return "You don't have any ${noun}s."
        val days = if (kind == CountdownKind.ALARM) AlarmDays.of(words, ZonedDateTime.now()) else AlarmDays()
        if (days.unclear) return null
        val all = words.any { it == "all" || it == "${noun}s" } || ("every" in words && !days.named)
        if (days.named) {
            // The alarm for just those days goes as a whole ("my weekday alarm", "my Saturday alarm").
            val whole = items.filter { it.repeat.isNotEmpty() && (it.repeat == days.every || it.repeat == days.on) }
            if (whole.isNotEmpty()) return cancelSome(c, whole, words, all, noun)
            val then = ringingOn(items, days)
            if (then.isEmpty()) return "You don't have an alarm then."
            return cancelSome(c, then.keys.toList(), words, all, noun, skip = then)
        }
        if ("skip" in words) return cancelSome(c, items, words, all, noun, skip = items.associateWith(::dayOf))
        // A snoozed one is what's on their mind, whatever else is set for later.
        val snoozed = items.filter { it.snoozed }
        if (snoozed.isNotEmpty() && !all && words.indices.none { number(words, it) != null || isClock(words[it]) }) return cancelSome(c, snoozed, words, true, noun)
        return cancelSome(c, items, words, all, noun)
    }

    /** The ones of [items] that ring on the days named, with the date. "Friday", said on a Friday after it rang, is next week's. */
    private fun ringingOn(items: List<Countdown>, days: AlarmDays): Map<Countdown, LocalDate> {
        val now = ZonedDateTime.now()
        return items.mapNotNull { item ->
            val at = Instant.ofEpochMilli(item.at).atZone(now.zone)
            val time = if (item.repeat.isEmpty()) at.toLocalTime() else LocalTime.of(item.minuteOfDay / 60, item.minuteOfDay % 60)
            val date = days.date ?: (days.every + days.on).singleOrNull()?.let { AlarmDays.next(setOf(it), time.hour, time.minute, now).toLocalDate() }
            val rings = if (item.repeat.isEmpty()) at.toLocalDate() == date else date != null && date.dayOfWeek in item.repeat && date !in item.skip
            if (rings && date != null) item to date else null
        }.toMap()
    }

    /** Cancels one of [items], or [all] of them, asking which when that isn't said. Those that repeat only leave out their day in [skip], if they have one. */
    private fun cancelSome(
        c: Context, items: List<Countdown>, words: List<String>, all: Boolean, noun: String, skip: Map<Countdown, LocalDate> = emptyMap(),
    ): String {
        // One of several: by its name ("the pasta timer") or its time ("the 7 o'clock alarm").
        val meant = if (all || items.size == 1) items else named(items, words).ifEmpty { atTime(items, words) }.takeIf { it.size == 1 }
        if (meant != null) return drop(c, meant, noun, skip)
        // Alarms with their day, as two may be for the same time.
        val names = items.map { if (it.kind == CountdownKind.ALARM && it.repeat.isEmpty()) "${it.name(c)} ${Timers.day(it.at)}" else whole(c, it) }
        return ask("You have ${items.size} ${noun}s: " + names.joinToString(", ") +
            ". Which one? Or say “cancel all ${noun}s”.") { answer ->
            which(c, items, answer)?.let { if (it.isEmpty()) LEFT_ALONE else drop(c, it, noun, skip) }
        }
    }

    /** Cancels [items], or for those that repeat only their day in [skip], and says so. */
    private fun drop(c: Context, items: List<Countdown>, noun: String, skip: Map<Countdown, LocalDate>): String {
        val (skipped, gone) = items.partition { it in skip && it.repeat.isNotEmpty() }
        gone.forEach { Timers.cancel(c, it.id) }
        val left = skipped.mapNotNull { item ->
            val day = skip.getValue(item)
            Timers.skip(c, item.id, day)?.let {
                val noon = day.atTime(12, 0).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
                "Your ${Timers.clock(c, it.at)} alarm won't ring ${Timers.day(noon)}. The next one is ${Timers.day(it.at)}."
            }
        }
        val said = when (gone.size) {
            0 -> ""
            1 -> "Cancelled your ${whole(c, gone[0])}."
            2 -> "Cancelled both ${noun}s."
            else -> "Cancelled all ${gone.size} ${noun}s."
        }
        return (listOf(said) + left).filter { it.isNotEmpty() }.joinToString(" ")
    }

    private const val LEFT_ALONE = "Okay, I'll leave them."

    /** Its name, with the days it repeats on: "7:00 AM alarm for every weekday". */
    private fun whole(c: Context, item: Countdown): String =
        item.name(c) + if (item.repeat.isEmpty()) "" else " for ${AlarmDays.spoken(item.repeat)}"

    private fun dayOf(item: Countdown): LocalDate = Instant.ofEpochMilli(item.at).atZone(ZoneId.systemDefault()).toLocalDate()

    /** The ones of [items] at the time in the words; without am or pm, either. */
    private fun atTime(items: List<Countdown>, words: List<String>): List<Countdown> {
        val days = AlarmDays.of(words, ZonedDateTime.now())
        val (hour, minute) = time(words.filterIndexed { i, _ -> i !in days.used }, morning = false) ?: return emptyList()
        val half = words.any { it in setOf("am", "pm", "morning", "afternoon", "evening", "night", "tonight") }
        return items.filter { item ->
            val at = Calendar.getInstance().apply { timeInMillis = item.at }
            at.get(Calendar.MINUTE) == minute && at.get(Calendar.HOUR_OF_DAY).let { if (half) it == hour else it % 12 == hour % 12 }
        }
    }

    /**
     * The ones an answer to "Which one?" means: "the pasta one", "the 7 o'clock one", "the ten minute one", "the first",
     * "tomorrow's", "both". Empty for none of them; null when it isn't an answer to that.
     */
    private fun which(c: Context, items: List<Countdown>, answer: List<String>): List<Countdown>? {
        val there = items.filter { item -> Timers.all(c).any { it.id == item.id } } // one may have rung meanwhile
        // "One" at the end is only that, unless it's all of it ("at one").
        val words = if (answer.size > 1 && answer.last() == "one" && answer[answer.size - 2] !in setOf("at", "for")) answer.dropLast(1) else answer
        val names = there.flatMap { it.label.lowercase().split(" ") }
        val about = AlarmDays.of(words, ZonedDateTime.now()).used
        if (words.withIndex().any { (i, w) -> i !in about && w !in names && w !in WHICH_TALK && !isTimeTalk(w) && w !in UNITS && number(words, i) == null }) return null
        if (words.any { it == "none" || it == "neither" }) return emptyList()
        if (words.any { it in setOf("all", "both", "every", "everything") } && words.none { it in NAMES_TOO }) return there
        listOf("first", "second", "third", "fourth").indexOfFirst { it in words }.let { if (it >= 0) return there.getOrNull(it)?.let(::listOf) }
        if ("last" in words) return there.takeLast(1)
        val days = AlarmDays.of(words, ZonedDateTime.now())
        val length = duration(words)?.first
        return listOf(
            named(there, words),
            there.filter { it.kind == CountdownKind.TIMER && it.durationMs == length },
            atTime(there, words),
            there.filter { it.kind == CountdownKind.ALARM && days.named && (if (it.repeat.isEmpty()) dayOf(it) == days.date || dayOf(it).dayOfWeek in days.on
                else it.repeat == days.every || it.repeat == days.on) },
        ).firstOrNull { it.size == 1 }
    }

    /** The words an answer to "Which one?" may have besides a name, a time or a day. */
    private val WHICH_TALK = RINGS + CANCEL + PAUSE + RESUME + setOf(
        "one", "ones", "my", "of", "them", "none", "neither", "all", "both", "every", "everything", "first", "second", "third", "fourth", "last",
        "that", "just", "only", "a", "an",
    )

    /** "Every weekday" names one that repeats; "every one of them" doesn't. */
    private val NAMES_TOO = setOf("day", "weekday", "weekend", "morning", "evening", "night")

    /** The ones whose name is in the words ("the pasta timer"). */
    private fun named(items: List<Countdown>, words: List<String>): List<Countdown> =
        items.filter { item -> item.label.isNotBlank() && item.label.split(" ").all { it in words } }

    /**
     * The sentence as plain lowercase words: punctuation gone, "10min" split into "10 min", "a.m." as
     * "am", "o'clock" as "oclock", hyphens as spaces. Colons and points inside numbers stay ("6:45").
     */
    internal fun words(text: String): List<String> = text.lowercase()
        .replace("a.m.", "am").replace("p.m.", "pm").replace("o'clock", "oclock").replace("o’clock", "oclock")
        .replace("’", "'").replace("'", "")
        .replace(Regex("""(\d)([a-z])"""), "$1 $2")
        .replace(Regex("""[^a-z0-9:. ]"""), " ")
        .replace(Regex("""(?<!\d)[:.]|[:.](?!\d)"""), " ")
        .split(Regex("""\s+""")).filter { it.isNotBlank() }
}
