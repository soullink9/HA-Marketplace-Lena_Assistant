package io.github.soullink9.lena

import androidx.compose.foundation.Image
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp

/** Material You: colours come from your wallpaper (on a TV, from the TV's own system colours). */
@Composable
fun LenaTheme(content: @Composable () -> Unit) {
    val context = LocalContext.current
    // Always dark on a TV (Tv.darkOnTv), even if a screen was opened another way.
    val tv = remember(context) { Tv.isTv(context) }
    val dark = isSystemInDarkTheme() || tv
    val scheme = if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
    MaterialTheme(colorScheme = scheme, content = content)
}

/** Lena's logo as a round avatar, as on the app icon. */
@Composable
fun LenaAvatar(size: Dp, modifier: Modifier = Modifier) {
    Image(
        painter = painterResource(R.drawable.lena_avatar),
        contentDescription = null,
        modifier = modifier.size(size).clip(CircleShape),
    )
}
