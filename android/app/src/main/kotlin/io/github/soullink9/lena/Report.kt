package io.github.soullink9.lena

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast

/**
 * Report this reply: an email about something offensive or harmful she said, to whoever publishes the app
 * (Google Play asks it of apps with an AI chat). Lena sends nothing herself: it opens the person's own email
 * app with the question and the reply filled in, and only they can send it.
 *
 * Off until [ADDRESS] has an address: without one there's nobody to report to, so nothing shows it.
 */
object Report {
    /** Where reports go. Everyone with the app can see it. */
    private const val ADDRESS = ""

    /** Whether there's an address to report to. */
    val available: Boolean get() = ADDRESS.isNotEmpty()

    /** Opens the email, ready to look over and send. */
    fun write(c: Context, question: String, answer: String) {
        val body = "What's wrong with it (offensive, harmful, something else)?\n\n\n" +
            "You asked:\n$question\n\nLena said:\n$answer\n\nLena ${Updates.installed(c)}"
        val email = Uri.parse("mailto:$ADDRESS?subject=${Uri.encode("Reporting a reply from Lena")}&body=${Uri.encode(body)}")
        try {
            c.startActivity(Intent(Intent.ACTION_SENDTO, email))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(c, "No email app here. Write to $ADDRESS", Toast.LENGTH_LONG).show()
        }
    }
}
