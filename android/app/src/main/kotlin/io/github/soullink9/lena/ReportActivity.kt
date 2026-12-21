@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.soullink9.lena

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/**
 * Report this reply: what was asked and what she said, to look over and cut before any of it leaves the
 * device, since GitHub's issues are public. Continue opens GitHub's form with it ([Report]).
 */
class ReportActivity : ComponentActivity() {
    companion object {
        private const val QUESTION = "question"
        private const val REPLY = "reply"

        /** Opens the report for one reply. */
        fun intent(c: Context, question: String, reply: String): Intent =
            Intent(c, ReportActivity::class.java).putExtra(QUESTION, question).putExtra(REPLY, reply)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }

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

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WallDisplay.watch(this)
        enableEdgeToEdge()
        setContent { LenaTheme { Screen() } }
    }

    /** Both texts, a word on who will see them, and on to GitHub. */
    @Composable
    private fun Screen() {
        var question by rememberSaveable { mutableStateOf(intent.getStringExtra(QUESTION).orEmpty()) }
        var reply by rememberSaveable { mutableStateOf(intent.getStringExtra(REPLY).orEmpty()) }
        var noBrowser by rememberSaveable { mutableStateOf(false) }
        Scaffold(
            containerColor = MaterialTheme.colorScheme.surface,
            topBar = {
                CenterAlignedTopAppBar(
                    title = { Text("Report this reply") },
                    navigationIcon = { IconButton(onClick = { finish() }) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") } },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                )
            },
        ) { padding ->
            Column(
                Modifier.padding(padding).fillMaxSize().wrapContentWidth().widthIn(max = PAGE_MAX_WIDTH).fillMaxWidth().imePadding()
                    .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(top = 8.dp, bottom = 24.dp).navigationBarsPadding(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Footnote("Reports are public: anyone can read them on GitHub. Take out names, addresses and anything else private first.")
                OutlinedTextField(question, { question = it }, label = { Text("You asked") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(reply, { reply = it }, label = { Text("Lena said") }, minLines = 3, modifier = Modifier.fillMaxWidth())
                Footnote(
                    if (noBrowser) "There's no browser here. Report it on another device, at:\n${Report.FORM}"
                    else "Continue opens GitHub with this filled in. You say there what's wrong with it, and it's posted when you submit it. You need a GitHub account."
                )
                Button(onClick = { noBrowser = !open(question, reply) }, enabled = reply.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                    Text("Continue to GitHub")
                }
            }
        }
    }

    /** Opens GitHub's form; false when nothing here can (a TV has no browser). */
    private fun open(question: String, reply: String): Boolean {
        val form = Uri.parse(Report.address(question, reply, "Lena ${Updates.installed(this)}, Android ${android.os.Build.VERSION.RELEASE}"))
        return try {
            startActivity(Intent(Intent.ACTION_VIEW, form).addCategory(Intent.CATEGORY_BROWSABLE))
            finish()
            true
        } catch (_: ActivityNotFoundException) {
            false
        }
    }
}
