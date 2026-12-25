package io.github.soullink9.lena

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONArray
import org.json.JSONObject

/**
 * Games on this display: somebody says "let's play a quiz", the Lena integration runs it (games.py) and says with every
 * sync what to show ([DisplaySync]), and the sheet shows it over any look and keeps listening ([AskActivity]).
 */
object Games {
    /** The game on this display, also for a moment after it's over; null when there's none. */
    val now = MutableStateFlow<Game?>(null)

    /** The one being played, not one that's over. */
    val on: Game? get() = now.value?.takeIf { it.on }

    /** Whether this device shows games: the sheet does, which a watch and a phone in the car don't have. */
    fun can(c: Context): Boolean = !Watch.isWatch(c) && !Car.talking

    /** Takes over what the integration says about it with a sync ([said] is null when there's no game). */
    fun update(said: JSONObject?) {
        now.value = said?.let(::read)
    }

    private fun read(from: JSONObject): Game = Game(
        id = from.optString("id"),
        title = from.optString("title"),
        question = from.optString("question"),
        where = from.optString("where"),
        turn = from.optString("turn"),
        scores = (from.optJSONArray("scores") ?: JSONArray()).let { all ->
            List(all.length()) { i -> all.getJSONObject(i).let { Game.Score(it.optString("name"), it.optInt("points")) } }
        },
        log = texts(from.optJSONArray("log")),
        patienceMs = Game.patience(from.optLong("patience"), PATIENCE_MS),
        helps = texts(from.optJSONArray("helps")),
        over = from.optBoolean("over"),
    )

    private fun texts(from: JSONArray?): List<String> = if (from == null) emptyList() else List(from.length(), from::optString)
}

/**
 * What the screen shows while a game is on: the question, large enough to read from the sofa, whose turn it is, the
 * score, and buttons for who would rather tap. [said] is what she said last, and [doing] what's going on now.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun GameScreen(
    game: Game, said: String, doing: String, busy: Boolean, onSay: (String) -> Unit, onTalk: () -> Unit, onStop: () -> Unit,
) {
    val colors = MaterialTheme.colorScheme
    BoxWithConstraints(Modifier.fillMaxSize().background(colors.surface).safeDrawingPadding().padding(horizontal = 24.dp, vertical = 16.dp)) {
        val roomy = maxWidth >= 600.dp && maxHeight >= 480.dp
        Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(game.title, style = MaterialTheme.typography.titleLarge, color = colors.primary, modifier = Modifier.weight(1f))
                Text(game.where, style = MaterialTheme.typography.titleMedium, color = colors.onSurfaceVariant)
            }
            Scores(game)
            // The middle gives way when there's little room (a phone on its side), and scrolls.
            Column(
                Modifier.weight(1f).widthIn(max = 900.dp).verticalScroll(rememberScrollState()).padding(vertical = 12.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(if (roomy) 20.dp else 10.dp, Alignment.CenterVertically),
            ) {
                if (game.turn.isNotBlank()) Surface(shape = RoundedCornerShape(50), color = colors.primaryContainer) {
                    Text(
                        "${game.turn}’s turn", style = MaterialTheme.typography.titleLarge, color = colors.onPrimaryContainer,
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp),
                    )
                }
                val asked = if (game.over) "That’s the game!" else game.shown
                Text(
                    asked,
                    style = when {
                        !roomy -> MaterialTheme.typography.headlineSmall
                        asked.length > 70 -> MaterialTheme.typography.displaySmall
                        else -> MaterialTheme.typography.displayMedium // read from the sofa
                    },
                    color = colors.onSurface, textAlign = TextAlign.Center,
                )
                if (said.isNotBlank()) Text(
                    said, style = if (roomy) MaterialTheme.typography.titleLarge else MaterialTheme.typography.bodyLarge,
                    color = colors.onSurfaceVariant, textAlign = TextAlign.Center,
                )
                if (game.log.isNotEmpty()) FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally),
                ) {
                    game.log.forEach { Text(it, style = MaterialTheme.typography.bodyLarge, color = colors.onSurfaceVariant) }
                }
            }
            Text(
                doing, style = MaterialTheme.typography.titleMedium, color = colors.primary, textAlign = TextAlign.Center,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
            Spacer(Modifier.size(12.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterHorizontally),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                if (game.on) game.helps.forEach { FilledTonalButton(onClick = { onSay(it) }, enabled = !busy) { Text(it) } }
                if (game.on) Button(onClick = onTalk, enabled = !busy) {
                    Icon(Icons.Rounded.Mic, null, Modifier.size(20.dp))
                    Text("Talk", Modifier.padding(start = 8.dp))
                }
                OutlinedButton(onClick = onStop) {
                    if (game.on) Icon(Icons.Rounded.Stop, null, Modifier.size(20.dp))
                    Text(if (game.on) "Stop" else "Close", Modifier.padding(start = if (game.on) 8.dp else 0.dp))
                }
            }
        }
    }
}

/** Everyone's points in a row, whoever's ahead standing out. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Scores(game: Game) {
    val colors = MaterialTheme.colorScheme
    if (game.scores.isEmpty()) return
    FlowRow(
        Modifier.fillMaxWidth().padding(top = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        game.scores.forEach { score ->
            val ahead = score.points == game.best
            Surface(shape = RoundedCornerShape(16.dp), color = if (ahead) colors.tertiaryContainer else colors.surfaceContainerHigh) {
                Row(
                    Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    val ink = if (ahead) colors.onTertiaryContainer else colors.onSurface
                    Text(score.name, style = MaterialTheme.typography.titleMedium, color = ink)
                    Text("${score.points}", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, color = ink)
                }
            }
        }
    }
}
