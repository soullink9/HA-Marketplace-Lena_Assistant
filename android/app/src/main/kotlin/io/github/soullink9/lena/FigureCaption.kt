package io.github.soullink9.lena

import android.app.Activity
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.ViewGroup
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/** What's written at the bottom of the home screen while her 3D figure goes through everything she can do, and Stop ([onStop]). */
class FigureCaption(private val onStop: () -> Unit) {
    private var bar: LinearLayout? = null
    private var words: TextView? = null
    private var said = "Getting her ready…"

    /** Puts it on [screen], unless it's there. */
    fun show(screen: Activity) {
        if (bar?.context === screen) return
        remove()
        val dp = screen.resources.displayMetrics.density
        val text = TextView(screen).apply {
            text = said
            textSize = 18f
            setTextColor(Color.WHITE)
        }
        val stop = Button(screen, null, android.R.attr.borderlessButtonStyle).apply {
            this.text = "Stop"
            setTextColor(Color.WHITE)
            setOnClickListener { onStop() }
        }
        words = text
        bar = LinearLayout(screen).apply {
            gravity = Gravity.CENTER_VERTICAL
            background = GradientDrawable().apply {
                cornerRadius = 28 * dp
                setColor(Color.argb(217, 20, 22, 28))
            }
            setPadding((24 * dp).toInt(), (4 * dp).toInt(), (8 * dp).toInt(), (4 * dp).toInt())
            addView(text)
            addView(stop)
        }
        screen.addContentView(bar, FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply {
            bottomMargin = (56 * dp).toInt()
        })
        if (Tv.isTv(screen)) stop.requestFocus() // OK on the remote stops it
    }

    /** Over her again, after her layer was added. */
    fun toFront() {
        bar?.bringToFront()
    }

    fun say(what: String) {
        said = what
        words?.text = what
    }

    /** Takes it away, after [ms]. */
    fun close(ms: Long) {
        bar?.postDelayed({ remove() }, ms)
    }

    private fun remove() {
        bar?.let { (it.parent as? ViewGroup)?.removeView(it) }
        bar = null
        words = null
    }
}
