package io.github.soullink9.lena

/**
 * The refresh button on Settings' Home Assistant row, in place of separate reload buttons: it checks Home
 * Assistant again, and the dashboards reload their page the next time they're shown.
 */
object Refresh {
    /** Goes up by one on each refresh; a screen compares it with the one it last loaded at. */
    @Volatile
    var generation = 0
        private set

    /** Asks every open screen to reload its page when it's next shown. */
    fun request() {
        generation++
    }
}
