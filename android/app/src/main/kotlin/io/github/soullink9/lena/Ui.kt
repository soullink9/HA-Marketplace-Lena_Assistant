package io.github.soullink9.lena

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.foundation.border
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.runtime.getValue
import androidx.compose.material3.TextButton
import androidx.compose.material3.AlertDialog
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.IconButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext

// Lena's look: rows in rounded groups with a thin gap between them, like a phone's own
// settings. Settings, Logs and the other pages all use these.

/** A row's background. [container] defaults to the page's raised surface. */
@Composable
fun rowModifier(container: Color = MaterialTheme.colorScheme.surfaceContainer, minHeight: Dp = 64.dp): Modifier =
    Modifier.fillMaxWidth().heightIn(min = minHeight).focusOutline().background(container)

/**
 * An outline round whatever the TV remote (or a keyboard) is on, so you can see where you are; touch never
 * shows it. Put it before the clickable part it outlines.
 */
@Composable
fun Modifier.focusOutline(): Modifier {
    var focused by remember { mutableStateOf(false) }
    val colour = MaterialTheme.colorScheme.primary
    return this.onFocusChanged { focused = it.hasFocus }
        .then(if (focused) Modifier.border(3.dp, colour) else Modifier)
}

/** Rows that belong together: rounded as a whole, with a thin gap between rows. */
@Composable
fun Group(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)), verticalArrangement = Arrangement.spacedBy(2.dp), content = content)
}

/**
 * A tappable row: icon, title, optional summary, optional trailing content. A [button] at its end does something of its
 * own; it's beside the part you tap for the row, not in it, so a remote's arrows get there too.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Item(
    icon: ImageVector?,
    title: String,
    summary: String?,
    trailing: (@Composable () -> Unit)? = null,
    selected: Boolean = false,
    container: Color = MaterialTheme.colorScheme.surfaceContainer,
    maxTitleLines: Int = 2,
    onLongClick: (() -> Unit)? = null,
    button: (@Composable () -> Unit)? = null,
    onClick: () -> Unit,
) {
    val background = if (selected) MaterialTheme.colorScheme.secondaryContainer else container
    val ink = if (selected) MaterialTheme.colorScheme.onSecondaryContainer else MaterialTheme.colorScheme.onSurface
    val height = if (summary == null) 56.dp else 64.dp
    val row = @Composable { modifier: Modifier ->
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = modifier
                .combinedClickable(onClick = onClick, onLongClick = onLongClick)
                .padding(start = 20.dp, end = if (trailing != null) 8.dp else 20.dp, top = 12.dp, bottom = 12.dp),
        ) {
            if (icon != null) {
                Icon(icon, null, Modifier.size(24.dp), tint = ink)
                Spacer(Modifier.width(20.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium, color = ink, maxLines = maxTitleLines, overflow = TextOverflow.Ellipsis)
                if (summary != null) Text(summary, style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            trailing?.invoke()
        }
    }
    if (button == null) row(rowModifier(background, height))
    else Row(Modifier.fillMaxWidth().background(background), verticalAlignment = Alignment.CenterVertically) {
        row(Modifier.weight(1f).heightIn(min = height).focusOutline())
        Box(Modifier.padding(horizontal = 12.dp).clip(RoundedCornerShape(24.dp)).focusOutline()) { button() }
    }
}

/** A row with an on/off switch; tapping anywhere on the row flips it. */
@Composable
fun SwitchItem(icon: ImageVector?, title: String, summary: String?, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        // One thing to a screen reader and to a remote: the row is the switch.
        modifier = rowModifier().toggleable(checked, role = Role.Switch, onValueChange = onChange).padding(horizontal = 20.dp, vertical = 14.dp),
    ) {
        if (icon != null) {
            Icon(icon, null, Modifier.size(24.dp))
            Spacer(Modifier.width(20.dp))
        }
        Column(Modifier.weight(1f).padding(end = 16.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            if (summary != null) Text(summary, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = null)
    }
}

/** A row holding a text field or other free-form content. */
@Composable
fun FieldItem(content: @Composable () -> Unit) {
    Box(rowModifier().padding(horizontal = 16.dp, vertical = 12.dp)) { content() }
}

/** A titled group, for pages with several kinds of thing. */
@Composable
fun Section(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        SectionTitle(title)
        Group(content = content)
    }
}

/** A small coloured heading above a group. */
@Composable
fun SectionTitle(title: String, modifier: Modifier = Modifier) {
    Text(title, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary,
        modifier = modifier.padding(start = 20.dp, top = 4.dp).semantics { heading() })
}

/**
 * The rounded, filled search box used in Logs and Settings.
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

/** A short explanation between groups. */
@Composable
fun Footnote(text: String, modifier: Modifier = Modifier) {
    Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = modifier.padding(horizontal = 20.dp))
}

/**
 * A row showing only the current choice; tapping it opens every option to pick from. Settings uses it for
 * anything with more than two choices, so pages stay short. detail adds a line under an option in the
 * list; enabled greys out options that can't be picked (detail can say why).
 */
@Composable
fun <T> PickItem(
    icon: ImageVector?,
    title: String,
    options: List<Pair<T, String>>,
    selected: T,
    detail: (T) -> String? = { null },
    enabled: (T) -> Boolean = { true },
    onPick: (T) -> Unit,
) {
    var open by remember { mutableStateOf(false) }
    Item(icon, title, options.firstOrNull { it.first == selected }?.second ?: "Choose") { open = true }
    if (open) AlertDialog(
        onDismissRequest = { open = false },
        title = { Text(title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                options.forEach { (value, label) ->
                    val can = enabled(value)
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                            .selectable(value == selected, enabled = can, role = Role.RadioButton) { onPick(value); open = false }.padding(vertical = 4.dp),
                    ) {
                        RadioButton(selected = value == selected, onClick = null, enabled = can, modifier = Modifier.padding(horizontal = 8.dp))
                        Column(Modifier.padding(vertical = 8.dp)) {
                            Text(label, style = MaterialTheme.typography.bodyLarge,
                                color = if (can) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant)
                            detail(value)?.let {
                                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { open = false }) { Text("Cancel") } },
    )
}

// ---- A column that never scrolls ------------------------------------------------------------

// ---- Fitting any screen ---------------------------------------------------------------------
//
// Foldables have a narrow outer screen and a wide inner one, and Lena runs on both (and on tablets).
// Big display elements shrink on small screens, pages of rows stop growing on wide ones, and the
// wall display's bar folds its extras into a menu when it's narrow.

/**
 * How much big display elements (her clock, the orb) are scaled for this screen: 1 on an ordinary
 * phone and anything larger, less on a narrow outer screen (down to 0.6). Based on the screen's
 * shorter side, so turning the device doesn't change it.
 */
@Composable
fun displayScale(): Float {
    val c = androidx.compose.ui.platform.LocalConfiguration.current
    return (minOf(c.screenWidthDp, c.screenHeightDp) / 400f).coerceIn(0.6f, 1f)
}

/** The widest a page of rows (Settings, Her memory) gets; on wider screens it's centred. */
val PAGE_MAX_WIDTH: Dp = 720.dp

/** Whether this screen is narrow, like a foldable's outer screen or a phone held upright (under 600dp across). */
@Composable
fun isNarrowScreen(): Boolean = androidx.compose.ui.platform.LocalConfiguration.current.screenWidthDp < 600

