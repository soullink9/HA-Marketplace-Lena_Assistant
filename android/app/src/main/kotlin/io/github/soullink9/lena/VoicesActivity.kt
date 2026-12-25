@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.RecordVoiceOver
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Whose voices Lena knows, from the integration (GET /api/lena/voices). */
data class KnownVoices(val on: Boolean, val people: List<Person>, val me: String?) {
    /** Someone in the household, whether she knows their voice, and from which model ([SpeakerModel.NAME]). */
    data class Person(val name: String, val known: Boolean, val model: String) {
        /** Taught before an update that hears voices in a new way: this app can't compare it. */
        val outdated get() = known && model.isNotEmpty() && model != SpeakerModel.NAME
    }
}

/**
 * Who's talking: the people whose voices Lena knows. Each person teaches her their own, by reading a few
 * sentences here, and can have it forgotten. The recordings stay on this device and are dropped as soon as
 * they've been turned into voiceprints ([SpeakerModel]); Home Assistant keeps those (speaker.py).
 */
class VoicesActivity : ComponentActivity() {

    private companion object {
        /** Read out to teach her a voice: everyday sentences with plenty of different sounds. No wake word in
         * them, so no other display answers. The last ones are said with feeling, since hardly anyone talks to her in
         * the voice they read aloud with. */
        val SENTENCES = listOf(
            Sentence("The kitchen lights are far too bright for this time of night."),
            Sentence("Could you play something quiet while I'm making dinner?"),
            Sentence("Remind me to call the dentist tomorrow morning at nine."),
            Sentence("I think I left my keys somewhere near the front door again."),
            Sentence("No way, that's the best news I've heard all week!", "Now as if you just heard something wonderful:"),
            Sentence("Who left the back door open again? It's freezing in here!", "And as if you're a little annoyed:"),
        )

        /** Less speech than this in a sentence and she asks for it again. */
        const val ENOUGH_SECONDS = 1.5f
    }

    /** One to read out, and [how] to say it when that isn't simply as you'd read it. */
    private class Sentence(val text: String, val how: String? = null)

