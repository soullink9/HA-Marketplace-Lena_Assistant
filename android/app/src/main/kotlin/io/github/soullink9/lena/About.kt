package io.github.soullink9.lena

/**
 * What Settings → About shows beyond the version: where the privacy policy and the source code are, and the
 * licenses of what the app includes. THIRD_PARTY_NOTICES.md has the same list in full; change them together.
 */
object About {
    const val SOURCE_CODE = "https://github.com/${UpdateSource.GitHub.REPO}"
    const val PRIVACY_POLICY = "$SOURCE_CODE/blob/main/docs/app/Privacy-Policy.md"

    /** One thing with a license: its terms are a file in the app ([file], in assets) or on a web page ([page]). */
    class Part(val name: String, val license: String, val file: String? = null, val page: String = "")

    private const val FILES = "wakeword/licenses"
    private const val APACHE = "https://www.apache.org/licenses/LICENSE-2.0"

    val PARTS = listOf(
        Part("Lena", "GNU General Public License v3.0", page = "$SOURCE_CODE/blob/main/LICENSE"),
        Part("Android Jetpack libraries and Material Icons", "Google · Apache 2.0", page = APACHE),
        Part("LiteRT", "Google · Apache 2.0", page = APACHE),
        Part("Kotlin and kotlinx.coroutines", "JetBrains · Apache 2.0", page = APACHE),
        Part("Hey Lena and Lena wake words", "TaterTotterson · MIT", "$FILES/hey_lena-LICENSE.txt"),
        Part("What Hey Lena (new) and Lena (new) learned from", "People's Speech, AMI, LibriSpeech, VoxConverse, MUSAN and others · CC BY 4.0",
            page = "$SOURCE_CODE/blob/main/THIRD_PARTY_NOTICES.md"),
        Part("Okay Nabu and Stop wake words", "Kevin Ahrendt, microWakeWord · Apache 2.0", "$FILES/microWakeWord-LICENSE.txt"),
        Part("Other microWakeWord wake words and voice detection", "Open Home Foundation · Apache 2.0", "$FILES/vad-LICENSE.txt"),
        Part("Notice for the Open Home Foundation's models", "Goes with the license above", "$FILES/vad-NOTICE.txt"),
        Part("Hey Jarvis wake word", "David Scripka, openWakeWord · CC BY-NC-SA 4.0, non-commercial",
            page = "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
        Part("Audio front end", "TensorFlow Lite Micro · Apache 2.0", "$FILES/tflite-micro-LICENSE.txt"),
        Part("KISS FFT", "Mark Borgerding · BSD", "$FILES/kissfft-LICENSE.txt"),
        Part("three.js", "three.js authors · MIT", "figure/engine/three-LICENSE.txt"),
    )
}
