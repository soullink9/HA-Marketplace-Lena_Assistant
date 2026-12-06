@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.content.Context
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

/**
 * What Lena remembers: her own memory, kept by the Lena integration in Home Assistant. Fix or forget a
 * memory, or add one.
 */
class MemoryActivity : ComponentActivity() {

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    private var house: HomeAssistant? = null

    /** One list of memories and how to change them. */
    private class Store(
        val intro: String,
        val load: suspend () -> List<Entry>,
        val add: suspend (String) -> Unit,
        val update: suspend (Entry, String) -> Unit,
        val delete: suspend (Entry) -> Unit,
        val problem: (Throwable) -> String,
    )

    /** A memory as the list shows it. */
    private data class Entry(val id: String, val content: String, val detail: String)

    private val hers by lazy {
        val h = house!!
        val list = DEFAULT_MEMORY_LIST
        var current = emptyList<HouseMemory>()
        Store(
            intro = "Her own memory, kept by the Lena integration in Home Assistant. She uses it in the house, on your phone and here. Tap one to fix it.",
            load = { h.memories(list).also { current = it }.map { Entry(it.uid, it.text, "") } },
            add = { h.addMemory(list, it) },
            update = { item, text -> h.updateMemory(list, current.first { it.uid == item.id }, text) },
            delete = { item -> h.removeMemory(list, current.first { it.uid == item.id }) },
            problem = {
                when (it) {
                    is HaAuthException -> it.explained("Home Assistant turned down the token. Check it in settings.")
                    else -> "Couldn't reach her memory. Check Home Assistant in settings, and that the Lena integration is set up."
                }
            },
        )
    }

    /** Every touch or key: someone's using the wall display, so its screensaver waits (see [WallDisplay]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        WallDisplay.touched()
    }

    /** Her memory is in Home Assistant: without it there's nothing to show. */
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WallDisplay.watch(this)
        house = HomeAssistant.from(this)
        if (house == null) {
            finish()
            return
        }
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** A short message at the bottom of the screen. */
    private fun toast(text: String) = Toast.makeText(this, text, Toast.LENGTH_SHORT).show()

