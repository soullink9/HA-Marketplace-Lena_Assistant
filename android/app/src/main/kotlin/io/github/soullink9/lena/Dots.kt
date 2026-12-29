package io.github.soullink9.lena

import kotlin.math.min

/**
 * How fine a TV really is. A TV box draws its apps at 1080p, also on a 4K or an 8K TV, and Android makes that picture
 * bigger. Only a surface of its own can have every dot of the TV, which is how a 4K film gets them. The parts of Lena
 * where it shows are drawn onto one: her 3D figure ([FigurePage]) and the screen saver ([Finest]).
 */
object Dots {
    /**
     * How many of the screen's own dots go across one of the pixels that apps are drawn with: for a [tv] or not with
     * [wide] by [high] dots that draws its apps at [drawnWide] by [drawnHigh]. Only a TV counts. Some phones draw
     * everything smaller than their screen as well, on purpose, to save power.
     */
    fun finer(tv: Boolean, wide: Int, high: Int, drawnWide: Int, drawnHigh: Int): Int =
        if (!tv || drawnWide <= 0 || drawnHigh <= 0) 1 else min(wide / drawnWide, high / drawnHigh).coerceAtLeast(1)

    /**
     * As much of [finer] as there's room for, for something as big as the whole screen. Android keeps three pictures of
     * a surface, at 4 bytes a dot, and they get an eighth of the [memory] at most: 4K needs 0.8 GB, 8K about 3.2.
     */
    fun fits(finer: Int, drawnWide: Int, drawnHigh: Int, memory: Long): Int =
        (finer downTo 2).firstOrNull { 3L * 4 * drawnWide * it * drawnHigh * it <= memory / 8 } ?: 1
}
