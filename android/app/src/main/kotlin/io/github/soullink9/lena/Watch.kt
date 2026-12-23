package io.github.soullink9.lena

import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import java.net.Inet4Address
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.awaitCancellation

/**
 * Lena on a watch (Wear OS: a Samsung Galaxy Watch4 or newer, say). It's the same app, but there it's one small
 * screen to talk to her ([WatchActivity]): no dashboards, no sheet, no Settings, since none of them fit. See
 * docs/app/Watch.md.
 */
object Watch {
    /** Whether this is a watch. */
    fun isWatch(c: Context): Boolean = c.packageManager.hasSystemFeature(PackageManager.FEATURE_WATCH)

    /** Takes the wall display's home screen off a watch, so Android never offers Lena as its watch face's home. */
    fun settle(c: Context) {
        if (!isWatch(c)) return
        runCatching {
            c.packageManager.setComponentEnabledSetting(
                ComponentName(c, DashboardActivity::class.java),
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                PackageManager.DONT_KILL_APP,
            )
        }
    }

    /**
     * Keeps the watch on Wi-Fi for as long as this runs, and tells [onAddress] its address there, or null once that's
     * gone. A watch near its phone goes through the phone's Bluetooth and leaves Wi-Fi off, which is fine for talking
     * to her, but then the phone can't open the page it's set up with.
     */
    suspend fun onWifi(c: Context, onAddress: (String?) -> Unit) {
        val manager = c.getSystemService(ConnectivityManager::class.java) ?: return
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) =
                onAddress(properties.linkAddresses.map { it.address }.firstOrNull { it is Inet4Address && it.isSiteLocalAddress }?.hostAddress)

            override fun onLost(network: Network) = onAddress(null)
        }
        try {
            manager.requestNetwork(NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(), callback)
            awaitCancellation()
        } catch (e: CancellationException) {
            throw e
        } catch (e: RuntimeException) {
            Logs.w("Watch", "Android wouldn't turn on the watch's Wi-Fi", e)
            onAddress(PairingServer.localAddress()) // it may be on anyway
        } finally {
            runCatching { manager.unregisterNetworkCallback(callback) }
        }
    }
}
