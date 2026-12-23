// Written by tools/defaults.py from adjustments/defaults.env. Don't edit it by hand: type the new
// value after the setting's = sign there and run `python3 tools/defaults.py apply`.

package io.github.soullink9.lena

/**
 * Where every setting starts on a new install, and what Return to defaults goes back to. Prefs.kt
 * reads these; adjustments/defaults.env is where they're changed.
 */
object Defaults {
    /** Wall display › Screensaver › Screensaver after: 2 minutes */
    const val DIM_SECONDS: Int = 120
    /** Wall display › Screensaver › Each photo for: 1 minute */
    const val SLIDE_SECONDS: Int = 60
    /** Wall display › Screensaver › Transition: Fade */
    val SLIDE_TRANSITION: SlideTransition = SlideTransition.FADE
    /** Wall display › Screensaver › Shuffle: On */
    const val SLIDE_SHUFFLE: Boolean = true
    /** Wall display › Screensaver › Fit: Smart */
    val SLIDE_FRAMING: Framing = Framing.SMART
    /** Wall display › Screensaver › Time and her mood on top: On */
    const val SLIDE_OVERLAY: Boolean = true
    /** Wall display › Screensaver › Her dim clock at night: On */
    const val SLIDE_CLOCK_AT_NIGHT: Boolean = true
    /** Wall display › Cameras › Camera mode: Off */
    const val CAMERA_MODE: Boolean = false
    /** Wall display › Cameras › Show at first: Show all */
    val CAMERA_VIEW: CameraView = CameraView.SHOW_ALL
    /** Wall display › Cameras › What counts as motion: People, vehicles and the doorbell */
    val CAMERA_MOTION: MotionKind = MotionKind.PEOPLE_VEHICLES_DOORBELL
    /** Wall display › Cameras › Take turns every: 10 seconds */
    const val CAMERA_ROTATE_SECONDS: Int = 10
    /** Wall display › Cameras › Stay on motion for: 30 seconds */
    const val CAMERA_HOLD_SECONDS: Int = 30
    /** Wall display › Cameras › Sound: Off */
    const val CAMERA_SOUND: Boolean = false
    /** Talking to Lena › Wake word › Listen for her name: Off */
    const val WAKE_WORD: Boolean = false
    /** Talking to Lena › Wake word › Listens: Whenever Lena is open */
    const val WAKE_EVERYWHERE: Boolean = true
    /** Talking to Lena › Wake word › Her name: Lena */
    val WAKE_PHRASE: WakePhrase = WakePhrase.LENA
    /** Talking to Lena › Wake word › How sure she must be: Fewer false starts */
    val WAKE_SENSITIVITY: WakeSensitivity = WakeSensitivity.STRICT
    /** Talking to Lena › How she looks and sounds › Her look: Orb */
    val ASK_STYLE: AskStyle = AskStyle.ORB
    /** Talking to Lena › How she looks and sounds › Hearing you: Home Assistant */
    val HEARING: Hearing = Hearing.HOME_ASSISTANT
    /** Talking to Lena › How she looks and sounds › Her voice: Home Assistant's voice */
    val SPEAKING: Speaking = Speaking.HOME_ASSISTANT
    /** Talking to Lena › How she looks and sounds › Her voice follows her mood: Off */
    const val MOOD_VOICE: Boolean = false
    /** Talking to Lena › How she looks and sounds › Adjust her volume: On */
    const val AUTO_VOLUME: Boolean = true
    /** Talking to Lena › How she looks and sounds › Her quietest (phones and tablets): 20% */
    const val QUIETEST_VOLUME: Int = 20
    /** Talking to Lena › How she looks and sounds › Her loudest (phones and tablets): 100% */
    const val LOUDEST_VOLUME: Int = 100
    /** Talking to Lena › How she looks and sounds › Her quietest (TVs): 40% */
    const val TV_QUIETEST_VOLUME: Int = 40
    /** Talking to Lena › How she looks and sounds › Her loudest (TVs): 100% */
    const val TV_LOUDEST_VOLUME: Int = 100
    /** Talking to Lena › How she looks and sounds › Keep listening: After every reply */
    val FOLLOW_UP: FollowUp = FollowUp.ALWAYS
    /** Talking to Lena › How she looks and sounds › Cutting in: By saying her name */
    val CUTTING_IN: CuttingIn = CuttingIn.NAME
    /** Talking to Lena › Interacting with Lena › The assistant gesture opens: Talk to Lena */
    val ASSIST: AssistAction = AssistAction.ASK
    /** Talking to Lena › Interacting with Lena › On the lock screen: Off */
    const val LOCK_SCREEN: Boolean = false
    /** Talking to Lena › Interacting with Lena › Show her things: On */
    const val SHOW_THINGS: Boolean = true
    /** Talking to Lena › Interacting with Lena › Calls between rooms: On */
    const val ROOM_CALLS: Boolean = true
    /** Device customization › Notifications › Alerts on this device: Off */
    const val ALERTS: Boolean = false
    /** Device customization › Widgets and tile › Her mood on the widget: Off */
    const val WIDGET_MOOD: Boolean = false
}