    /** Her memory, as one editable list. */
    @Composable
    private fun Screen() {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text("Her memory", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    navigationIcon = {
                        IconButton(onClick = { finish() }) {
                            Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back")
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            Column(
                Modifier.padding(padding).fillMaxSize().wrapContentWidth().widthIn(max = PAGE_MAX_WIDTH).fillMaxWidth().verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp).padding(top = 8.dp, bottom = 24.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Memories(hers)
            }
        }
    }

    // ---- Memories ---------------------------------------------------------------------------

    /**
     * One memory store as an editable list: tap to change, swipe or long-press to delete, a field at the
     * bottom to add.
     */
    @Composable
    private fun Memories(store: Store) {
        val scope = rememberCoroutineScope()
        var memories by remember { mutableStateOf<List<Entry>?>(null) }
        var error by remember { mutableStateOf<String?>(null) }
        var query by remember { mutableStateOf("") }
        var adding by remember { mutableStateOf(false) }
        var editing by remember { mutableStateOf<Entry?>(null) }
        var deleting by remember { mutableStateOf<Entry?>(null) }
        var refresh by remember { mutableIntStateOf(0) }

        LaunchedEffect(refresh) {
            runCatching { store.load() }
                .onSuccess { memories = it; error = null }
                .onFailure { error = store.problem(it) }
        }

        SearchField(query, "Search memories") { query = it }
        Footnote(store.intro)
        val shown = memories?.filter { query.isBlank() || it.content.contains(query.trim(), ignoreCase = true) }
        when {
            error != null -> Footnote(error!!)
            shown == null -> Loading()
            else -> Group {
                if (query.isBlank()) Item(Icons.Outlined.Add, "Add a memory", null) { adding = true }
                if (shown.isEmpty()) {
                    Item(null, if (query.isBlank()) "Nothing saved yet" else "No matching memories", null) {}
                }
                shown.forEach { m ->
                    Item(
                        icon = null,
                        title = m.content,
                        summary = m.detail.ifBlank { null },
                        maxTitleLines = 6,
                        trailing = { IconButton(onClick = { deleting = m }) { Icon(Icons.Outlined.Delete, "Forget") } },
                    ) { editing = m }
                }
            }
        }

        if (adding || editing != null) {
            val current = editing
            var text by remember(current?.id, adding) { mutableStateOf(current?.content ?: "") }
            AlertDialog(
                onDismissRequest = { editing = null; adding = false },
                title = { Text(if (current == null) "New memory" else "Edit memory") },
                text = { OutlinedTextField(value = text, onValueChange = { text = it }, minLines = 2, modifier = Modifier.fillMaxWidth()) },
                confirmButton = {
                    TextButton(enabled = text.isNotBlank(), onClick = {
                        val content = text.trim()
                        editing = null
                        adding = false
                        scope.launch {
                            val r = runCatching { if (current == null) store.add(content) else store.update(current, content) }
                            if (r.isFailure) toast(store.problem(r.exceptionOrNull()!!)) else refresh++
                        }
                    }) { Text("Save") }
                },
                dismissButton = { TextButton(onClick = { editing = null; adding = false }) { Text("Cancel") } },
            )
        }

        deleting?.let { m ->
            AlertDialog(
                onDismissRequest = { deleting = null },
                title = { Text("Forget this?") },
                text = { Text(m.content) },
                confirmButton = {
                    TextButton(
                        colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error),
                        onClick = {
                            deleting = null
                            scope.launch {
                                val r = runCatching { store.delete(m) }
                                if (r.isFailure) toast(store.problem(r.exceptionOrNull()!!)) else refresh++
                            }
                        },
                    ) { Text("Forget") }
                },
                dismissButton = { TextButton(onClick = { deleting = null }) { Text("Cancel") } },
            )
        }
    }

    /** A spinner while a list loads. */
    @Composable
    private fun Loading() {
        Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
    }
}

/**
 * The rounded, filled search box used in Her memory, Logs and Settings.
 *
 * On a TV the remote's arrows move focus onto the box on their way down the screen, and a text field that
 * gets focus opens the keyboard at once, covering the screen; Settings has its search box at the top, so
 * the keyboard came up every time. So on a TV the box stays read-only (no keyboard) while it only has
 * focus, and OK on the remote turns typing on: Compose's text field starts typing, and opens the keyboard,
 * as soon as a focused field stops being read-only. Moving off the box turns typing off again. On a phone
 * or tablet it's an ordinary text field.
 */
@Composable
fun SearchField(value: String, placeholder: String, modifier: Modifier = Modifier, onChange: (String) -> Unit) {
    val tv = Tv.isTv(LocalContext.current)
    var typing by remember { mutableStateOf(false) } // TV only: OK was pressed on the box
    TextField(
        value = value,
        onValueChange = onChange,
        placeholder = { Text(placeholder) },
        leadingIcon = { Icon(Icons.Outlined.Search, null) },
        trailingIcon = { if (value.isNotEmpty()) IconButton(onClick = { onChange("") }) { Icon(Icons.Outlined.Close, "Clear") } },
        readOnly = tv && !typing,
        singleLine = true,
        shape = RoundedCornerShape(28.dp),
        colors = TextFieldDefaults.colors(
            focusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent,
        ),
        modifier = modifier
            .fillMaxWidth()
            .onFocusChanged { if (tv && typing && !it.isFocused && !it.hasFocus) typing = false }
            .onPreviewKeyEvent { e ->
                val ok = e.key == Key.DirectionCenter || e.key == Key.Enter || e.key == Key.NumPadEnter
                if (!tv || typing || !ok) return@onPreviewKeyEvent false
                if (e.type == KeyEventType.KeyDown) typing = true
                true
            },
    )
}
