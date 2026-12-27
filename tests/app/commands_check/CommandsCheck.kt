// Example sentences and what each should do. "-" means it isn't hers (it goes on to Assist);
// "?" means she answers without setting anything (asks how long, says what's set).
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
    expect("when is my alarm", "?")
    expect("cancel my 6:05 alarm", "cancel 20")
    expect("cancel my alarm", "?") // several: she asks which
    expect("set an alarm", "?")

    // Pausing: the timer stays, and rings once it's resumed
    expect("pause the timer", "?") // none set
    expect("set a 10 minute pasta timer", "timer 600000 pasta")
    expect("Pause the timer", "pause 24")
    expect("how long is left on the timer", "?")
    expect("pause the timer", "?") // already paused
    expect("restart the timer", "resume 24")
    expect("resume the timer", "?") // nothing paused
    expect("set a 5 minute egg timer", "timer 300000 egg")
    expect("pause the timer", "?") // two: she asks which
    expect("pause the egg timer", "pause 25")
    expect("pause all timers", "pause 24")
    expect("resume all timers", "resume 25, resume 24")
    expect("cancel all timers", "cancel 25, cancel 24")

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
    expect("turn off the alarm", "?") // none set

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
    expect("snooze", "snooze")
    expect("stop", "-") // nothing ringing any more: "stop" alone is for her

    if (failed > 0) {
        println("\n$failed sentence(s) not understood as expected.")
        kotlin.system.exitProcess(1)
    }
    println("\nEvery sentence understood as expected.")
}
