@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.content.Context
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.os.Bundle
import android.text.format.DateFormat
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.Date

/**
 * Settings → Software version → Logs: the problems Lena logged, newest first, the same one repeated shown once
 * with how often ([Logs.problems]). Copy or share what you see, for example to ask for help; nothing leaves
 * the phone otherwise.
 */
class LogsActivity : ComponentActivity() {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    /** Every touch or key: someone's using the wall display, so its screensaver waits (see [WallDisplay]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        WallDisplay.touched()
    }

    /** Edge to edge, like the rest of the app. */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WallDisplay.watch(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** The problems, newest first, with search, copy, share and clear in the top bar. */
    @Composable
    private fun Screen() {
        var query by remember { mutableStateOf("") }
        var problems by remember { mutableStateOf<List<Logs.Problem>?>(null) }
        var refresh by remember { mutableIntStateOf(0) }
        var clearing by remember { mutableStateOf(false) }

        LaunchedEffect(refresh) {
            problems = withContext(Dispatchers.IO) { Logs.problems(Logs.read()) }
        }

        val shown = problems.orEmpty()
            .filter { query.isBlank() || it.message.contains(query, true) || it.tag.contains(query, true) }
        val asText = { shown.joinToString("\n") { asLine(it) } }

        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text("Logs") },
                    navigationIcon = { IconButton(onClick = { finish() }) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") } },
                    actions = {
                        IconButton(onClick = { refresh++ }) { Icon(Icons.Outlined.Refresh, "Refresh") }
                        IconButton(onClick = {
                            getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Lena logs", asText()))
                        }) { Icon(Icons.Outlined.ContentCopy, "Copy") }
                        IconButton(onClick = {
                            startActivity(Intent.createChooser(
                                Intent(Intent.ACTION_SEND).setType("text/plain")
                                    .putExtra(Intent.EXTRA_SUBJECT, "Lena ${Updates.installed(this@LogsActivity)} logs")
                                    .putExtra(Intent.EXTRA_TEXT, asText()),
                                "Share logs",
                            ))
                        }) { Icon(Icons.Outlined.Share, "Share") }
                        IconButton(onClick = { clearing = true }) { Icon(Icons.Outlined.Delete, "Clear") }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            Column(Modifier.padding(padding).fillMaxSize()) {
                SearchField(query, "Search the log", Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) { query = it }
                when {
                    problems == null -> Footnote("Loading…")
                    shown.isEmpty() -> Footnote(if (query.isBlank()) "No problems logged." else "Nothing matches.")
                }
                LazyColumn(
                    contentPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 4.dp, bottom = 24.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    itemsIndexed(shown) { i, p -> ProblemRow(p, first = i == 0, last = i == shown.lastIndex) }
                }
            }
        }

        if (clearing) AlertDialog(
            onDismissRequest = { clearing = false },
            title = { Text("Clear the log?") },
            text = { Text("Lena's own log is deleted from ${Tv.thisDevice(this@LogsActivity)}.") },
            confirmButton = {
                TextButton(colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error), onClick = {
                    Logs.clear()
                    clearing = false
                    refresh++
                }) { Text("Clear") }
            },
            dismissButton = { TextButton(onClick = { clearing = false }) { Text("Cancel") } },
        )
    }

    /** How often a problem happened, and since when, or null if it happened once. */
    private fun repeats(p: Logs.Problem): String? =
        if (p.times == 1) null else "${p.times} times since ${stamp(p.first)}"

    /** A problem as one line of copied or shared text. */
    private fun asLine(p: Logs.Problem): String {
        val often = repeats(p)?.let { " ($it)" } ?: ""
        return "${stamp(p.last)}  ${p.level.letter}  ${p.tag}: ${p.message}$often"
    }

    /**
     * One problem: tap to see all of it (where an unexpected one happened folds away until then). One that
     * happened more than once says how often and since when; the time is the last.
     */
    @Composable
    private fun ProblemRow(e: Logs.Problem, first: Boolean, last: Boolean) {
        var open by remember(e) { mutableStateOf(false) }
        val (icon, tint) = when (e.level) {
            Logs.Level.ERROR -> Icons.Outlined.ErrorOutline to MaterialTheme.colorScheme.error
            Logs.Level.WARN -> Icons.Outlined.WarningAmber to Color(0xFFE0A030)
            Logs.Level.FIXED -> Icons.Outlined.CheckCircle to MaterialTheme.colorScheme.primary
            Logs.Level.INFO -> Icons.Outlined.Info to MaterialTheme.colorScheme.onSurfaceVariant
        }
        val shape = RoundedCornerShape(
            topStart = if (first) 20.dp else 4.dp, topEnd = if (first) 20.dp else 4.dp,
            bottomStart = if (last) 20.dp else 4.dp, bottomEnd = if (last) 20.dp else 4.dp,
        )
        Row(
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            modifier = rowModifier(minHeight = 0.dp).clip(shape).clickable { open = !open }.padding(horizontal = 16.dp, vertical = 12.dp),
        ) {
            Icon(icon, e.level.name, tint = tint, modifier = Modifier.size(20.dp).padding(top = 2.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(e.tag, style = MaterialTheme.typography.labelLarge, modifier = Modifier.weight(1f))
                    Text(stamp(e.last), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                val firstLine = e.message.substringBefore('\n')
                Text(firstLine, style = MaterialTheme.typography.bodyMedium, maxLines = if (open) Int.MAX_VALUE else 3, overflow = TextOverflow.Ellipsis)
                repeats(e)?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                if (open && e.message.contains('\n')) {
                    Text(e.message.substringAfter('\n'), fontFamily = FontFamily.Monospace, fontSize = 11.sp, lineHeight = 14.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(top = 6.dp))
                } else if (e.message.contains('\n')) {
                    Text("Tap for details", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                }
            }
        }
    }

    /** An entry's time, to the second. */
    private fun stamp(t: Long): String = DateFormat.format("MMM d, HH:mm:ss", Date(t)).toString()
}
