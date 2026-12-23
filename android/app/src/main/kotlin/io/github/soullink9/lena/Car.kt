package io.github.soullink9.lena

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothClass
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothHeadset
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioManager
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Your car (Settings → Your car): one paired Bluetooth device whose voice button she answers, on the wheel or the
 * dashboard. Off until a car is chosen.
 *
 * The button is part of Bluetooth's hands-free calls. Android passes a press on as "start voice commands"
 * (ACTION_VOICE_COMMAND) to whichever app you've picked for it, and [CarActivity] is Lena's. While Android Auto is
 * running the button belongs to Google's assistant, and no other app gets it.
 */
object Car {
    private const val PREFS = "lena_car"

    /** A paired device, by its Bluetooth address and the name it's paired under. */
    data class Paired(val address: String, val name: String)

    /** Whether someone's talking to her through the car right now, for Home Assistant ([DisplaySync]). */
    @Volatile
    var talking = false

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** The car you've chosen, or null: then she leaves the voice button of every car and headset alone. */
    fun chosen(c: Context): Paired? = p(c).getString("address", null)?.let { Paired(it, p(c).getString("name", null) ?: "Your car") }

    /** Chooses your car, or with null none any more. */
    fun choose(c: Context, car: Paired?) {
        p(c).edit().putString("address", car?.address).putString("name", car?.name).apply()
        offer(c, car != null)
    }

    /**
     * Whether Android may offer Lena for the voice button. Off without a car, so nobody who doesn't use this is asked
     * which app their headset's button should open.
     */
    private fun offer(c: Context, on: Boolean) = c.packageManager.setComponentEnabledSetting(
        ComponentName(c, CarActivity::class.java),
        if (on) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
        PackageManager.DONT_KILL_APP,
    )

