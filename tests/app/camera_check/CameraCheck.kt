// Checks camera mode's choices away from Android: which cameras and sensors it finds in Home Assistant's
// entities (CameraFinder.kt, on UniFi Protect's names) and what it shows from moment to moment
// (CameraDirector.kt), and how its grid fills the screen (CameraGrid). Run by run.sh next to this file.
import io.github.soullink9.lena.CameraDirector
import io.github.soullink9.lena.CameraFinder
import io.github.soullink9.lena.CameraGrid
import io.github.soullink9.lena.CameraView
import io.github.soullink9.lena.HaEntity
import io.github.soullink9.lena.MotionKind
import io.github.soullink9.lena.PictureSize
import io.github.soullink9.lena.PictureStream
import io.github.soullink9.lena.ShowPicture

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

fun main() {
    // ---- Finding cameras: UniFi Protect's entities for a doorbell and a camera, and a plain camera. ----
    val entities = listOf(
        HaEntity("camera.front_door_high_resolution_channel", "d1", name = "Front door High resolution channel"),
        HaEntity("camera.front_door_low_resolution_channel", "d1", name = "Front door Low resolution channel"),
        HaEntity("camera.front_door_package_camera", "d1", name = "Front door Package camera"),
        HaEntity("binary_sensor.front_door_motion", "d1", "motion"),
        HaEntity("binary_sensor.front_door_person_detected", "d1", "occupancy"),
        HaEntity("event.front_door_doorbell", "d1", eventTypes = listOf("ring")),
        HaEntity("camera.yellow_shed_high_resolution_channel", "d2", name = "Yellow shed High resolution channel"),
        HaEntity("camera.yellow_shed_medium_resolution_channel", "d2", name = "Yellow shed Medium resolution channel"),
        HaEntity("binary_sensor.yellow_shed_motion", "d2", "motion"),
        HaEntity("camera.garage", null, name = "Garage"),
        HaEntity("binary_sensor.hallway_motion", "d9", "motion"),
    )
    val found = CameraFinder.find(entities, mapOf("d1" to "Front door"))
    check(found.map { it.name } == listOf("Front door", "Garage", "Yellow shed"), "one camera per device, named after it, sorted (${found.map { it.name }})")
    val door = found.first { it.id == "d1" }
    check(door.still == "camera.front_door_low_resolution_channel" && door.live == "camera.front_door_high_resolution_channel",
        "the grid uses the low stream and the spotlight the high one; the package camera isn't a stream")
    val shed = found.first { it.id == "d2" }
    check(shed.still == "camera.yellow_shed_medium_resolution_channel" && shed.live == "camera.yellow_shed_high_resolution_channel",
        "no low stream: the medium one (and \"yellow\" isn't mistaken for low)")
    check(door.motion == listOf("binary_sensor.front_door_motion") && door.detected == listOf("binary_sensor.front_door_person_detected") &&
        door.doorbell == listOf("event.front_door_doorbell"), "a camera's motion, person and doorbell come from its own device")
    check(found.first { it.id == "camera.garage" }.sensors.isEmpty(), "a camera without a device has no sensors, not someone else's")
    check(CameraFinder.triggers(door, MotionKind.PEOPLE_VEHICLES_DOORBELL, null) == listOf("binary_sensor.front_door_person_detected", "event.front_door_doorbell"),
        "people, vehicles and the doorbell: the detections and the ring, not plain motion")
    check(CameraFinder.triggers(shed, MotionKind.PEOPLE_VEHICLES_DOORBELL, null) == listOf("binary_sensor.yellow_shed_motion"),
        "a camera that can't tell people apart falls back to its motion sensor")
    check(CameraFinder.triggers(door, MotionKind.DOORBELL, null) == listOf("event.front_door_doorbell") &&
        CameraFinder.triggers(door, MotionKind.ANY, "binary_sensor.hallway_motion") == listOf("binary_sensor.hallway_motion") &&
        CameraFinder.triggers(door, MotionKind.ANY, "").isEmpty(), "the doorbell only; a sensor chosen by hand; none")
    check(CameraFinder.isMotion("binary_sensor.x", "on") && !CameraFinder.isMotion("binary_sensor.x", "off") &&
        CameraFinder.isMotion("event.x", "2026-11-12T20:00:00+00:00") && !CameraFinder.isMotion("event.x", "unavailable"),
        "a sensor turning on is motion; any new state of an event entity is a moment of it")

    // ---- What's on screen. Cameras a, b, c; 10 s turns; 30 s after motion stops. ----
    val all = listOf("a", "b", "c")
    val d = CameraDirector(all, emptySet(), CameraView.SHOW_ALL, rotateMs = 10_000, holdMs = 30_000)
    check(d.screen(0) == CameraDirector.Screen(all, null, emptySet()), "Show all: a grid of every included camera")
    d.motion("b", true, 1_000)
    check(d.screen(1_000).spotlight == null && d.screen(1_000).moving == setOf("b"), "in a grid, motion only colors the picture's edge")
    d.choose("c")
    check(d.screen(2_000).spotlight == "c", "OK on a picture: that camera live")
    d.next(2_000)
    check(d.screen(2_000).spotlight == "a", "right goes round to the next camera")
    check(d.back(3_000) && d.screen(3_000).spotlight == null && !d.back(3_000), "Back: to the grid, then out of camera mode")

    d.toggleSelected("c"); d.toggleSelected("a")
    d.switchTo(CameraView.SELECTED, 4_000)
    check(d.screen(4_000).grid == listOf("a", "c"), "Selected only: the selected cameras, in their order")
    d.toggleSelected("a"); d.toggleSelected("c")
    check(d.screen(4_000).grid == all, "with none selected, Selected only shows them all")

    d.switchTo(CameraView.MOTION, 5_000)
    d.motion("b", false, 5_000)
    check(d.screen(5_000).spotlight == "b", "Spotlight on motion: the camera that just moved is live")
    check(d.screen(34_000).spotlight == "b" && d.screen(35_000).spotlight == null, "it stays 30 s after its motion stops, then back to the grid")
    d.motion("a", true, 40_000)
    d.pulse("c", 41_000)
    check(d.screen(42_000).spotlight == "c", "two cameras see motion: the newest wins (a doorbell ring)")
    check(d.back(42_000) && d.screen(42_000).spotlight == null && d.view == CameraView.MOTION,
        "Back sends a motion spotlight away and stays in Spotlight on motion")
    d.pulse("b", 50_000)
    check(d.screen(50_000).spotlight == "b", "…until something moves again")
    d.motion("a", false, 51_000)

    val r = CameraDirector(all, setOf("a", "c"), CameraView.ROTATE, rotateMs = 10_000, holdMs = 30_000)
    check(r.screen(0).spotlight == "a" && r.screen(9_999).spotlight == "a" && r.screen(10_000).spotlight == "c" && r.screen(20_000).spotlight == "a",
        "Rotate: the selected cameras live in turn, 10 s each")
    r.pulse("b", 21_000)
    check(r.screen(22_000).spotlight == "b" && r.screen(51_000).spotlight != "b", "motion interrupts Rotate, then it carries on")
    r.next(52_000)
    val after = r.screen(52_000).spotlight
    check(after != null && after != "b", "right in Rotate moves to the next turn")

    val s = CameraDirector(all, emptySet(), CameraView.SPOTLIGHT, rotateMs = 10_000, holdMs = 30_000)
    check(s.screen(0).spotlight == "a", "Spotlight select starts on the first camera")
    s.previous(0)
    check(s.screen(0).spotlight == "c" && s.back(0) && s.screen(0).spotlight == "a" && s.back(0) && s.view == CameraView.SHOW_ALL,
        "left goes round backwards; Back returns to it, then to Show all")

    // The grid fills the screen: no margins, no empty cells.
    check(CameraGrid.rows(1, 1920f, 1080f) == listOf(1), "one camera fills the screen")
    check(CameraGrid.rows(4, 1920f, 1080f) == listOf(2, 2), "four cameras: 2 by 2")
    check(CameraGrid.rows(5, 1920f, 1080f) == listOf(3, 2), "five: 3 then 2, the last row's pictures wider, no empty cell")
    check(CameraGrid.rows(9, 1920f, 1080f) == listOf(3, 3, 3), "nine: 3 by 3")
    check(CameraGrid.rows(3, 1080f, 2340f).all { it == 1 }, "a phone held upright: one picture across")
    check((1..20).all { n -> CameraGrid.rows(n, 1920f, 1080f).sum() == n }, "every camera has a cell, from 1 to 20 of them")

    // Home Assistant's picture stream (MJPEG): each picture whole, with and without its length.
    val jpegA = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 1, 2, 0x0D, 0x0A, 3, 0xFF.toByte(), 0xD9.toByte())
    val jpegB = byteArrayOf(0xFF.toByte(), 0xD8.toByte(), 0xFF.toByte(), 4, 5, 0xFF.toByte(), 0xD9.toByte())
    fun part(jpeg: ByteArray, length: Boolean) =
        ("--frameboundary\r\nContent-Type: image/jpeg\r\n" + (if (length) "Content-Length: ${jpeg.size}\r\n" else "") + "\r\n").toByteArray() +
            jpeg + "\r\n".toByteArray()
    val stream = PictureStream((part(jpegA, true) + part(jpegB, true) + part(jpegA, false)).inputStream())
    check(stream.next()?.contentEquals(jpegA) == true && stream.next()?.contentEquals(jpegB) == true,
        "the picture stream gives each picture whole, even with line breaks inside it")
    check(stream.next()?.contentEquals(jpegA) == true && stream.next() == null,
        "a picture without its length is read to the JPEG's end; then the stream ends")
    val cut = PictureStream(part(jpegA, true).copyOf(30).inputStream())
    check(cut.next() == null, "a picture cut off is no picture")

    // Showing her something through the device's own camera: how large, and which way up.
    val phone = listOf(PictureSize(4000, 3000), PictureSize(4000, 2250), PictureSize(1920, 1080), PictureSize(2048, 1536), PictureSize(1440, 1080), PictureSize(640, 480))
    check(ShowPicture.taken(phone) == PictureSize(2048, 1536), "the smallest picture that's sharp enough, with nothing cut off its sides")
    check(ShowPicture.taken(listOf(PictureSize(1280, 720), PictureSize(640, 480))) == PictureSize(1280, 720), "a small camera's largest picture")
    check(ShowPicture.taken(emptyList()) == null, "no sizes, no picture")
    check(ShowPicture.shown(phone, PictureSize(2048, 1536)) == PictureSize(1440, 1080), "the live picture has the shape of the one she gets")
    check(ShowPicture.shown(listOf(PictureSize(1280, 720), PictureSize(320, 180)), PictureSize(2048, 1536)) == PictureSize(1280, 720),
        "without that shape, the largest live picture")
    check(ShowPicture.turn(90, 0, front = false) == 90 && ShowPicture.turn(270, 0, front = true) == 270, "a phone held upright, both cameras")
    check(ShowPicture.turn(90, 270, front = false) == 0 && ShowPicture.turn(270, 270, front = true) == 0, "a phone on its left side, both cameras")
    check(ShowPicture.turn(0, 0, front = true) == 0 && ShowPicture.turn(0, 180, front = true) == 180, "a tablet on the wall, and upside down")
    check(ShowPicture.quarter(350, 90) == 0 && ShowPicture.quarter(100, 0) == 90 && ShowPicture.quarter(-1, 270) == 270,
        "which way it's held, and the last way known while it lies flat")
    check(ShowPicture.scale(PictureSize(2048, 1536)) == 1600f / 2048 && ShowPicture.scale(PictureSize(1280, 720)) == 1f, "pictures shrink, and never grow")

    println()
    if (failures > 0) {
        println("$failures check(s) failed.")
        kotlin.system.exitProcess(1)
    }
    println("Camera mode chooses as expected.")
}
