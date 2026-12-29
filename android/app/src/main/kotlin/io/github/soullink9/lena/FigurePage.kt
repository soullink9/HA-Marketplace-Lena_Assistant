package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.PorterDuff
import android.view.Surface
import android.view.SurfaceControl
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.ViewGroup
import android.webkit.WebView
import android.widget.FrameLayout

/**
 * The see-through page Lena's 3D figure is drawn on, in a layer over the screen ([FigureShow]).
 *
 * On a TV that's finer than its apps ([Dots]) she'd have too few dots for a face, at an inch tall. So there the page is
 * laid out [finer] times as big, and drawn onto a surface ([Pane]) instead of into the window: Android fits it to where she
 * is, and none of its dots is lost.
 */
@SuppressLint("ViewConstructor") // only the code makes one
class FigurePage(app: Context, private val finer: Int) : WebView(app) {
    private var pane: Pane? = null

    init {
        setBackgroundColor(Color.TRANSPARENT)
        alpha = 0f
        isFocusable = false
        layoutParams = FrameLayout.LayoutParams(1, 1) // put() gives it its size
    }

    /** Puts it on [layer], unless it's on one. */
    fun enter(layer: ViewGroup) {
        if (parent != null) return
        layer.addView(this)
        if (finer > 1) pane = Pane(layer.context).also(layer::addView)
    }

    /** Takes it off the layer it's on. */
    fun leave() {
        pane?.let { (it.parent as? ViewGroup)?.removeView(it) }
        pane = null
        (parent as? ViewGroup)?.removeView(this)
    }

    /** Makes it [side] of the window's pixels wide and tall, [x] from the left and [y] from the top. */
    fun put(side: Int, x: Float, y: Float) {
        if (layoutParams?.width != side * finer) post { layoutParams = FrameLayout.LayoutParams(side * finer, side * finer) }
        val seen = pane?.also { it.size(side) } ?: this
        seen.translationX = x
        seen.translationY = y
    }

    /** Fades it in or out. */
    fun show(shows: Boolean, ms: Long) {
        animate().alpha(if (shows) 1f else 0f).setDuration(ms).setUpdateListener { pane?.fade() }
    }

    override fun draw(canvas: Canvas) {
        if (finer == 1) super.draw(canvas) else pane?.draw { super.draw(it) }
    }

    /** Where she's seen on a TV with more dots than its apps: over the window, and as fine as the TV is. */
    private inner class Pane(context: Context) : SurfaceView(context), SurfaceHolder.Callback {
        private var surface: Surface? = null

        init {
            setZOrderOnTop(true)
            holder.setFormat(PixelFormat.TRANSLUCENT)
            holder.addCallback(this)
            layoutParams = FrameLayout.LayoutParams(1, 1)
        }

        fun size(side: Int) {
            if (layoutParams.width == side) return
            holder.setFixedSize(side * finer, side * finer)
            post { layoutParams = FrameLayout.LayoutParams(side, side) }
        }

        /** As see-through as the page. A view's own alpha does nothing to its surface on Android 11. */
        fun fade() {
            if (surface != null) SurfaceControl.Transaction().setAlpha(surfaceControl, this@FigurePage.alpha).apply()
        }

        /** Has [page] draw one picture. The page asks for each by itself, as it does in a window. */
        fun draw(page: (Canvas) -> Unit) {
            val on = surface?.takeIf { it.isValid } ?: return
            val canvas = on.lockHardwareCanvas()
            try {
                canvas.drawColor(Color.TRANSPARENT, PorterDuff.Mode.CLEAR)
                page(canvas)
            } finally {
                on.unlockCanvasAndPost(canvas)
            }
        }

        override fun surfaceCreated(holder: SurfaceHolder) = Unit

        override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
            surface = holder.surface
            fade()
            this@FigurePage.invalidate()
        }

        override fun surfaceDestroyed(holder: SurfaceHolder) {
            surface = null
        }
    }
}
