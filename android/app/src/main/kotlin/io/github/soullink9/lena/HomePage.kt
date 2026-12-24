package io.github.soullink9.lena

/** One of Home Assistant's floors, in its own order. */
data class HomeFloor(val id: String, val name: String)

/** One of Home Assistant's areas, as much as the TV's Home page needs. */
data class HomeArea(val id: String, val name: String, val floorId: String?, val icon: String, val temperature: String?)

/** An entity from Home Assistant's registry: the area it's in (its own, or its device's), and whether it's kept off dashboards. */
data class HomeEntry(val entityId: String, val areaId: String?, val hidden: Boolean = false)

/** What an entity is doing now: its state and attributes, as Home Assistant last sent them. */
data class HomeState(val state: String, val attributes: Map<String, Any?> = emptyMap())

/** A room on the page, with the devices its own page lists. */
data class HomeRoom(val area: HomeArea, val devices: List<String>)

/** A titled group of rooms: a floor, or the rooms on none. */
data class HomeRooms(val title: String, val rooms: List<HomeRoom>)

/** Everything the TV's Home page shows: the favorites and the rooms. */
data class HomePage(val favorites: List<String>, val groups: List<HomeRooms>) {
    /** Every entity it needs the state of. */
    val entities: List<String>
        get() = (favorites + groups.flatMap { g -> g.rooms.flatMap { it.devices + listOfNotNull(it.area.temperature) } }).distinct()
}

/** The action OK runs on a device: Home Assistant's domain and service. */
data class HomeAction(val domain: String, val service: String)

/**
 * What the TV's Home page ([TvHomePage]) makes of Home Assistant's floors, areas and entities: the same
 * favorites and rooms as Home Assistant's own Home page, without its summaries. Plain Kotlin, so
 * tests/app/home_check can check it.
 */
object HomePages {
    /** How many favorites the page fills up to with Home Assistant's suggestions, as its own Home page does. */
    const val SUGGESTED = 8

    /** What a room lists, in this order: things to switch or check from the sofa, not every sensor. */
    private val SHOWN = listOf("light", "switch", "input_boolean", "fan", "humidifier", "cover", "climate", "media_player", "lock", "scene", "script")

    /** Covers someone could come in through: shown, never moved by a press of OK. */
    private val ENTRANCES = setOf("garage", "door", "gate", "window")

    fun domain(entityId: String): String = entityId.substringBefore('.')

    /**
     * Whether a dashboard's path is Home Assistant's own Home page. "lovelace" is where Home Assistant's old
     * Overview was: without one ([oldOverview]), Home Assistant opens its Home page there.
     */
    fun isHome(path: String, oldOverview: Boolean): Boolean = when (path.trim().trim('/')) {
        "home", "home/overview" -> true
        "lovelace" -> !oldOverview
        else -> false
    }

    /** Whether [path] may be the Home page, so it's worth asking Home Assistant: the default dashboard may be any. */
    fun mayBeHome(path: String): Boolean = isHome(opens(path, null, null), oldOverview = false)

    /**
     * Where [path] leads: Home Assistant's bare address opens the default dashboard, the one its user chose ([own]), else
     * the one set for everyone ([everyone]), else the Home page.
     */
    fun opens(path: String, own: String?, everyone: String?): String = path.trim().trim('/').ifEmpty { own ?: everyone ?: "home" }

    /** The favorites pinned in Home Assistant, then its suggestions while there's room for them. */
    fun favorites(pinned: List<String>, suggested: List<String>, entries: List<HomeEntry>): List<String> {
        val hidden = entries.filter { it.hidden }.map { it.entityId }.toSet()
        val free = (SUGGESTED - pinned.size).coerceAtLeast(0)
        return pinned.distinct() + suggested.filter { it !in pinned && it !in hidden }.distinct().take(free)
    }

    /**
     * The page: rooms by floor in Home Assistant's order, then those on no floor. A floor without rooms is
     * left out, and with only one group there's no need to name the floor.
     */
    fun build(favorites: List<String>, floors: List<HomeFloor>, areas: List<HomeArea>, entries: List<HomeEntry>): HomePage {
        val byArea = entries.filter { !it.hidden && it.areaId != null && domain(it.entityId) in SHOWN }.groupBy { it.areaId }
        fun room(area: HomeArea) = HomeRoom(area, byArea[area.id].orEmpty().map { it.entityId }
            .sortedWith(compareBy({ SHOWN.indexOf(domain(it)) }, { it })))
        val known = floors.map { it.id }.toSet()
        val onFloors = floors.map { f -> HomeRooms(f.name, areas.filter { it.floorId == f.id }.map(::room)) }
        val others = HomeRooms("Other rooms", areas.filter { it.floorId !in known }.map(::room))
        val groups = (onFloors + others).filter { it.rooms.isNotEmpty() }
        return HomePage(favorites, if (groups.size == 1) listOf(groups.single().copy(title = "Rooms")) else groups)
    }

