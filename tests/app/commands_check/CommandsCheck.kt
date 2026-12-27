// Example sentences and what each should do. "-" means it isn't hers (it goes on to Assist);
// "?" means she answers without setting anything (asks how long, says what's set).
import java.time.DayOfWeek
import java.time.ZonedDateTime

private val c = Context()
private var failed = 0

private fun expect(sentence: String, wanted: String) {
    did.clear()
    val reply = Commands.handle(c, sentence)
    val got = when {
        reply == null -> "-"
        did.isEmpty() -> "?"
        else -> did.joinToString(", ")
    }
    if (got != wanted) {
        failed++
        println("FAIL  \"$sentence\"\n      wanted: $wanted\n      got:    $got  (said: $reply)")
    } else println("ok    \"$sentence\" -> $got${if (reply != null) "  ($reply)" else ""}")
}

/** Which days an alarm rings on, and what she leaves to her tools rather than setting it wrong. */
private fun checkDays() {
    Timers.list.clear()
    val now = ZonedDateTime.now()
    val today = now.toLocalDate()
    val tomorrow = now.minusHours(4).toLocalDate().plusDays(1) // until four at night it's still the evening before
    fun on(day: DayOfWeek, hour: Int) = AlarmDays.next(setOf(day), hour, 0, now).toLocalDate()

    if (tomorrow != today) {
        expect("wake me up at 7 tomorrow", "alarm 07:00 on $tomorrow")
        expect("Wake me up tomorrow at 7", "alarm 07:00 on $tomorrow")
        expect("set an alarm for 10 pm tomorrow", "alarm 22:00 on $tomorrow")
        expect("set an alarm tomorrow night at 9", "alarm 21:00 on $tomorrow")
    }
    expect("wake me up at 7 the day after tomorrow", "alarm 07:00 on ${tomorrow.plusDays(1)}")
    expect("Wake me up at 7 on Saturday", "alarm 07:00 on ${on(DayOfWeek.SATURDAY, 7)}")
    expect("set an alarm for 8 am on Monday", "alarm 08:00 on ${on(DayOfWeek.MONDAY, 8)}")
    expect("set an alarm for saturday at 9", "alarm 09:00 on ${on(DayOfWeek.SATURDAY, 9)}")
    expect("set an alarm for 2 on friday", "alarm 14:00 on ${on(DayOfWeek.FRIDAY, 14)}")
    expect("wake me up at 9 this weekend", listOf(DayOfWeek.SATURDAY, DayOfWeek.SUNDAY).map { on(it, 9) }.sorted().joinToString(", ") { "alarm 09:00 on $it" })
    expect("set an alarm for 6:30 every weekday", "alarm 06:30 every weekday")
    expect("Wake me up every morning at 6 30", "alarm 06:30 every day")
    expect("wake me at 7 every single day", "alarm 07:00 every day")
    expect("set a daily alarm for 7 pm", "alarm 19:00 every day")
    expect("set an alarm for ten every night", "alarm 22:00 every day")
    expect("Wake me up at 6 on week days", "alarm 06:00 every weekday")
    expect("wake me up at quarter to seven monday to friday", "alarm 06:45 every weekday")
    expect("wake me up at 9 on weekends", "alarm 09:00 every Saturday and Sunday")
    expect("wake me up at 8 every Monday, Wednesday and Friday", "alarm 08:00 every Monday, Wednesday and Friday")
    expect("wake me up at 8 on Mondays and Thursdays", "alarm 08:00 every Monday and Thursday")
    expect("wake me up at 10 on Saturday mornings", "alarm 10:00 every Saturday")
    expect("wake me up at 7 friday through monday", "alarm 07:00 every Monday, Friday, Saturday and Sunday")

    for (more in listOf("wake me up at 7 every other friday", "set an alarm for 7 on march 3rd", "wake me up at 7 next week",
        "wake me up at 7 every weekday except friday", "wake me up at 7 on weekdays and 9 on weekends", "wake me up at 6 and 7",
        "wake me up in 20 minutes", "change my alarm to 8", "wake me up an hour before sunrise", "wake me up when Sam gets home")) expect(more, "-")

    // Another room is for her tools, on a display that knows of others; "in here" and "in the morning" aren't one.
    for ((said, wanted) in listOf("alarm for 7 am in the bedroom" to 0, "set an alarm for 7 am on the kitchen tablet" to 0,
        "alarm for 7 in the morning" to 1, "set an alarm in here for 7 am" to 1, "turn on my alarm for 7 am" to 1)) {
        did.clear()
        Commands.handle(c, said, timersHere = false)
        if (did.size != wanted) failed++
        println("${if (did.size == wanted) "ok   " else "FAIL "} \"$said\" on a satellite -> ${did.joinToString().ifEmpty { "-" }}")
    }

    // Cancelling by day: the one for those days goes, one that repeats leaves out a single day.
    Timers.list.clear()
    expect("wake me up at 6:30 every weekday", "alarm 06:30 every weekday")
    expect("wake me up at 9 on Saturdays", "alarm 09:00 every Saturday")
    val (weekday, saturday) = Timers.list.map { it.id }
    val friday = AlarmDays.next(setOf(DayOfWeek.FRIDAY), 6, 30, now).toLocalDate()
    expect("cancel Friday's alarm", "skip $weekday $friday")
    if (Timers.list.first().at == friday.atTime(6, 30).atZone(now.zone).toInstant().toEpochMilli()) { failed++; println("FAIL  it still rings that Friday") }
    expect("cancel my alarm for Sunday", "?") // there's none
    expect("cancel my Saturday alarm", "cancel $saturday")
    expect("cancel my weekday alarm", "cancel $weekday")

    // The same evening, the next one, and past midnight, at times of their own.
    val saturdayNight = ZonedDateTime.of(2027, 1, 2, 23, 0, 0, 0, now.zone)
    fun dates(said: String, hour: Int, at: ZonedDateTime) = AlarmDays.of(Commands.words(said), at).dates(hour, 0, at).joinToString()
    for ((said, at, wanted) in listOf(
        Triple("on saturday", saturdayNight, "2027-01-09"), Triple("on saturday", saturdayNight.minusHours(20), "2027-01-02"),
        Triple("next saturday", saturdayNight.minusHours(20), "2027-01-09"), Triple("tomorrow", saturdayNight, "2027-01-03"),
        Triple("tomorrow", saturdayNight.plusHours(2), ""), // one at night: the morning that's coming, so the next time it's 7
        Triple("today", saturdayNight, ""),
    )) {
        val got = dates(said, 7, at)
        if (got != wanted) failed++
        println("${if (got == wanted) "ok   " else "FAIL "} \"$said\" at $at -> $got")
    }
    val clocks = ZonedDateTime.of(2027, 3, 13, 12, 0, 0, 0, java.time.ZoneId.of("America/New_York")) // the clocks go forward that night
    val next = AlarmDays.next(AlarmDays.ALL, 7, 0, clocks)
    if (next.hour != 7 || next.dayOfMonth != 14) { failed++; println("FAIL  7:00 the morning the clocks change is $next") }
    Timers.list.clear()
}

