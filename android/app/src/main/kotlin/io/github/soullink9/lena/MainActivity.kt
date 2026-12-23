package io.github.soullink9.lena

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity

/**
 * The app icon: sends you where you're going and closes. Lena has no chat screen: you talk to her (the
 * Ask sheet, the wake word, the assistant gesture), and the app's own screen is Home, your Home Assistant
 * dashboards with her bar ([DashboardActivity]). Before Home Assistant is set up, it's Settings.
 *
 * It stays the launcher entry, so shortcuts, widgets and notifications made by older versions (a new chat,
 * Settings) still land somewhere sensible.
 */
class MainActivity : ComponentActivity() {

    companion object {
        const val ACTION_SETTINGS = "io.github.soullink9.lena.SETTINGS"

        /** From older widgets and shortcuts: "New chat", now the Ask sheet, ready to type. */
        private const val ACTION_NEW_CHAT = "io.github.soullink9.lena.NEW_CHAT"
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val next = when {
            Watch.isWatch(this) -> WatchActivity.intent(this)
            intent?.action == ACTION_SETTINGS || HomeAssistant.from(this) == null ->
                Intent(this, SettingsActivity::class.java)
            intent?.action == ACTION_NEW_CHAT -> AskActivity.intent(this)
            else -> Intent(this, DashboardActivity::class.java)
        }
        startActivity(next.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        finish()
    }
}
