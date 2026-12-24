package io.github.soullink9.lena

import android.app.Activity
import android.content.Intent
import android.os.SystemClock
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The wall display on every Lena screen, not only the dashboards.
 *
 * In dashboard mode (Lena's wall display is this device's home screen, see
 * [DashboardActivity.isHomeScreen]) every screen keeps the display on, so it never goes dark. After
 * the home's Screensaver after ([Prefs.dimSeconds]) without a touch, on whichever screen is
 * showing (Memory, Settings, Logs), the dashboard comes forward with its screensaver
 * on, and a touch on the screensaver shows the dashboard.
 *
 * One clock is shared by every screen, so moving from one to another doesn't start the wait again.
 * Typing and talking to her in the sheet ([Busy.talking]) count as
 * someone being there: the wait starts again once they're done.
 *
 * Each screen calls [watch] in onCreate and [touched] from onUserInteraction(); [watch] also says
 * Home Assistant's announcements there ([DisplaySync]). The dashboard has the screensaver itself, so it
 * only uses the clock (and watches for announcements itself).
 */
object WallDisplay {

    /** When someone last touched any Lena screen, on the clock that doesn't jump when the time is set. */
    @Volatile
    private var lastTouch = SystemClock.elapsedRealtime()

    /**
     * The same, but only when someone really used it: not the app starting, someone walking in, or Lena speaking by
     * herself. Null when nobody has yet.
     */
    @Volatile
    private var lastUse: Long? = null

    /** Someone touched a screen, or asked her something: the wait starts again. */
    fun touched() {
        waitAgain()
        lastUse = lastTouch
    }

    /** The wait starts again without anyone having used it: someone walked in, or she's still talking. */
    fun waitAgain() {
        lastTouch = SystemClock.elapsedRealtime()
    }

    /** How many seconds ago someone last used this display; null when nobody has since the app started. */
    fun usedSecondsAgo(): Long? = lastUse?.let { (SystemClock.elapsedRealtime() - it) / 1000 }

    /** How long since anyone touched a Lena screen. */
    fun idleMillis(): Long = SystemClock.elapsedRealtime() - lastTouch

    /** Whether the keyboard is up on this screen; typing counts as someone being there. */
    fun typing(a: Activity): Boolean =
        a.window.decorView.rootWindowInsets?.isVisible(android.view.WindowInsets.Type.ime()) == true

    /** In dashboard mode the display stays on; otherwise it sleeps as usual. */
    fun keepScreenOn(a: Activity, on: Boolean) {
        if (on) a.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else a.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    /**
     * While [a] is on screen: in dashboard mode, keeps the display on and brings up the screensaver once no
     * one has touched any screen for the set time.
     */
    fun watch(a: ComponentActivity) {
        // Announcements from Home Assistant are said on whichever screen is showing.
        DisplaySync.watch(a)
        a.lifecycleScope.launch {
            a.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                // Checked on every return, since the home app can be changed in Android's settings meanwhile.
                val home = DashboardActivity.isHomeScreen(a)
                keepScreenOn(a, home)
                if (!home) return@repeatOnLifecycle
                while (true) {
                    delay(3_000)
                    if (Busy.talking || typing(a)) {
                        waitAgain()
                        continue
                    }
                    val dim = Prefs.dimSeconds(a)
                    if (dim <= 0 || idleMillis() < dim * 1000L) continue
                    showScreensaver(a)
                    return@repeatOnLifecycle
                }
            }
        }
    }

    /**
     * The dashboard, straight to its screensaver. This screen closes, so a touch on the screensaver shows
     * the dashboard rather than coming back here.
     */
    private fun showScreensaver(a: Activity) {
        Logs.i("Wall display", "No one around; the screensaver")
        a.startActivity(
            Intent(a, DashboardActivity::class.java)
                .putExtra(DashboardActivity.EXTRA_IDLE, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        )
        a.finish()
    }
}
