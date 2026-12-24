package io.github.soullink9.lena

import android.app.Application
import android.content.Context
import android.util.Log
import java.io.EOFException
import java.io.File
import java.io.IOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executors
import javax.net.ssl.SSLException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException

/**
 * Lena's log of problems: what went wrong and why, in words, kept in a small file in the app's private
 * storage (two files of at most 256 KB, the older dropped) and readable under Settings → Software version →
 * Logs. Only warnings and errors are kept there; what she was doing ([i]) goes to Android's log alone, so the
 * file stays readable. An expected failure (a request that failed, Home Assistant down) is one line with
 * its reason, without a stack trace; only something unexpected (a bug) keeps where it happened. While Home
 * Assistant can't be reached at all, that's one entry ([Outage]), not one per request that failed. It never
 * records messages, answers, tokens or passwords. Everything also goes to Android's log under "Lena/…".
 */
object Logs {
    /**
     * How serious an entry is. The letter is how it's stored in the file; the priority is Android's, for
     * its own log. [FIXED] closes a problem (Home Assistant answers again), so the log says it's over.
     * Files from before 2026.12.20.2 may still hold [INFO] entries; they aren't shown.
     */
    enum class Level(val letter: Char, val priority: Int) {
        INFO('I', Log.INFO), WARN('W', Log.WARN), ERROR('E', Log.ERROR), FIXED('F', Log.INFO);

        companion object {
            /** The level for a stored letter; anything unknown reads as info. */
            fun of(c: Char) = entries.firstOrNull { it.letter == c } ?: INFO
        }
    }

    /** One log entry, as Settings → Software version → Logs shows it. */
    data class Entry(val time: Long, val level: Level, val tag: String, val message: String)

    private const val MAX = 256 * 1024
    private val writer = Executors.newSingleThreadExecutor { Thread(it, "lena-log").apply { isDaemon = true } }
    @Volatile private var dir: File? = null

    /** Points the log at the app's private storage. Called first thing when the app starts. */
    fun init(c: Context) {
        dir = File(c.filesDir, "logs").apply { mkdirs() }
    }

    /** Something she did: Android's log only (adb logcat), never the file, which is for problems. */
    fun i(tag: String, message: String) {
        Log.println(Log.INFO, "Lena/$tag", message)
    }
    /** Something that went wrong but was handled. [error] adds its reason in words ([reason]). */
    fun w(tag: String, message: String, error: Throwable? = null) = add(Level.WARN, tag, message, error)
    /** Something that failed. [error] adds its reason in words ([reason]). */
    fun e(tag: String, message: String, error: Throwable? = null) = add(Level.ERROR, tag, message, error)
    /** A problem that's over (Home Assistant answers again). */
    fun fixed(tag: String, message: String) = add(Level.FIXED, tag, message, null)

    /** Lena is about to crash: written straight away, not queued, so it's saved before she goes. */
    fun crash(thread: String, error: Throwable) {
        val line = line(Level.ERROR, "Crash", "Lena crashed (thread $thread)", error)
        runCatching { synchronized(this) { append(line) } }
    }

    /**
     * Writes to Android's log at once and to the file on a background thread, so logging never slows the
     * screen down. A failure that only says Home Assistant can't be reached, while that's already logged as
     * an [Outage], stays out of the file: it would be the same news again for every request. So does work that
     * was cancelled because its screen closed or its turn was over ("The coroutine scope left the
     * composition"): nothing went wrong. (Work that ran out of time is a cancellation too, and is a problem.)
     */
    private fun add(level: Level, tag: String, message: String, error: Throwable?) {
        Log.println(level.priority, "Lena/$tag", message + (error?.let { "\n" + Log.getStackTraceString(it) } ?: ""))
        if (error is CancellationException && error !is TimeoutCancellationException) return
        if (error != null && Outage.covers(error)) return
        val line = line(level, tag, message, error)
        writer.execute { runCatching { synchronized(this) { append(line) } } }
    }

