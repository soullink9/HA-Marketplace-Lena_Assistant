// Checks the TV's Home page away from Android (HomePage.kt): what it shows and what OK does. Run by run.sh
// next to this file.
import io.github.soullink9.lena.HomeAction
import io.github.soullink9.lena.HomeArea
import io.github.soullink9.lena.HomeEntry
import io.github.soullink9.lena.HomeFloor
import io.github.soullink9.lena.HomePages
import io.github.soullink9.lena.HomeState

private var failures = 0

private fun check(ok: Boolean, what: String) {
    println((if (ok) "ok    " else "FAIL  ") + what)
    if (!ok) failures++
}

fun main() {
    // ---- Which dashboards are Home Assistant's Home page ----
    check(HomePages.isHome("home", true) && HomePages.isHome("/home/", true), "/home is the Home page")
    check(HomePages.isHome("lovelace", oldOverview = false), "lovelace is the Home page without an old Overview")
    check(!HomePages.isHome("lovelace", oldOverview = true), "lovelace is your own dashboard when there's an old Overview")
    check(HomePages.mayBeHome("") && HomePages.opens("", null, null) == "home" && HomePages.opens("/", null, "lovelace") == "lovelace" &&
        HomePages.opens("", "dashboard-mine", "lovelace") == "dashboard-mine" && HomePages.opens("home", "dashboard-mine", null) == "home",
        "the default dashboard is the user's own choice, else everyone's, else the Home page")
    check(!HomePages.mayBeHome("dashboard-tv") && !HomePages.mayBeHome("lovelace/kitchen"), "other dashboards aren't")

    // ---- Favorites and rooms ----
    val entries = listOf(
        HomeEntry("switch.kitchen_fan", "kitchen"),
        HomeEntry("light.kitchen_ceiling", "kitchen"),
        HomeEntry("light.kitchen_led", "kitchen", hidden = true),
        HomeEntry("sensor.kitchen_power", "kitchen"),
        HomeEntry("lock.front_door", "hall"),
        HomeEntry("light.shed", "shed"),
        HomeEntry("light.nowhere", null),
    )
    val areas = listOf(
        HomeArea("kitchen", "Kitchen", "first", "mdi:stove", "sensor.kitchen_temperature"),
        HomeArea("shed", "Shed", null, "", null),
        HomeArea("hall", "Hall", "first", "", null),
    )
    val floors = listOf(HomeFloor("attic", "Attic"), HomeFloor("first", "1st Floor"))
    val page = HomePages.build(listOf("light.shed"), floors, areas, entries)
    check(page.groups.map { it.title } == listOf("1st Floor", "Other rooms"), "floors in order, the empty one left out, then rooms on no floor")
    val kitchen = page.groups[0].rooms[0]
    check(kitchen.devices == listOf("light.kitchen_ceiling", "switch.kitchen_fan"), "a room lists lights first, without hidden entities and sensors")
    check(page.entities.toSet() == setOf("light.shed", "light.kitchen_ceiling", "switch.kitchen_fan", "sensor.kitchen_temperature", "lock.front_door"),
        "it follows only what it shows, each once")
    check(HomePages.build(emptyList(), emptyList(), areas.take(1), entries).groups.single().title == "Rooms", "one group of rooms is just Rooms")

    val suggested = listOf("light.kitchen_led", "light.shed", "light.a", "light.a", "light.b")
    check(HomePages.favorites(listOf("light.shed"), suggested, entries) == listOf("light.shed", "light.a", "light.b"),
        "pinned favorites first, then suggestions that aren't hidden or there already")
    val pinned = (1..10).map { "light.pin$it" }
    check(HomePages.favorites(pinned, suggested, entries) == pinned, "every pinned favorite shows, and leaves no room for suggestions")

    // ---- What the cards say ----
    val light = HomeState("on", mapOf("brightness" to 153, "friendly_name" to "Kitchen Ceiling"))
    check(HomePages.says("light.x", light) == "On · 60%", "a light says its brightness")
    check(HomePages.name("light.x", light, "Kitchen") == "Ceiling" && HomePages.name("light.x", light) == "Kitchen Ceiling", "a room's page leaves its name off")
    check(HomePages.name("light.x", HomeState("on", mapOf("friendly_name" to "Kitchenette")), "Kitchen") == "Kitchenette", "but only as a whole word")
    check(HomePages.says("climate.x", HomeState("heat_cool", mapOf("current_temperature" to 68.4))) == "Heat cool · 68°", "a thermostat says the temperature")
    check(HomePages.says("light.x", HomeState("unavailable")) == "Not available" && HomePages.says("light.x", null) == "Not available", "what's gone says so")
    check(HomePages.says("scene.x", HomeState("unknown")) == "Press OK to run", "a scene never run can be run")
    val states = mapOf("light.kitchen_ceiling" to light, "sensor.kitchen_temperature" to HomeState("70.6"))
    check(HomePages.roomSays(kitchen, states) == "71° · 1 light on", "a room says its temperature and lights")
    check(HomePages.roomSays(page.groups[0].rooms[1], states) == "", "and nothing without either")

    // ---- What OK does ----
    check(HomePages.action("light.x", light) == HomeAction("light", "turn_off"), "OK turns off a light that's on")
    check(HomePages.action("light.x", HomeState("off")) == HomeAction("light", "turn_on"), "and on one that's off")
    check(HomePages.action("light.x", HomeState("unavailable")) == null, "and leaves one that's unavailable")
    check(HomePages.action("lock.x", HomeState("locked")) == null && HomePages.action("lock.x", HomeState("unlocked")) == null, "OK never works a lock")
    check(listOf("garage", "door", "gate", "window").all { HomePages.action("cover.x", HomeState("closed", mapOf("device_class" to it))) == null },
        "nor a garage door, a door, a gate or a window")
    check(HomePages.action("cover.x", HomeState("open", mapOf("device_class" to "shade"))) == HomeAction("cover", "toggle"), "but it moves a shade")
    check(HomePages.action("alarm_control_panel.x", HomeState("armed_away")) == null, "nor the alarm")
    check(HomePages.isOn("lock.x", HomeState("unlocked")) && !HomePages.isOn("lock.x", HomeState("locked")), "an unlocked lock stands out")

    println(if (failures == 0) "The TV's Home page is right." else "$failures failed.")
    if (failures > 0) kotlin.system.exitProcess(1)
}
