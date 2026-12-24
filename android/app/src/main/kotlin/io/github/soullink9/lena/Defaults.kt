// Written by tools/defaults.py from adjustments/defaults.env. Don't edit it by hand: type the new
// value after the setting's = sign there and run `python3 tools/defaults.py apply`.

package io.github.soullink9.lena

/**
 * Where every setting starts on a new install, and what Return to defaults goes back to. Prefs.kt
 * reads these; adjustments/defaults.env is where they're changed.
 */
object Defaults {
    /** Displays › Wake word: Lena */
    val WAKE_PHRASE: WakePhrase = WakePhrase.LENA
    /** Displays › How sure she must be: Fewer false starts */
    val WAKE_SENSITIVITY: WakeSensitivity = WakeSensitivity.STRICT
    /** Displays › Keep listening: After every reply */
    val FOLLOW_UP: FollowUp = FollowUp.ALWAYS
    /** Displays › Cutting in: By saying her name */
    val CUTTING_IN: CuttingIn = CuttingIn.NAME
    /** Displays › Her look: Orb */
    val ASK_STYLE: AskStyle = AskStyle.ORB
    /** Displays › Screensaver after: 2 minutes */
    const val DIM_SECONDS: Int = 120
    /** Settings › Listen for her name: Off */
    const val WAKE_WORD: Boolean = false
    /** Settings › Show her things: On */
    const val SHOW_THINGS: Boolean = true
    /** Settings › Calls between rooms: On */
    const val ROOM_CALLS: Boolean = true
    /** Settings › Show the house's cameras: Off */
    const val CAMERA_MODE: Boolean = false
    /** Settings › Where she speaks: This device */
    val SPEAKING: Speaking = Speaking.HOME_ASSISTANT
    /** Settings › Hearing you (phones and TVs): Home Assistant */
    val HEARING: Hearing = Hearing.HOME_ASSISTANT
    /** Settings › On the lock screen (phones): Off */
    const val LOCK_SCREEN: Boolean = false
    /** Settings › Alerts on this phone: Off */
    const val ALERTS: Boolean = false
    /** Settings › Her mood on the widget (phones): Off */
    const val WIDGET_MOOD: Boolean = false
    /** Fixed › Photo album › Each photo for: 1 minute */
    const val SLIDE_SECONDS: Int = 60
    /** Fixed › Photo album › Transition: Fade */
    val SLIDE_TRANSITION: SlideTransition = SlideTransition.FADE
    /** Fixed › Photo album › Shuffle: On */
    const val SLIDE_SHUFFLE: Boolean = true
    /** Fixed › Photo album › Fit: Smart */
    val SLIDE_FRAMING: Framing = Framing.SMART
    /** Fixed › Photo album › Time and her mood on top: On */
    const val SLIDE_OVERLAY: Boolean = true
    /** Fixed › Photo album › Her dim clock at night: On */
    const val SLIDE_CLOCK_AT_NIGHT: Boolean = true
    /** Fixed › Cameras › Show at first (afterwards, the view used last): Show all */
    val CAMERA_VIEW: CameraView = CameraView.SHOW_ALL
    /** Fixed › Cameras › What counts as motion: People, vehicles and the doorbell */
    val CAMERA_MOTION: MotionKind = MotionKind.PEOPLE_VEHICLES_DOORBELL
    /** Fixed › Cameras › Take turns every: 10 seconds */
    const val CAMERA_ROTATE_SECONDS: Int = 10
    /** Fixed › Cameras › Stay on motion for: 30 seconds */
    const val CAMERA_HOLD_SECONDS: Int = 30
    /** Fixed › Her volume › Her quietest (phones and tablets): 20% */
    const val QUIETEST_VOLUME: Int = 20
    /** Fixed › Her volume › Her loudest (phones and tablets): 100% */
    const val LOUDEST_VOLUME: Int = 100
    /** Fixed › Her volume › Her quietest (TVs): 40% */
    const val TV_QUIETEST_VOLUME: Int = 40
    /** Fixed › Her volume › Her loudest (TVs): 100% */
    const val TV_LOUDEST_VOLUME: Int = 100
}