/** What's said right after she asked back: the answer to it, or something else altogether. */
private fun checkAnswers() {
    expect("set an alarm", "?")
    expect("7 am", "alarm 07:00")
    expect("7 am", "-") // nothing was asked now
    expect("wake me up", "?")
    expect("Six thirty, please", "alarm 06:30")
    expect("set an alarm", "?")
    expect("every weekday", "?") // and the time?
    expect("at 6:45 in the morning", "alarm 06:45 every weekday")
    expect("set an alarm", "?")
    expect("what's the weather at 7", "-")
    expect("set an alarm", "?")
    expect("set an alarm for 8 pm", "alarm 20:00")

    Timers.list.clear()
    expect("wake me up at 7 am", "alarm 07:00")
    expect("set an alarm for 9 pm", "alarm 21:00")
    expect("wake me up at 6:30 every weekday", "alarm 06:30 every weekday")
    val (seven, nine, weekday) = Timers.list.map { it.id }
    expect("cancel my alarm", "?")
    expect("The 7 o'clock one.", "cancel $seven")
    expect("cancel my alarm", "?")
    expect("is there school at 9", "-")
    expect("cancel my alarm", "?")
    expect("neither", "?")
    expect("cancel my alarm", "?")
    expect("the weekday one", "cancel $weekday")
    expect("wake me up at 8 am", "alarm 08:00")
    expect("cancel the alarm", "?")
    val left = Timers.all(c).joinToString(", ") { "cancel ${it.id}" }
    expect("both", left)
    if (nine !in left) { failed++; println("FAIL  both should be the 9 o'clock one too") }

    expect("set a timer", "?")
    expect("ten minutes", "timer 600000")
    expect("set a pasta timer", "?")
    expect("20", "timer 1200000 pasta")
    expect("set a timer", "?")
    expect("turn on the lights", "-")
    expect("cancel the timer", "?")
    expect("the ten minute one", "cancel ${Timers.list.first { it.durationMs == 600_000L }.id}")
    expect("cancel the timer", "cancel ${Timers.list.first { it.durationMs == 1_200_000L }.id}")
    expect("change the alarm volume", "?")
    expect("40", "alarm volume 40")
    AlarmVolume.now = 70
}

