package io.github.soullink9.lena

import java.io.EOFException
import java.io.IOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLException

// The ways a request to Home Assistant can fail, and which of them are worth trying again.
// Plain Kotlin, so tests/app/connection_check can check the rules away from Android.

/** Home Assistant turned the token down (HTTP 401): it was revoked, or it's wrong. */
open class HaAuthException(message: String = "Home Assistant token rejected") : IOException(message)

/**
 * Home Assistant won't talk to this device at all (HTTP 403), whatever the token. Most often it has banned
 * the device's address after failed sign-ins (ip_bans.yaml); otherwise a proxy or firewall in front of it
 * refuses the device. A kind of [HaAuthException], so every screen that handles a refused token handles
 * this too, but its message says what's really wrong. [reason] is the Lena integration's own answer when
 * it was the one refusing (the token's user isn't allowed under Who may use Lena), which says what to do.
 */
class HaForbiddenException(reason: String? = null) : HaAuthException(
    reason ?: ("Home Assistant won't talk to this device (HTTP 403), whatever the token. Most likely it banned this " +
        "device's address after failed sign-ins: remove the address from ip_bans.yaml in Home Assistant's " +
        "config folder and restart Home Assistant (its notifications say which address). Otherwise a proxy " +
        "or firewall in front of Home Assistant is refusing this device.")
)

/**
 * What to tell someone when Home Assistant refused: [refused] for a turned-down token, or why it won't talk
 * to this device at all (a 403, [HaForbiddenException]), which a new token wouldn't fix.
 */
fun HaAuthException.explained(refused: String): String = if (this is HaForbiddenException) message ?: refused else refused

/**
 * Home Assistant answered with an error. The message stays "HTTP <code>" (what callers check); [detail] is
 * Home Assistant's own explanation, when it gave one ("There's no tidy to undo").
 */
class HaHttpException(val code: Int, val detail: String?) : IOException("HTTP $code")

/** When to try a failed request again, and how long to wait first. */
object Retry {
    /** The waits before each new try of a failed request: two more tries in all. */
    val WAITS_MS = listOf(700L, 2_000L)

    /**
     * What a reverse proxy answers while the server behind it restarts (bad gateway, unavailable, gateway
     * timeout): the server didn't handle the request, so a GET is worth trying again.
     */
    private val RESTARTING = setOf(502, 503, 504)

    /**
     * Whether a failed request is worth trying again. A request that may already have reached the server
     * is only repeated if it's a GET, so nothing is ever sent twice. Answers that won't change (a refused
     * token, most HTTP errors) aren't tried again.
     */
    fun retryable(e: IOException, method: String): Boolean {
        val get = method == "GET"
        return when {
            e is HaAuthException -> false
            e.message?.startsWith("HTTP ") == true -> get && httpCode(e) in RESTARTING
            // Never reached the server: no route, no name, no connection.
            e is ConnectException || e is UnknownHostException || e is NoRouteToHostException -> true
            e is SocketTimeoutException && e.message?.contains("connect", ignoreCase = true) == true -> true
            // A reused connection the server had already closed: the request was never read.
            e is EOFException || e.message?.contains("unexpected end of stream", ignoreCase = true) == true -> true
            // Anything else may have reached the server; only a GET is safe to send again.
            get -> e is SocketTimeoutException || e is SocketException || e is SSLException
            else -> false
        }
    }

    /** The status code in an "HTTP 503" failure, or null. */
    private fun httpCode(e: IOException): Int? =
        (e as? HaHttpException)?.code ?: e.message?.removePrefix("HTTP ")?.substringBefore(' ')?.toIntOrNull()
}