    /**
     * One line of the file: time, level, tag and message separated by tabs, with the message's own tabs,
     * backslashes and line breaks escaped so one entry is always one line. Credentials are blanked before
     * anything is written.
     */
    private fun line(level: Level, tag: String, message: String, error: Throwable?): String {
        val full = when {
            error == null -> message
            expected(error) -> "$message: ${reason(error)}"
            else -> "$message: ${reason(error)}\n${describe(error)}"
        }
        val text = redact(full)
        return "${System.currentTimeMillis()}\t${level.letter}\t${tag.replace('\t', ' ')}\t${text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", " ")}\n"
    }

    /**
     * A failure that's part of life with a network and a server (running out of time, or anything that's an
     * IOException: no connection, an HTTP error, a refused token): its reason says it all, so no stack trace.
     */
    private fun expected(t: Throwable): Boolean = t is IOException || t is TimeoutCancellationException

    /** Why something failed, in words, for the log and for screens that show it. */
    fun reason(t: Throwable): String = when (t) {
        is HaAuthException -> t.message ?: "Home Assistant refused Lena's token"
        is HaHttpException -> http(t.code) + (t.detail?.let { " ($it)" } ?: "")
        is UnknownHostException -> "the address couldn't be looked up (no network, or the phone's DNS doesn't know it)"
        is ConnectException -> "nothing answered at the address (Home Assistant or the proxy in front of it is down, or the address is wrong)"
        is NoRouteToHostException -> "no route to the address (another network, or the VPN is off)"
        is SocketTimeoutException ->
            if (t.message?.contains("connect", ignoreCase = true) == true) "no answer while connecting"
            else "no answer in time"
        is TimeoutCancellationException -> "no answer in time"
        is SSLException -> "the secure connection failed (${t.message ?: "certificate or TLS problem"})"
        is EOFException -> "the connection was cut off"
        is SocketException -> "the connection was cut off (${t.message ?: "socket closed"})"
        else -> t.message?.ifBlank { null }?.let { "${t.javaClass.simpleName}: $it" } ?: t.javaClass.simpleName
    }

    /** An HTTP status in words, with what it usually means when Home Assistant gives it. */
    fun http(code: Int): String = when (code) {
        400 -> "HTTP 400 Bad Request"
        404 -> "HTTP 404 Not Found"
        500 -> "HTTP 500 Internal Server Error: Home Assistant failed (its own log says why)"
        502 -> "HTTP 502 Bad Gateway: the proxy in front of Home Assistant got no answer from it (restarting or down)"
        503 -> "HTTP 503 Service Unavailable: Home Assistant is starting, or the proxy has nowhere to send it"
        504 -> "HTTP 504 Gateway Timeout: Home Assistant didn't answer the proxy in time"
        else -> "HTTP $code"
    }

    /** The exception and where it happened, without pages of framework frames: only for the unexpected. */
    private fun describe(t: Throwable): String {
        val out = StringBuilder()
        var e: Throwable? = t
        var depth = 0
        while (e != null && depth < 4) {
            out.append(if (depth == 0) "" else "Caused by: ").append(e.javaClass.name).append(": ").append(e.message ?: "").append('\n')
            e.stackTrace.take(if (depth == 0) 14 else 6).forEach { out.append("    at ").append(it).append('\n') }
            e = e.cause
            depth++
        }
        return out.toString().trimEnd()
    }

    /** Belt and braces: anything that looks like a credential is blanked out. */
    private fun redact(s: String): String = s
        .replace(Regex("(?i)(bearer\\s+)[A-Za-z0-9._\\-]+"), "$1•••")
        .replace(Regex("(?i)(token|password|authsig)=[^&\\s]+"), "$1=•••")
        .replace(Regex("\\b(ghp|github_pat|gho)_[A-Za-z0-9_]+"), "•••")

    /**
     * Appends a line. Past 256 KB the file becomes the old one (replacing the previous old one), so the log
     * never takes more than about half a megabyte.
     */
    private fun append(line: String) {
        val d = dir ?: return
        val f = File(d, "lena.log")
        if (f.length() > MAX) {
            File(d, "lena.1.log").delete()
            f.renameTo(File(d, "lena.1.log"))
        }
        File(d, "lena.log").appendText(line)
    }

    /** Every problem kept, newest first (info entries from older versions left out). */
    fun read(): List<Entry> {
        val d = dir ?: return emptyList()
        val lines = synchronized(this) {
            listOf(File(d, "lena.1.log"), File(d, "lena.log")).filter { it.exists() }.flatMap { it.readLines() }
        }
        return lines.mapNotNull { l ->
            val parts = l.split('\t', limit = 4)
            if (parts.size < 4) return@mapNotNull null
            val time = parts[0].toLongOrNull() ?: return@mapNotNull null
            val level = Level.of(parts[1].firstOrNull() ?: 'I')
            if (level == Level.INFO) return@mapNotNull null
            val message = Regex("\\\\(\\\\|n)").replace(parts[3]) { if (it.value == "\\n") "\n" else "\\" }
            Entry(time, level, parts[2], message)
        }.reversed()
    }

    /**
     * The same problem logged again and again (a camera that's offline, a photo that won't load) is one
     * [Problem] with the time it last happened: entries with the same level, tag and message. How often isn't
     * said; it helps nobody fix it.
     */
    data class Problem(val level: Level, val tag: String, val message: String, val last: Long)

    /** [entries] as problems, the most recent first. */
    fun problems(entries: List<Entry>): List<Problem> =
        entries.groupBy { Triple(it.level, it.tag, it.message) }
            .map { (key, same) -> Problem(key.first, key.second, key.third, same.maxOf { it.time }) }
            .sortedByDescending { it.last }

    /** Deletes both files, for Clear in Settings → Software version → Logs. */
    fun clear() {
        val d = dir ?: return
        synchronized(this) {
            File(d, "lena.log").delete()
            File(d, "lena.1.log").delete()
        }
    }
}