    /** What Android asks for before an app may see your paired devices (Android 12 and later), and the microphone. */
    val permissions: Array<String> =
        if (Compat.asksForBluetooth) arrayOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.RECORD_AUDIO)
        else arrayOf(Manifest.permission.RECORD_AUDIO)

    fun allowed(c: Context) = permissions.all { c.checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    /** The paired devices that could be a car: anything with sound, cars and hands-free kits first. */
    @SuppressLint("MissingPermission") // [allowed]
    fun paired(c: Context): List<Paired> {
        if (!allowed(c)) return emptyList()
        val bonded = c.getSystemService(BluetoothManager::class.java)?.adapter?.bondedDevices.orEmpty()
        return bonded
            .filter { it.bluetoothClass?.majorDeviceClass == BluetoothClass.Device.Major.AUDIO_VIDEO }
            .sortedWith(compareByDescending<BluetoothDevice> { it.bluetoothClass?.deviceClass in CARS }.thenBy { it.name.orEmpty().lowercase() })
            .map { Paired(it.address, it.alias ?: it.name ?: "Unnamed device") }
    }

    private val CARS = setOf(
        BluetoothClass.Device.AUDIO_VIDEO_CAR_AUDIO, BluetoothClass.Device.AUDIO_VIDEO_HANDSFREE,
    )

    /** What a press of the button opens, as Android would decide it now. */
    enum class Opens { LENA, ASKS, SOMETHING_ELSE }

    fun buttonOpens(c: Context): Opens {
        val now = c.packageManager.resolveActivity(Intent(Intent.ACTION_VOICE_COMMAND), PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo
        return when {
            now?.packageName == c.packageName -> Opens.LENA
            // Android's own list of apps to pick from (some makers have their own).
            now == null || now.packageName == "android" || "Resolver" in now.name -> Opens.ASKS
            else -> Opens.SOMETHING_ELSE
        }
    }

    /** Presses the button from Settings: Android asks which app to open, so it's settled before you drive. */
    fun tryButton(c: Context) = c.startActivity(
        Intent(Intent.ACTION_VOICE_COMMAND).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra(CarActivity.EXTRA_FROM_SETTINGS, true)
    )
}

/**
 * The sound of one conversation through the car: its microphone and speakers, the way a call uses them. The car shows
 * it as a call or as its voice screen, and lowers the music by itself.
 *
 * Android only opens this for an app that answers the button within a few seconds
 * (BluetoothHeadset.startVoiceRecognition), and closes it when you press the button again; [untilClosed] waits for that.
 */
@SuppressLint("MissingPermission") // CarActivity checks Car.allowed first
class CarLink private constructor(private val c: Context, private val headset: BluetoothHeadset, private val car: BluetoothDevice) {

    companion object {
        private const val PROXY_MS = 2_000L // to reach Android's Bluetooth
        private const val OPEN_MS = 6_000L // for the car to open its microphone
        private const val DEVICE_MS = 2_000L // then for Android to list it
        private const val LOOK_MS = 200L

        /** The chosen car, if it's connected for calls right now; null when the button was some other device's. */
        suspend fun to(c: Context, address: String): CarLink? {
            val adapter = c.getSystemService(BluetoothManager::class.java)?.adapter ?: return null
            val reached = CompletableDeferred<BluetoothHeadset?>()
            val asked = adapter.getProfileProxy(c.applicationContext, object : BluetoothProfile.ServiceListener {
                override fun onServiceConnected(profile: Int, proxy: BluetoothProfile) {
                    // Too late: it's given back at once.
                    if (!reached.complete(proxy as BluetoothHeadset)) adapter.closeProfileProxy(profile, proxy)
                }

                override fun onServiceDisconnected(profile: Int) {}
            }, BluetoothProfile.HEADSET)
            if (!asked) return null
            val headset = withTimeoutOrNull(PROXY_MS) { reached.await() }
            if (headset == null) {
                reached.complete(null)
                return null
            }
            val car = headset.connectedDevices.firstOrNull { it.address == address }
            if (car == null) adapter.closeProfileProxy(BluetoothProfile.HEADSET, headset)
            return car?.let { CarLink(c, headset, it) }
        }
    }

    private val audio = c.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE).setAudioAttributes(callAttributes).build()

    /** The car's microphone, once it's open. */
    var microphone: AudioDeviceInfo? = null
        private set

    /** Opens the car's microphone and speakers for her. False when the car or Android wouldn't. */
    suspend fun open(): Boolean {
        audio.requestAudioFocus(focus)
        if (!headset.startVoiceRecognition(car)) return false
        val on = withTimeoutOrNull(OPEN_MS) {
            while (!headset.isAudioConnected(car)) delay(LOOK_MS)
            true
        }
        if (on != true) return false
        microphone = withTimeoutOrNull(DEVICE_MS) {
            var found: AudioDeviceInfo?
            while (true) {
                found = audio.getDevices(AudioManager.GET_DEVICES_INPUTS).firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
                if (found != null) break
                delay(LOOK_MS)
            }
            found
        } ?: return false
        speakThere(true)
        return true
    }

    /** Whether her voice, sound for a call ([callAttributes]), goes to the car rather than the phone. */
    @Suppress("DEPRECATION") // the only way before Android 12
    private fun speakThere(on: Boolean) {
        if (Compat.choosesCallDevice) {
            if (!on) return audio.clearCommunicationDevice()
            audio.availableCommunicationDevices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }?.let(audio::setCommunicationDevice)
        } else if (on) {
            audio.startBluetoothSco()
            audio.isBluetoothScoOn = true
        } else {
            audio.isBluetoothScoOn = false
            audio.stopBluetoothSco()
        }
    }

    /** Returns when the car has closed it: the button was pressed again, a call came in, or the car is gone. */
    suspend fun untilClosed() {
        while (headset.isAudioConnected(car)) delay(LOOK_MS)
    }

    /** Gives the car its sound back. Safe to call whatever happened before. */
    fun close() {
        runCatching { speakThere(false) }
        runCatching { headset.stopVoiceRecognition(car) }
        audio.abandonAudioFocusRequest(focus)
        c.getSystemService(BluetoothManager::class.java)?.adapter?.closeProfileProxy(BluetoothProfile.HEADSET, headset)
    }
}