    /** An entity's name, without the room's in front of it when it's on that room's own page ("Kitchen Ceiling": "Ceiling"). */
    fun name(entityId: String, state: HomeState?, room: String? = null): String {
        val name = (state?.attributes?.get("friendly_name") as? String)?.ifBlank { null }
            ?: entityId.substringAfter('.').replace('_', ' ').replaceFirstChar { it.uppercase() }
        if (room == null || !name.startsWith("$room ", ignoreCase = true)) return name
        return name.substring(room.length + 1).trim().replaceFirstChar { it.uppercase() }.ifBlank { name }
    }

    /** Whether it counts as on, for the card's color. */
    fun isOn(entityId: String, state: HomeState?): Boolean = when (domain(entityId)) {
        "light", "switch", "input_boolean", "fan", "humidifier", "script" -> state?.state == "on"
        "media_player" -> state?.state == "playing"
        "cover" -> state?.state == "open" || state?.state == "opening"
        "lock" -> state != null && state.state !in setOf("locked", "unavailable", "unknown")
        else -> false
    }

    /** The line under its name: "On · 60%", "Heat · 68°", "Locked". */
    fun says(entityId: String, state: HomeState?): String {
        if (state == null) return "Not available"
        when (state.state) {
            "unavailable" -> return "Not available"
            "unknown" -> return if (domain(entityId) in setOf("scene", "button", "input_button")) "Press OK to run" else "Unknown"
        }
        val words = state.state.replace('_', ' ').replaceFirstChar { it.uppercase() }
        return when (domain(entityId)) {
            "scene", "button", "input_button" -> "Press OK to run"
            "script" -> if (state.state == "on") "Running" else "Press OK to run"
            "light" -> {
                val brightness = number(state, "brightness")
                if (state.state == "on" && brightness != null) "On · ${Math.round(brightness / 255 * 100).coerceAtLeast(1)}%" else words
            }
            "climate" -> listOfNotNull(words, degrees(number(state, "current_temperature"))).joinToString(" · ")
            "media_player" -> listOfNotNull(words, (state.attributes["media_title"] as? String)?.ifBlank { null }).joinToString(" · ")
            "sensor" -> listOfNotNull(state.state, state.attributes["unit_of_measurement"] as? String).joinToString(" ")
            else -> words
        }
    }

    /** The line under a room's name: its temperature, and how many of its lights are on. */
    fun roomSays(room: HomeRoom, states: Map<String, HomeState>): String {
        val temperature = room.area.temperature?.let { degrees(states[it]?.state?.toDoubleOrNull()) }
        val on = lightsOn(room, states)
        val lights = when {
            room.devices.none { domain(it) == "light" } -> null
            on == 0 -> "Lights off"
            on == 1 -> "1 light on"
            else -> "$on lights on"
        }
        return listOfNotNull(temperature, lights).joinToString(" · ")
    }

    fun lightsOn(room: HomeRoom, states: Map<String, HomeState>): Int =
        room.devices.count { domain(it) == "light" && states[it]?.state == "on" }

    /**
     * What OK does to it, or null when it's only shown. As on Home Assistant's own Home page, one press never
     * unlocks a lock or moves a garage door, a gate, a door or a window.
     */
    fun action(entityId: String, state: HomeState?): HomeAction? {
        if (state == null || state.state == "unavailable") return null
        val domain = domain(entityId)
        return when (domain) {
            "light", "switch", "input_boolean", "fan", "humidifier" -> HomeAction(domain, if (state.state == "on") "turn_off" else "turn_on")
            "cover" -> if (state.attributes["device_class"] in ENTRANCES) null else HomeAction(domain, "toggle")
            "media_player" -> if (state.state == "playing" || state.state == "paused") HomeAction(domain, "media_play_pause") else null
            "scene", "script" -> HomeAction(domain, "turn_on")
            "button", "input_button" -> HomeAction(domain, "press")
            else -> null
        }
    }

    private fun number(state: HomeState, attribute: String): Double? = (state.attributes[attribute] as? Number)?.toDouble()

    private fun degrees(t: Double?): String? = t?.let { "${Math.round(it)}°" }
}