/**
 * Home Assistant not answering at all (the proxy says 502/503/504, nothing at the address, no network),
 * logged once when it starts and once when it's over, instead of once for every request in between: a
 * restart used to fill the log with the same failure from every screen. A blip it gets over within
 * [GRACE_MS] (a restart, Wi-Fi coming back) isn't logged at all, since nothing needed fixing; the entry is
 * only written on a failure after that. While it lasts, other entries whose error only says the same
 * ([covers]) stay out of the log; the closing entry says how many requests failed.
 */
object Outage {
    /** How long Home Assistant may not answer before it's a problem worth logging. */
    private const val GRACE_MS = 60_000L

    private var since = 0L
    private var lastFailure = 0L
    private var failures = 0
    private var logged = false

    /** Whether Home Assistant is known not to answer right now. */
    val active: Boolean get() = synchronized(this) { since != 0L }

    /** Whether [e] means Home Assistant couldn't be reached at all, rather than it refusing one request. */
    fun unreachable(e: Throwable): Boolean = when (e) {
        is HaHttpException -> e.code in 502..504
        is UnknownHostException, is ConnectException, is NoRouteToHostException -> true
        is SocketTimeoutException -> e.message?.contains("connect", ignoreCase = true) == true
        else -> false
    }

    /**
     * A request to Home Assistant failed with [e]. True when that's Home Assistant not answering: it's
     * logged as an outage (once), and the caller logs nothing of its own. False for any other failure.
     */
    fun failed(e: Throwable): Boolean {
        if (!unreachable(e)) return false
        failed(Logs.reason(e))
        return true
    }

    /** The same, with the reason in words (a dashboard page that didn't load). */
    fun failed(why: String) {
        val now = System.currentTimeMillis()
        val log = synchronized(this) {
            lastFailure = now
            failures++
            if (since == 0L) since = now
            val due = !logged && now - since >= GRACE_MS
            if (due) logged = true
            due
        }
        if (log) Logs.w("Home Assistant", "Can't reach Home Assistant: $why")
    }

    /** Home Assistant answered a request: an outage, if there was one, is over and says so. */
    fun answered() {
        val (from, to, count) = synchronized(this) {
            if (since == 0L) return
            val wasLogged = logged
            val outage = Triple(since, lastFailure, failures)
            since = 0L
            failures = 0
            logged = false
            if (!wasLogged) return // a blip, over before it was worth logging
            outage
        }
        val clock = { t: Long -> DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(t)) }
        val span = if (to - from < 60_000) "at ${clock(from)}" else "from ${clock(from)} to at least ${clock(to)}"
        Logs.fixed("Home Assistant", "Home Assistant answers again. It couldn't be reached $span; " +
            "$count ${if (count == 1) "request" else "requests"} failed meanwhile and aren't listed one by one.")
    }

    /** Whether [e] (or what caused it) only says Home Assistant can't be reached, during an outage. */
    fun covers(e: Throwable): Boolean {
        if (!active) return false
        var t: Throwable? = e
        var depth = 0
        while (t != null && depth < 4) {
            if (unreachable(t)) return true
            t = t.cause
            depth++
        }
        return false
    }
}

/**
 * Starts the log, catches crashes into it, tidies away an update once it's installed, readies the ringing
 * and starts watching the network ([Connections.watchNetwork]).
 */
class LenaApp : Application() {
    /**
     * Starts the log before anything else, then records any crash before Android's own handler ends the
     * app, and tidies away an update that has been installed.
     */
    override fun onCreate() {
        super.onCreate()
        Logs.init(this)
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, error ->
            Logs.crash(thread.name, error)
            previous?.uncaughtException(thread, error)
        }
        SharedSettings.start(this)
        Updates.cleanUp(this)
        Watch.settle(this)
        AppVisible.track(this)
        Ringing.channel(this)
        Ringing.followScreens(this)
        Emergencies.followScreens(this)
        FigureShow.followScreens(this)
        // Android says when the network comes back, so waiting screens and requests carry on at once.
        Connections.watchNetwork(this)
    }
}
