package io.github.soullink9.lena

import java.net.URLEncoder

/**
 * Report this reply: a GitHub issue about something offensive or harmful she said (Google Play asks it of
 * apps with an AI chat). Lena posts nothing herself: [ReportActivity] shows what would go in it, to change or
 * cut, then opens GitHub's own form filled in with that, and only the person can submit it there.
 *
 * Plain Kotlin and java.net only, so it can be checked away from Android.
 */
object Report {
    /** The form in .github/ISSUE_TEMPLATE; the names below are its fields' ids. */
    const val FORM = "${About.SOURCE_CODE}/issues/new?template=reply_report.yml"

    /** GitHub turns down addresses much over 8,000 characters. */
    private const val LONGEST = 7_500

    /** The form's address, filled in. A long text is cut at the end so that it all still fits. */
    fun address(question: String, reply: String, version: String): String {
        val start = "$FORM&version=${encode(version)}&asked=${fit(question, LONGEST / 5)}&said="
        return start + fit(reply, LONGEST - start.length)
    }

    /** [text] encoded for an address in at most [room] characters, ending in … if it had to be cut. */
    private fun fit(text: String, room: Int): String {
        val whole = encode(text.trim())
        if (whole.length <= room) return whole
        val more = encode("…")
        val fitting = StringBuilder()
        // Character by character as people see them, so none (an emoji, say) is cut in half.
        for (c in text.trim().codePoints().toArray()) {
            val next = encode(String(Character.toChars(c)))
            if (fitting.length + next.length + more.length > room) break
            fitting.append(next)
        }
        return fitting.append(more).toString()
    }

    private fun encode(text: String) = URLEncoder.encode(text, "UTF-8")
}
