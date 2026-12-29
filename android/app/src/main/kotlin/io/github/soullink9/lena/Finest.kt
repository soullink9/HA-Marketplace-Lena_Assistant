package io.github.soullink9.lena

import android.annotation.SuppressLint
import android.app.ActivityManager
import android.content.Context
import android.graphics.Canvas
import android.graphics.Matrix
import android.hardware.display.DisplayManager
import android.util.DisplayMetrics
import android.view.Display
import android.view.MotionEvent
import android.view.Surface
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.ViewTreeObserver
import android.widget.FrameLayout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCompositionContext
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density
import androidx.compose.ui.viewinterop.AndroidView

/** The screen this device draws on, and how fine it really is ([Dots]). */
object ScreenDots {
    fun display(c: Context): Display? = c.getSystemService(DisplayManager::class.java)?.getDisplay(Display.DEFAULT_DISPLAY)

    @Suppress("DEPRECATION") // what replaced it leaves out the pixels per inch
    fun metrics(screen: Display) = DisplayMetrics().also(screen::getRealMetrics)

    /** [Dots.finer] of this device. */
    fun finer(c: Context): Int {
        val screen = display(c) ?: return 1
        val now = metrics(screen)
        return Dots.finer(Tv.isTv(c), screen.mode.physicalWidth, screen.mode.physicalHeight, now.widthPixels, now.heightPixels)
    }

    /** The same for something as big as the whole screen: as fine as this device has memory for ([Dots.fits]). */
    fun wholeScreen(c: Context): Int {
        val now = metrics(display(c) ?: return 1)
        val memory = ActivityManager.MemoryInfo().also { c.getSystemService(ActivityManager::class.java)?.getMemoryInfo(it) }.totalMem
        return Dots.fits(finer(c), now.widthPixels, now.heightPixels, memory)
    }
}

/** How many times as finely as the window this part of the screen is drawn ([Finest]): its pixels are that much smaller. */
val LocalFiner = staticCompositionLocalOf { 1 }

/** Draws [content], which fills the screen, with every dot the screen has. On most devices that's how it's drawn anyway. */
@Composable
fun Finest(content: @Composable () -> Unit) {
    val context = LocalContext.current
    val finer = remember { ScreenDots.wholeScreen(context) }
    if (finer == 1) return content()
    val inside by rememberUpdatedState(content)
    val parent = rememberCompositionContext()
    AndroidView(
        factory = { c ->
            FinestView(c, finer, ComposeView(c).apply {
                setParentCompositionContext(parent)
                setContent {
                    val now = LocalDensity.current
                    CompositionLocalProvider(LocalFiner provides finer, LocalDensity provides Density(now.density * finer, now.fontScale)) { inside() }
                }
            })
        },
        modifier = Modifier.fillMaxSize(),
    )
}

/** Lays [content] out [finer] times as big as itself, and draws it onto a surface that Android then fits to it. */
@SuppressLint("ViewConstructor") // only the code makes one
private class FinestView(context: Context, private val finer: Int, content: View) : FrameLayout(context), SurfaceHolder.Callback, ViewTreeObserver.OnPreDrawListener {
    private val pane = SurfaceView(context)
    private val inside = Inside(context, content)
    private var surface: Surface? = null
    private var changed = true

    init {
        pane.holder.addCallback(this)
        addView(pane, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        addView(inside)
    }

    /** What's drawn; it tells when something in it changes. */
    private inner class Inside(context: Context, content: View) : FrameLayout(context) {
        init {
            addView(content, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        }

        override fun onDescendantInvalidated(child: View, target: View) {
            changed = true
            super.onDescendantInvalidated(child, target)
        }
    }

    override fun onMeasure(widthMeasureSpec: Int, heightMeasureSpec: Int) {
        super.onMeasure(widthMeasureSpec, heightMeasureSpec)
        inside.measure(
            MeasureSpec.makeMeasureSpec(measuredWidth * finer, MeasureSpec.EXACTLY),
            MeasureSpec.makeMeasureSpec(measuredHeight * finer, MeasureSpec.EXACTLY),
        )
    }

    override fun onLayout(changed: Boolean, left: Int, top: Int, right: Int, bottom: Int) {
        pane.layout(0, 0, right - left, bottom - top)
        inside.layout(0, 0, (right - left) * finer, (bottom - top) * finer)
        if (changed && right > left && bottom > top) pane.holder.setFixedSize((right - left) * finer, (bottom - top) * finer)
        this.changed = true
    }

    /** What's inside is on the surface, never in the window. */
    override fun drawChild(canvas: Canvas, child: View, drawingTime: Long): Boolean =
        if (child === inside) false else super.drawChild(canvas, child, drawingTime)

    override fun onPreDraw(): Boolean {
        val on = surface?.takeIf { changed && it.isValid } ?: return true
        changed = false
        val canvas = on.lockHardwareCanvas()
        try {
            super.drawChild(canvas, inside, drawingTime)
        } finally {
            on.unlockCanvasAndPost(canvas)
        }
        return true
    }

    /** A touch lands where it's seen. */
    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        val there = MotionEvent.obtain(event)
        there.transform(Matrix().apply { setScale(finer.toFloat(), finer.toFloat()) })
        return inside.dispatchTouchEvent(there).also { there.recycle() }
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        viewTreeObserver.addOnPreDrawListener(this)
    }

    override fun onDetachedFromWindow() {
        viewTreeObserver.removeOnPreDrawListener(this)
        super.onDetachedFromWindow()
    }

    override fun surfaceCreated(holder: SurfaceHolder) = Unit

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) {
        surface = holder.surface
        changed = true
        invalidate()
    }

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        surface = null
    }
}