/** What isn't about an alarm clock, though it has the word in it, and what she'd only do half of. */
private fun checkOthers() {
    for (withAlarm in listOf(false, true)) {
        Timers.list.clear()
        if (withAlarm) Timers.addAlarm(c, 7, 0)
        for (theirs in listOf("The smoke alarm is beeping", "Is the smoke alarm okay?", "why is the smoke alarm going off", "turn off the smoke alarm", "the fire alarm is ringing",
            "Turn off the house alarm", "Set the alarm to away", "Turn on the alarm", "switch the alarm on", "Is the alarm on?", "is the alarm off", "What was that alarm?", "did the alarm go off",
            "the alarm is beeping", "set the burglar alarm", "cancel the alarm company appointment", "the carbon monoxide alarm went off", "is the car alarm on",
            "Wake me up at 7 and turn on the lights", "set an alarm for 7 and then play some jazz", "wake me up at 7 and tell me the weather",
            "set an alarm for christmas morning at 6", "wake me up at 7 for christmas", "set an alarm for 7 to take my pills",
            "Set a timer for 5 minutes and turn off the lights", "set a timer for 5 or 10 minutes")) expect(theirs, "-")
    }
    Timers.list.clear()
    // With none set, "the alarm" is the house's; "my alarm" isn't.
    expect("turn off the alarm", "-")
    expect("when is the alarm", "-")
    expect("turn off my alarm", "?")
    expect("do I have any alarms", "?")
}

/** Naming, skipping, turning off and snoozing them. */
private fun checkWays() {
    Timers.list.clear()
    val now = ZonedDateTime.now()
    expect("Set an alarm for 7 am called school", "alarm 07:00 (school)")
    expect("wake me up at 8 for work", "alarm 08:00 (work)")
    expect("wake me up at 9 for my flight please", "-")
    expect("Hey Lena, can you wake me up at 6:15?", "alarm 06:15")
    expect("set an alarm for 10 am and call it bread", "alarm 10:00 (bread)")
    expect("cancel my school alarm", "cancel ${Timers.list[0].id}")
    Timers.list.clear()
    expect("set an alarm for 7 am called gym", "alarm 07:00 (gym)")
    expect("get rid of all my alarms", "cancel ${Timers.list[0].id}")
    Timers.list.clear()

    expect("wake me up at 7 am", "alarm 07:00")
    expect("Turn my alarm off", "cancel ${Timers.list[0].id}")
    expect("wake me up at 6:30 every day", "alarm 06:30 every day")
    val daily = Timers.list[0]
    val next = java.time.Instant.ofEpochMilli(daily.at).atZone(now.zone).toLocalDate()
    expect("skip my alarm", "skip ${daily.id} $next")
    if (now.hour >= 4) {
        Timers.list.clear()
        expect("wake me up at 6:30 every day", "alarm 06:30 every day")
        expect("Skip my alarm tomorrow", "skip ${Timers.list[0].id} ${now.toLocalDate().plusDays(1)}")
    }
    Timers.list.clear()
    Timers.addAlarm(c, 9, 0, repeat = setOf(DayOfWeek.MONDAY))
    for ((said, wanted) in listOf("Do I have any alarms on Saturday?" to "You don't have an alarm then.", "do I have an alarm on Monday" to "Your alarm is set for 09:00 on Monday.")) {
        val got = Commands.handle(c, said)
        if (got != wanted) failed++
        println("${if (got == wanted) "ok   " else "FAIL "} \"$said\" -> $got")
    }

    // Both kinds at once.
    expect("set a 5 minute timer", "timer 300000")
    val (monday, five) = Timers.list.map { it.id }
    expect("cancel all timers and alarms", "cancel $five, cancel $monday")

    // Snoozed, it's still "my alarm", and it can be snoozed again.
    Timers.list.clear()
    Timers.addAlarm(c, 6, 30, repeat = AlarmDays.WEEKDAYS)
    val rang = Countdown("rang", CountdownKind.ALARM, System.currentTimeMillis())
    Ringing.start(rang)
    expect("snooze", "snooze 10")
    Ringing.start(rang)
    Timers.list.removeIf { it.snoozed }
    expect("Snooze for five minutes", "snooze 5")
    val asked = Commands.handle(c, "When is my alarm?").orEmpty()
    if ("one snoozed until" !in asked) { failed++; println("FAIL  the snoozed one is missing: $asked") }
    expect("cancel my alarm", "cancel snoozed rang")
    Timers.list.clear()
}

