package io.github.soullink9.lena

import androidx.compose.foundation.Image
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp

/**
 * Material You: colours come from your wallpaper (on a TV, from the TV's own system colours). Before
 * Android 12 (Android TV boxes like the Shield) there's none to take them from, so it's Material's own.
 */
@Composable
fun LenaTheme(content: @Composable () -> Unit) {
    val context = LocalContext.current
    // Always dark on a TV (Tv.darkOnTv), even if a screen was opened another way.
    val tv = remember(context) { Tv.isTv(context) }
    val dark = isSystemInDarkTheme() || tv
    // A plain if around the Android 12 calls, the form the build's version check (lint) is sure to follow.
    val scheme = if (Compat.wallpaperColours) {
        if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    } else {
        if (dark) darkColorScheme() else lightColorScheme()
    }
    MaterialTheme(colorScheme = scheme, content = content)
}

/**
 * Lena's logo as a round avatar, as on the app icon. [label] is what a screen reader says, for where the
 * avatar is a button by itself; elsewhere it's decoration.
 */
@Composable
fun LenaAvatar(size: Dp, modifier: Modifier = Modifier, label: String? = null) {
    Image(
        painter = painterResource(R.drawable.lena_avatar),
        contentDescription = label,
        modifier = modifier.size(size).clip(CircleShape),
    )
}
