package io.github.soullink9.lena

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ShortcutManager
import androidx.work.WorkManager

/**
 * After a restart or an update Android has forgotten the app's alarms, so they're set again, as they are
 * once she's allowed to set them after not being ([Timers.allowed]); after an update it also tidies away the downloaded APK.
 */
class BootReceiver : BroadcastReceiver() {
    private companion object {
        /** AlarmManager's constant of the same name, which Android 11 doesn't have (nor ever sends). */
        const val ALARMS_ALLOWED = "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED"
    }

    /** The phone started, Lena was updated, or Android lets her set exact alarms again. */
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            Timers.rearm(context)
        }
        if (intent.action == ALARMS_ALLOWED) Timers.rearm(context)
        if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            Updates.afterUpdate(context)
            Leftovers.clear(context)
        }
    }
}

/** What quick prompts, scheduled prompts, her mood on the widget and Hearing you, all up to v2026.12.24.2, left on the device. */
private object Leftovers {
    /** Clears them after an update. Their alarms went with the update itself, and nothing sets them again. */
    fun clear(c: Context) {
        WorkManager.getInstance(c).cancelUniqueWork("widget-mood")
        c.getSystemService(ShortcutManager::class.java).removeAllDynamicShortcuts()
        c.getSystemService(NotificationManager::class.java).deleteNotificationChannel("scheduled")
        c.deleteSharedPreferences("lena_alarms")
        Prefs.edit(c).remove("quick_prompts").remove("schedules").remove("widget_mood").remove("hearing").apply()
    }
}