/** Several that ring at once: each has its turn, and its own Stop. */
private fun checkSeveral() {
    fun item(id: String, kind: CountdownKind) = Countdown(id, kind, 0, id)
    val wake = item("wake", CountdownKind.ALARM)
    val pills = item("pills", CountdownKind.REMINDER)
    val eggs = item("eggs", CountdownKind.TIMER)
    fun check(what: String, got: Any?, wanted: Any?) {
        if (got != wanted) failed++
        println("${if (got == wanted) "ok   " else "FAIL "} $what: $got" + if (got == wanted) "" else " (wanted $wanted)")
    }
    val all = RingQueue().with(pills, 0).with(wake, 10).with(eggs, 20)
    check("an alarm goes before a reminder", all.items.map { it.label }, listOf("wake", "eggs", "pills"))
    check("the rest waits", all.behind.map { it.label }, listOf("eggs", "pills"))
    check("it rings its whole time", all.left(110, 600), 500L)
    check("stopping one brings up the next", all.without(30, 600) { it.id == "wake" }.front?.label, "eggs")
    check("nobody there: only the reminder is left", all.without(620, 600) { it.id == "wake" }.items.map { it.label }, listOf("pills"))
    check("nothing rings", RingQueue().front, null)

    Timers.list.clear()
    Ringing.start(item("pasta", CountdownKind.TIMER))
    Ringing.start(eggs)
    val said = Commands.handle(c, "stop")
    check("one stop", said, "Stopped. Your eggs timer is ringing too.")
    check("the other goes on", Ringing.now.value?.id, "eggs")
    Ringing.start(item("pasta", CountdownKind.TIMER))
    expect("stop all timers", "stop all")
    check("and then it's quiet", Ringing.now.value, null)
}

/** Changing a timer that runs, where the app keeps them. */
private fun checkChanging() {
    Timers.list.clear()
    expect("add 5 minutes to the timer", "?") // there's none
    expect("add a 5 minute timer", "timer 300000")
    val five = Timers.list[0].id
    expect("Add 5 minutes to the timer", "leave $five 600")
    expect("Take two minutes off the timer", "leave $five 480")
    expect("extend the timer by 5 minutes", "leave $five 780")
    expect("give the timer 1 more minute", "leave $five 840")
    expect("Make the timer 15 minutes", "leave $five 900")
    expect("change the timer to half an hour", "leave $five 1800")
    expect("take an hour off the timer", "?") // more than it has
    expect("set the timer for 10 minutes", "timer 600000") // another one
    expect("add 5 minutes to my timer", "?") // which?
    expect("the ten minute one", "leave ${Timers.list[1].id} 900")
    Timers.list.clear()
    expect("set a timer for a quarter of an hour", "timer 900000")
    expect("set a timer for three quarters of an hour", "timer 2700000")
    expect("set a timer for 2 minutes 30", "timer 150000")
    expect("set a 1 hour 30 timer", "timer 5400000")
    expect("Set two timers for 5 and 10 minutes", "timer 300000, timer 600000")
    expect("set 2 timers, 5 minutes and 1 hour", "timer 300000, timer 3600000")
    expect("set three timers for 5 and 10 minutes", "-")
    expect("make a 15 minute pasta timer", "timer 900000 pasta")
    expect("set a timer for 9 minutes called egg", "timer 540000 egg")
    Timers.list.clear()
}

