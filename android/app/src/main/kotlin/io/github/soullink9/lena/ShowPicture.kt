package io.github.soullink9.lena

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** The size of a picture, in pixels. */
data class PictureSize(val width: Int, val height: Int) {
    val long: Int get() = max(width, height)
    val short: Int get() = min(width, height)

    /** Whether it has the same shape as [other], give or take the odd pixel cameras round to. */
    fun sameShape(other: PictureSize): Boolean =
        abs(long.toFloat() / short - other.long.toFloat() / other.short) < 0.03f
}

/**
 * What a picture someone shows her should be like ([ShowCamera]): how large, and which way up. Plain Kotlin, so
 * tests/app/camera_check can check it away from Android.
 */
object ShowPicture {
    /** The long side of the picture she gets: enough to read a letter held up to the camera, and quick to send. */
    const val LONG_SIDE = 1600

    /** The largest preview: more is lost on the screen, and slow devices stutter. */
    private val PREVIEW = PictureSize(1920, 1080)

    /**
     * Which of the camera's picture [sizes] to take: the smallest that's at least [LONG_SIDE] long and has the
     * shape of the camera's largest (the others cut off its sides), else the largest. Null without any.
     */
    fun taken(sizes: List<PictureSize>): PictureSize? {
        val largest = sizes.maxByOrNull { it.width.toLong() * it.height } ?: return null
        return sizes.filter { it.long >= LONG_SIDE && it.sameShape(largest) }.minByOrNull { it.long } ?: largest
    }

    /**
     * Which of the camera's preview [sizes] to show: the largest up to [PREVIEW] with the shape of the picture
     * that'll be [taken], so what's on the screen is what she gets. Without one, the largest that isn't too large.
     */
    fun shown(sizes: List<PictureSize>, taken: PictureSize): PictureSize? {
        val fitting = sizes.filter { it.long <= PREVIEW.long && it.short <= PREVIEW.short }
        return fitting.filter { it.sameShape(taken) }.maxByOrNull { it.long }
            ?: fitting.maxByOrNull { it.width.toLong() * it.height }
            ?: sizes.minByOrNull { it.long }
    }

    /** The largest picture in a call: good on a tablet across the room, and a tenth of a weak Wi-Fi's worth of data. */
    private val FILMED = PictureSize(960, 544)

    /**
     * Which of the camera's video [sizes] to send in a call: the largest up to [FILMED] whose sides video encoders take
     * as they are (multiples of 16), or the smallest there is. Null without any.
     */
    fun filmed(sizes: List<PictureSize>): PictureSize? = sizes.filter { it.width % 16 == 0 && it.height % 16 == 0 }.let { even ->
        even.filter { it.long <= FILMED.long && it.short <= FILMED.short }.maxByOrNull { it.width * it.height }
            ?: even.minByOrNull { it.width * it.height }
    }

    /**
     * How many degrees clockwise to turn a picture so it's upright: [sensor] is how the camera sits in the device
     * (its SENSOR_ORIENTATION), [device] how far the device is turned clockwise from its usual way up, and
     * [front] whether the camera faces the same way as the screen. llama-server looks at the pixels as they are, so
     * the picture itself is turned; a note in the file saying which way is up would be missed.
     */
    fun turn(sensor: Int, device: Int, front: Boolean): Int = (sensor + (if (front) -device else device) + 720) % 360

    /**
     * How far the device is turned, to the nearest quarter, from the angle its [sensor] says; the last one ([before])
     * while it lies flat, when there's no telling ([sensor] is negative).
     */
    fun quarter(sensor: Int, before: Int): Int = if (sensor < 0) before else (sensor + 45) / 90 * 90 % 360

    /** By how much to shrink a picture of [size] so it's [LONG_SIDE] at most: 1 when it already is. */
    fun scale(size: PictureSize): Float = min(1f, LONG_SIDE.toFloat() / size.long)
}