    // Dark on a TV (Tv.darkOnTv).
    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(newBase)
        Tv.darkOnTv(this, newBase)
    }

    private var house: HomeAssistant? = null

    /** Records one sentence, ending by itself once it's quiet, as she listens to a question. */
    private class SentenceEar : RecordingEar() {
        var sound = ByteArray(0)
            private set

        override suspend fun transcribe(pcm: ByteArray): String {
            sound = pcm
            return ""
        }
    }

    /** Every touch or key: someone's using the wall display, so its screensaver waits (see [WallDisplay]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        WallDisplay.touched()
    }

    /** The voices are kept in Home Assistant: without it there's nothing to show. */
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

    /** Whether she goes by the voice on this very device, and how that went last time. */
    private fun here(): String {
        val device = Tv.thisDevice(this)
        return when {
            !DashboardActivity.isWallDisplay(this) -> "On $device she goes by who's signed in, not by the voice: it counts as " +
                "someone's own. She goes by the voice on TVs and on tablets where Lena is the home app."
            !PhoneEar.givesSound(this) && Ears.own(this) -> "On $device she can't go by the voice: what you say into the remote goes " +
                "through the TV's own speech recognition, which keeps the sound to itself. With a microphone plugged into the TV box she can."
            else -> VoiceId.lastTime?.let { "The last time someone talked to her on $device, ${it.removeSuffix(".")}." }
                ?: "Nobody has talked to her on $device since Lena started. Ask her something and look here again."
        }
    }

    private fun toast(text: String) = Toast.makeText(this, text, Toast.LENGTH_LONG).show()

    /** What went wrong, in words: the integration's own when it gave a reason. */
    private fun problem(e: Throwable): String = when {
        e is HaAuthException -> e.explained("Home Assistant turned down the token. Check it in settings.")
        e is HaHttpException && e.code == 400 && e.detail != null -> e.detail
        e is HaHttpException && e.code == 404 -> "The Lena integration in Home Assistant is too old for this. Update it first."
        else -> "Couldn't reach Lena in Home Assistant. Try again in a moment."
    }

    @Composable
    private fun Screen() {
        val scope = rememberCoroutineScope()
        var voices by remember { mutableStateOf<KnownVoices?>(null) }
        var error by remember { mutableStateOf<String?>(null) }
        var refresh by remember { mutableIntStateOf(0) }
        var teaching by remember { mutableStateOf<String?>(null) }
        var agreed by remember { mutableStateOf(false) }
        var forgetting by remember { mutableStateOf<String?>(null) }

        LaunchedEffect(refresh) {
            runCatching { house!!.knownVoices() }
                .onSuccess { voices = it; error = null }
                .onFailure { if (it is CancellationException) throw it else error = problem(it) }
        }
        val microphone = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            agreed = granted
            if (!granted) {
                teaching = null
                toast("Lena needs the microphone to learn a voice.")
            }
        }

        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text("Who's talking", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    navigationIcon = {
                        IconButton(onClick = { finish() }) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            Column(
                Modifier.padding(padding).fillMaxSize().wrapContentWidth().widthIn(max = PAGE_MAX_WIDTH).fillMaxWidth()
                    .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(top = 8.dp, bottom = 24.dp)
                    .navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                val now = voices
                when {
                    error != null -> Footnote(error!!)
                    now == null -> Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
                    !now.on -> Footnote("Off. To let Lena tell people apart by their voice, turn it on in Home Assistant: " +
                        "Settings → Devices and services → Lena → Configure → Privacy and memory.")
                    else -> {
                        Footnote("Lena knows who's talking on the displays you share once they've taught her their voice. " +
                            "She's the same with everyone; she just knows it's you.")
                        Group {
                            now.people.sortedByDescending { it.name == now.me }.forEach { person ->
                                Item(
                                    Icons.Outlined.RecordVoiceOver,
                                    person.name,
                                    when {
                                        person.outdated -> "Teach her this voice again: since the update she hears voices in a better way"
                                        person.known -> "She knows this voice. Tap to teach it again"
                                        else -> "Tap to teach her this voice"
                                    },
                                    trailing = if (!person.known) null else {
                                        { IconButton(onClick = { forgetting = person.name }) { Icon(Icons.Outlined.Delete, "Forget ${person.name}'s voice") } }
                                    },
                                ) { agreed = false; teaching = person.name }
                            }
                        }
                        Footnote("She gets to know a voice better the more someone talks to her. She can be wrong, and a few words like \"lights off\" are often too short to tell. So a voice " +
                            "never unlocks or opens anything.")
                        Footnote(here())
                    }
                }
            }
        }

        teaching?.let { name ->
            if (!agreed) AlertDialog(
                onDismissRequest = { teaching = null },
                title = { Text("Teach her $name's voice?") },
                text = {
                    Text("Only $name should do this, and only if they want to (for a child, with a parent). It takes about a " +
                        "minute: read ${SENTENCES.size} sentences somewhere quiet.\n\nThe recordings stay on ${Tv.thisDevice(this)} " +
                        "and are deleted right away. Your Home Assistant keeps numbers that describe the voice, until you " +
                        "forget it here, and adds to them when it's clearly $name talking to her. Nothing goes to the internet.")
                },
                confirmButton = {
                    TextButton(onClick = {
                        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) agreed = true
                        else microphone.launch(Manifest.permission.RECORD_AUDIO)
                    }) { Text("I'm $name, start") }
                },
                dismissButton = { TextButton(onClick = { teaching = null }) { Text("Cancel") } },
            ) else Teach(name) { taught ->
                teaching = null
                if (taught != null) voices = taught
            }
        }

        forgetting?.let { name ->
            AlertDialog(
                onDismissRequest = { forgetting = null },
                title = { Text("Forget $name's voice?") },
                text = { Text("She won't know it's $name by their voice any more. What she remembers about them stays.") },
                confirmButton = {
                    TextButton(
                        colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error),
                        onClick = {
                            forgetting = null
                            scope.launch {
                                runCatching { house!!.forgetVoice(name) }.onSuccess { voices = it }.onFailure { toast(problem(it)) }
                            }
                        },
                    ) { Text("Forget") }
                },
                dismissButton = { TextButton(onClick = { forgetting = null }) { Text("Cancel") } },
            )
        }
    }

    /**
     * Reading the sentences, one after the other: each is recorded until it's quiet and turned into a voiceprint
     * here; one that was too short or missed is asked for again. At the end they go to the integration together.
     * [done] gets whose voices she knows now, or null when it was cancelled.
     */
    @Composable
    private fun Teach(name: String, done: (KnownVoices?) -> Unit) {
        var sentence by remember { mutableIntStateOf(0) }
        var level by remember { mutableFloatStateOf(0f) }
        var note by remember { mutableStateOf("") }
        var attempt by remember { mutableIntStateOf(0) }
        var failed by remember { mutableStateOf(false) }

        LaunchedEffect(attempt) {
            failed = false
            sentence = 0
            val prints = mutableListOf<Voiceprint>()
            val ear = SentenceEar()
            try {
                var missed = 0
                while (prints.size < SENTENCES.size) {
                    sentence = prints.size
                    ear.listen(onPartial = {}, onLevel = { level = it })
                    level = 0f
                    val print = withContext(Dispatchers.Default) { SpeakerModel.of(this@VoicesActivity, samples(ear.sound)) }
                    if (print == null || print.seconds < ENOUGH_SECONDS) {
                        note = "I didn't quite catch that. Read it once more, a little louder."
                        if (++missed >= 4) {
                            note = "I can't hear you well enough here. Try somewhere quieter, or closer to ${Tv.thisDevice(this@VoicesActivity)}."
                            failed = true
                            return@LaunchedEffect
                        }
                        continue
                    }
                    note = ""
                    missed = 0
                    prints += print
                }
                sentence = SENTENCES.size
                val known = house!!.learnVoice(name, prints)
                toast("Lena knows $name's voice now.")
                done(known)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Logs.w("Who's talking", "Couldn't learn a voice", e)
                note = problem(e)
                failed = true
            }
        }

        AlertDialog(
            onDismissRequest = {}, // a stray tap doesn't lose the sentences already read
            title = { Text(if (sentence < SENTENCES.size) "Read this out (${sentence + 1} of ${SENTENCES.size})" else "Learning $name's voice…") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    if (sentence < SENTENCES.size) {
                        SENTENCES[sentence].how?.let { Text(it, style = MaterialTheme.typography.bodyLarge) }
                        Text(SENTENCES[sentence].text, style = MaterialTheme.typography.titleLarge)
                        Text("Any language is fine: say something of your own that's about as long.", style = MaterialTheme.typography.bodyMedium)
                        if (!failed) LinearProgressIndicator(progress = { level }, modifier = Modifier.fillMaxWidth())
                    } else if (!failed) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if (note.isNotEmpty()) Text(note, color = MaterialTheme.colorScheme.primary)
                }
            },
            confirmButton = { if (failed) TextButton(onClick = { note = ""; attempt++ }) { Text("Start again") } },
            dismissButton = { TextButton(onClick = { done(null) }) { Text("Cancel") } },
        )
    }

    /** 16-bit little-endian sound as samples. */
    private fun samples(pcm: ByteArray) = ShortArray(pcm.size / 2) {
        ((pcm[2 * it].toInt() and 0xff) or (pcm[2 * it + 1].toInt() shl 8)).toShort()
    }
}