fun main() {
    // Camera mode, only when it's on here; otherwise cameras are Home Assistant's or her business.
    expect("Show the cameras", "cameras")
    expect("Lena, show me the front door camera", "cameras")
    expect("open cameras", "cameras")
    expect("Is the camera on?", "-")
    Cameras.on = false
    expect("Show the cameras", "-")
    Cameras.on = true
    // With an integration that knows every way of asking, which one is meant and where, it's hers.
    Shows.hers = true
    expect("Show the cameras", "-")
    expect("Show me the back yard camera on the TV", "-")
    Shows.hers = false

    // What takes something off the screen by itself, and what only ends the conversation.
    for ((said, somethingUp, first, wanted) in listOf(
        listOf("Close", true, true, true), listOf("close it please", true, false, true), listOf("Go away.", true, false, true),
        listOf("Hey Lena, stop", true, true, true), listOf("stop", true, false, false), listOf("Thanks", true, true, false),
        listOf("stop", false, true, false), listOf("close the garage", true, true, false), listOf("never mind", true, true, false),
    )) {
        val got = Commands.closesScreen(said as String, somethingUp as Boolean, first as Boolean)
        println("${if (got == wanted) "ok   " else "FAIL "} \"$said\" closes the screen: $got")
        if (got != wanted) failed++
    }

    // Tuning her to the room; anything else to adjust is Home Assistant's or hers.
    expect("Tune yourself to this room", "tune")
    expect("Lena, can you calibrate yourself for the kitchen please?", "tune")
    expect("Tune yourself", "tune")
    expect("Tune the radio to this room", "-")
    expect("Adjust the lights in this room", "-")

    // Timers
    expect("Set a 10 minute timer", "timer 600000")
    expect("set a timer for 10 minutes", "timer 600000")
    expect("Set a 10 minute pasta timer.", "timer 600000 pasta")
    expect("timer for an hour and a half", "timer 5400000")
    expect("set a timer for one and a half hours", "timer 5400000")
    expect("Set a timer for half an hour", "timer 1800000")
    expect("5 min timer", "timer 300000")
    expect("10min timer", "timer 600000")
    expect("set a timer for 1 hour 30 minutes", "timer 5400000")
    expect("Set a timer for twenty five minutes called laundry", "timer 1500000 laundry")
    expect("set a timer for 90 seconds", "timer 90000")
    expect("Hey Lena, can you set a timer for 3 minutes please?", "timer 180000")
    expect("set a timer", "?")
    expect("How long is left?", "?") // names no timer, but some are running
    expect("how much time is left on the pasta timer", "?")
    expect("what timers do I have", "?")
    expect("cancel the pasta timer", "cancel 2")
    expect("cancel the timer", "?") // several left: she asks which
    val timers = Timers.all(c).filter { it.kind == CountdownKind.TIMER }.joinToString(", ") { "cancel ${it.id}" }
    expect("cancel all timers", timers)

    // What a timer is called, also when its name already says it's one.
    for ((label, name) in listOf("pasta" to "pasta timer", "five second timer" to "five second timer", "Egg Timer" to "Egg timer",
        "timer" to "5 s timer", "" to "5 s timer")) {
        val got = Commands.timerName(label, 5_000)
        if (got != name) failed++
        println((if (got == name) "ok    " else "FAIL  ") + "a timer named \"$label\" is the \"$got\"")
    }

    // On a satellite display Home Assistant keeps timers: they go on to Assist; alarms are still hers.
    did.clear()
    if (Commands.handle(c, "Set a 10 minute timer", timersHere = false) != null || did.isNotEmpty()) {
        failed++
        println("FAIL  a timer on a satellite display should go on to Home Assistant")
    } else println("ok    \"Set a 10 minute timer\" on a satellite -> -")
    did.clear()
    if (Commands.handle(c, "Wake me up at 6:45", timersHere = false) == null) {
        failed++
        println("FAIL  an alarm on a satellite display is still hers")
    } else println("ok    \"Wake me up at 6:45\" on a satellite -> ${did.joinToString()}")
    Timers.list.removeIf { it.kind == CountdownKind.ALARM }

    // Alarms
    expect("Wake me up at 6:45", "alarm 06:45")
    expect("Set an alarm for 7 pm", "alarm 19:00")
    expect("set an alarm for 6 45 a.m.", "alarm 06:45")
    expect("set an alarm for seven thirty am", "alarm 07:30")
    expect("alarm at half past six in the morning", "alarm 06:30")
    expect("set an alarm for quarter to seven in the morning", "alarm 06:45")
    expect("set an alarm for noon", "alarm 12:00")
    expect("wake me up at six oh five", "alarm 06:05")
    expect("set an alarm for ten to seven pm", "alarm 18:50")
    expect("Set an alarm for 7 o'clock in the evening", "alarm 19:00")
    expect("set an alarm for 18:30", "alarm 18:30")
    // With the hour as the last word, as the family guide has it
    val sooner = { h: Int -> java.time.LocalTime.now().let { now -> if (now.hour in h until h + 12) h + 12 else h } }
    expect("Wake me up at 7", "alarm 07:00")
    expect("wake me up at seven", "alarm 07:00")
    expect("set an alarm for 7", "alarm %02d:00".format(sooner(7)))
    expect("Wake me up at 7 o'clock", "alarm 07:00")
    Timers.list.removeIf { it.minuteOfDay % 60 == 0 }
    expect("when is my alarm", "?")
    val five = Timers.list.first { it.minuteOfDay == 6 * 60 + 5 }.id
    expect("cancel my 6:05 alarm", "cancel $five")
    expect("cancel my alarm", "?") // several: she asks which
    expect("set an alarm", "?")
    checkDays()
    checkAnswers()
    checkOthers()
    checkWays()
    checkSeveral()
    checkChanging()

    // Pausing: the timer stays, and rings once it's resumed
    expect("pause the timer", "?") // none set
    expect("set a 10 minute pasta timer", "timer 600000 pasta")
    val pasta = Timers.list.last().id
    expect("Pause the timer", "pause $pasta")
    expect("how long is left on the timer", "?")
    expect("pause the timer", "?") // already paused
    expect("restart the timer", "resume $pasta")
    expect("resume the timer", "?") // nothing paused
    expect("set a 5 minute egg timer", "timer 300000 egg")
    expect("pause the timer", "?") // two: she asks which
    val egg = Timers.list.last().id
    expect("pause the egg timer", "pause $egg")
    expect("pause all timers", "pause $pasta")
    expect("resume all timers", "resume $egg, resume $pasta")
    expect("cancel all timers", "cancel $egg, cancel $pasta")

    // How loud alarms and timers ring
    expect("Set the alarm volume to 40%", "alarm volume 40")
    expect("set the alarm volume to fifty percent", "alarm volume 50")
    expect("Lena, turn the alarm down", "alarm volume 40")
    expect("make the timers a little louder", "alarm volume 50")
    expect("turn up the volume of my alarms please", "alarm volume 60")
    expect("The alarm is too loud", "alarm volume 50")
    expect("the timer is too quiet", "alarm volume 60")
    expect("lower the alarm volume to 7", "alarm volume 10") // the quietest it goes, not an alarm at 7
    expect("How loud is my alarm?", "?")
    expect("change the alarm volume", "?") // to what?
    expect("set the alarm volume in the bedroom to 7", "-") // another room is for her tools
    expect("turn the volume down", "-") // her voice's
    expect("set a 10 minute timer to turn down the heat", "timer 600000 turn down heat")
    expect("cancel all timers", "cancel ${Timers.all(c).first { it.kind == CountdownKind.TIMER }.id}")
    expect("turn off my alarm", "?") // none set

    // Not hers
    expect("Turn on the alarm system", "-")
    expect("what is a timer circuit", "-")
    expect("How long is left?", "-") // no timers now, so it isn't about one
    expect("tell me a story about a timer that ran out and a dragon who loved alarms in the night", "-")
    expect("what time is it", "-")
    expect("remind me to set an alarm", "-")
    expect("arm the alarm", "-")

    // Android isn't letting her set alarms: she says so and sets nothing
    Timers.allow = false
    expect("set a 10 minute timer", "?")
    expect("wake me up at 6:45", "?")
    Timers.allow = true

    // While one rings
    Ringing.now.value = Countdown("r", CountdownKind.TIMER, 0)
    expect("turn it down", "alarm volume 10")
    expect("Stop", "stop")
    Ringing.now.value = Countdown("r", CountdownKind.TIMER, 0)
    expect("stop the timer", "stop")
    Ringing.now.value = Countdown("r", CountdownKind.ALARM, 0)
    expect("snooze", "snooze 10")
    expect("stop", "-") // nothing ringing any more: "stop" alone is for her

    if (failed > 0) {
        println("\n$failed sentence(s) not understood as expected.")
        kotlin.system.exitProcess(1)
    }
    println("\nEvery sentence understood as expected.")
}
