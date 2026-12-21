package io.github.soullink9.lena

/**
 * The photos of one album the slideshow couldn't show, by reason, so the log gets one entry for each reason
 * instead of one for every photo every time round. Also slows the slideshow down while nothing loads: it used
 * to run through a whole album of missing photos at about one a second, over and over. Plain Kotlin (no
 * Android), checked by tests/app/connection_check.
 */
class SlideProblems(private val album: String) {
    /** Each photo that couldn't be shown when last tried, and why. */
    private val reasons = HashMap<String, String>()

    /** Photos in a row that couldn't be shown. */
    private var inARow = 0

    /** The album was listed again: photos no longer in it don't count any more. */
    fun listed(photos: Collection<String>) {
        reasons.keys.retainAll(photos.toSet())
    }

    /** [photo] is on the screen, so whatever was wrong with it is over. */
    fun shown(photo: String) {
        inARow = 0
        reasons.remove(photo)
    }

    /**
     * [photo] couldn't be shown, because of [reason] (a sentence that doesn't name the photo). True when no
     * other photo has that reason already, so it's news for the log.
     */
    fun failed(photo: String, reason: String): Boolean {
        inARow++
        val news = reason !in reasons.values
        reasons[photo] = reason
        return news
    }

    /** A photo couldn't be tried at all (Home Assistant is down): not the photo's fault, but no reason to hurry. */
    fun unreachable() {
        inARow++
    }

    /** What the log, and a screen with no photo on it yet, says about [reason]. */
    fun describe(reason: String): String = "Some photos in $album can't be shown. $reason"

    /**
     * How long to wait before the next photo after one that couldn't be shown: a second for the odd one, so
     * the slideshow hardly pauses, but as long as a photo is shown for ([slideMs]) once several failed in a row.
     */
    fun pauseMs(slideMs: Long): Long = if (inARow <= FEW) SKIP_MS else slideMs.coerceAtLeast(SKIP_MS)

    private companion object {
        const val SKIP_MS = 1_000L
        const val FEW = 5
    }
}
