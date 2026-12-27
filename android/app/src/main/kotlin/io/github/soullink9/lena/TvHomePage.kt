package io.github.soullink9.lena

import android.content.Context
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridScope
import androidx.compose.foundation.lazy.grid.LazyGridState
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Air
import androidx.compose.material.icons.outlined.Bathtub
import androidx.compose.material.icons.outlined.Bed
import androidx.compose.material.icons.outlined.Blinds
import androidx.compose.material.icons.outlined.Garage
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.Kitchen
import androidx.compose.material.icons.outlined.Lightbulb
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.LockOpen
import androidx.compose.material.icons.outlined.MeetingRoom
import androidx.compose.material.icons.outlined.MusicNote
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.PowerSettingsNew
import androidx.compose.material.icons.outlined.Thermostat
import androidx.compose.material.icons.outlined.WaterDrop
import androidx.compose.material.icons.outlined.Weekend
import androidx.compose.material.icons.outlined.Work
import androidx.compose.material.icons.outlined.Yard
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

/** How long to wait before connecting again after the connection ended, longer each time. */
private val RECONNECT_MS = listOf(2_000L, 5_000L, 15_000L, 30_000L)

/** The dashboard is one you made (an old Overview), not Home Assistant's Home page. */
private class OwnDashboard : Exception()

/**
 * Home Assistant's Home page, drawn by Lena for a TV: a quick way to check the lights and the rest from the
 * sofa. The web page is made for touch and a mouse, and the remote only steps through it card by card. This
 * has the same favorites and rooms ([HomePages]), as cards the remote moves between in every direction. OK on
 * a favorite switches it; OK on a room opens what's in it.
 *
 * Everything comes from Home Assistant (its favorites, floors and areas), so there's nothing to set up, and
 * the states change here as they change there. It's connected only while it's on screen. [path] is the
 * dashboard's; when that turns out to be a dashboard of your own, it opens as the web page instead
 * ([onOwnDashboard]). [room]: the ID of the one it opens at, when someone asked for it.
 */
@Composable
fun TvHomePage(path: String, onOwnDashboard: () -> Unit, onClose: () -> Unit, room: String? = null) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val scope = rememberCoroutineScope()
    val states = remember { mutableStateMapOf<String, HomeState>() }
    var page by remember { mutableStateOf<HomePage?>(null) }
    var problem by remember { mutableStateOf<String?>(null) }
    var socket by remember { mutableStateOf<HaSocket?>(null) }
    var openRoom by remember(room) { mutableStateOf(room) }

    LaunchedEffect(path) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            var tries = 0
            while (true) {
                try {
                    HomeConnection.run(context, path, states, onReady = { sock, read ->
                        tries = 0
                        socket = sock
                        page = read
                        problem = null
                    })
                    problem = "The connection to Home Assistant ended."
                } catch (e: CancellationException) {
                    throw e
                } catch (e: OwnDashboard) {
                    onOwnDashboard()
                    return@repeatOnLifecycle
                } catch (e: Exception) {
                    if (!Outage.failed(e)) Logs.w("Dashboard", "The TV's Home page couldn't load", e)
                    problem = "Can't reach Home Assistant: ${Logs.reason(e)}."
                } finally {
                    socket = null
                }
                val seen = Connections.networkReturns.value
                withTimeoutOrNull(RECONNECT_MS[minOf(tries++, RECONNECT_MS.lastIndex)]) { Connections.networkReturns.first { it != seen } }
            }
        }
    }

    /** OK on a device: does it, or says why not. */
    fun press(entityId: String) {
        val state = states[entityId]
        val name = HomePages.name(entityId, state)
        val action = HomePages.action(entityId, state)
        val sock = socket
        val refusal = when {
            sock == null -> "Not connected to Home Assistant right now"
            state == null || state.state == "unavailable" -> "$name isn't available right now"
            action == null -> "$name is only shown here. Hold OK to ask Lena about it."
            else -> null
        }
        if (refusal != null || sock == null || action == null) {
            Toast.makeText(context, refusal, Toast.LENGTH_SHORT).show()
            return
        }
        scope.launch {
            try {
                sock.call(JSONObject().put("type", "call_service").put("domain", action.domain).put("service", action.service)
                    .put("target", JSONObject().put("entity_id", entityId)))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Logs.w("Dashboard", "Couldn't change $entityId from the TV's Home page", e)
                Toast.makeText(context, "Couldn't change $name: ${Logs.reason(e)}", Toast.LENGTH_LONG).show()
            }
        }
    }

    val opened = page?.groups?.flatMap { it.rooms }?.firstOrNull { it.area.id == openRoom }
    BackHandler { if (opened != null) openRoom = null else onClose() }
    HomePageScreen(page, states, opened, problem, onPress = ::press, onRoom = { openRoom = it.area.id })
}

/** What the page looks like: the favorites and rooms, or one [room]; [problem] while Home Assistant can't be reached. */
@Composable
internal fun HomePageScreen(
    page: HomePage?,
    states: Map<String, HomeState>,
    room: HomeRoom?,
    problem: String?,
    onPress: (String) -> Unit,
    onRoom: (HomeRoom) -> Unit,
) {
    // Kept while a room is open, so Back returns to the same place, on the room's card.
    val grid = rememberLazyGridState()
    var lastRoom by remember { mutableStateOf<String?>(null) }
    Box(Modifier.fillMaxSize().background(Color(0xFF101014))) {
        Column(Modifier.fillMaxSize().padding(top = TV_ENDS), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(room?.area?.name ?: "Home", Modifier.padding(horizontal = TV_SIDES), style = MaterialTheme.typography.headlineSmall, color = Color.White)
            if (problem != null) Text("$problem Trying again…", Modifier.padding(horizontal = TV_SIDES), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
            when {
                page == null -> if (problem == null) Text("Loading…", Modifier.padding(horizontal = TV_SIDES), color = Color.White)
                room != null -> RoomGrid(room, states, onPress)
                else -> PageGrid(page, states, grid, lastRoom, onPress) {
                    lastRoom = it.area.id
                    onRoom(it)
                }
            }
        }
    }
}

/** The favorites, and the rooms by floor. */
@Composable
private fun PageGrid(
    page: HomePage,
    states: Map<String, HomeState>,
    grid: LazyGridState,
    lastRoom: String?,
    onPress: (String) -> Unit,
    onRoom: (HomeRoom) -> Unit,
) {
    val favorites = page.favorites.filter { it in states }
    val rooms = page.groups.flatMap { it.rooms }
    // The remote starts on the first card, or on the room you came back from.
    val start = rooms.firstOrNull { it.area.id == lastRoom }?.area?.id ?: favorites.firstOrNull() ?: rooms.firstOrNull()?.area?.id
    if (start == null) {
        Text("No favorites or rooms yet. Add them in Home Assistant and they show here.",
            Modifier.padding(horizontal = TV_SIDES), style = MaterialTheme.typography.bodyLarge, color = Color.White.copy(alpha = 0.75f))
        return
    }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.focusWhenShown() }
    fun focused(key: String) = if (key == start) Modifier.focusRequester(focus) else Modifier
    CardGrid(grid) {
        if (favorites.isNotEmpty()) heading("Favorites")
        items(favorites.size, key = { "favorite:" + favorites[it] }) { i ->
            DeviceCard(favorites[i], states[favorites[i]], null, focused(favorites[i]), onPress)
        }
        page.groups.forEach { group ->
            heading(group.title)
            items(group.rooms.size, key = { "room:" + group.rooms[it].area.id }) { i ->
                val room = group.rooms[i]
                TvCard(CARD_WIDTH, focused(room.area.id), on = HomePages.lightsOn(room, states) > 0, onClick = { onRoom(room) }) {
                    CardLabel(roomIcon(room.area.icon), room.area.name, HomePages.roomSays(room, states).ifBlank { null })
                }
            }
        }
    }
}

/** What's in one room; Back returns to the page. */
@Composable
private fun RoomGrid(room: HomeRoom, states: Map<String, HomeState>, onPress: (String) -> Unit) {
    val devices = room.devices.filter { it in states }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.focusWhenShown() }
    if (devices.isEmpty()) {
        Text("There's nothing to switch in this room.", Modifier.padding(horizontal = TV_SIDES), style = MaterialTheme.typography.bodyLarge, color = Color.White.copy(alpha = 0.75f))
        return
    }
    CardGrid(rememberLazyGridState()) {
        items(devices.size, key = { devices[it] }) { i ->
            DeviceCard(devices[i], states[devices[i]], room.area.name, if (i == 0) Modifier.focusRequester(focus) else Modifier, onPress)
        }
    }
}

/** Cards in rows between the safe area's sides, that the remote moves between in every direction; they scroll on to the bottom of the screen. */
@Composable
internal fun CardGrid(state: LazyGridState, content: LazyGridScope.() -> Unit) = LazyVerticalGrid(
    GridCells.Adaptive(CARD_WIDTH),
    state = state,
    horizontalArrangement = Arrangement.spacedBy(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp),
    // At the top, room for a chosen card to grow without being cut off.
    contentPadding = PaddingValues(start = TV_SIDES, top = 8.dp, end = TV_SIDES, bottom = TV_ENDS),
    content = content,
)

private fun LazyGridScope.heading(title: String) = item(key = "heading:$title", span = { GridItemSpan(maxLineSpan) }) {
    Text(title, style = MaterialTheme.typography.titleMedium, color = Color.White)
}

@Composable
private fun DeviceCard(entityId: String, state: HomeState?, room: String?, modifier: Modifier, onPress: (String) -> Unit) {
    TvCard(CARD_WIDTH, modifier, on = HomePages.isOn(entityId, state), onClick = { onPress(entityId) }) {
        CardLabel(deviceIcon(entityId, state), HomePages.name(entityId, state, room), HomePages.says(entityId, state))
    }
}

private fun deviceIcon(entityId: String, state: HomeState?): ImageVector = when (HomePages.domain(entityId)) {
    "light" -> Icons.Outlined.Lightbulb
    "switch", "input_boolean" -> Icons.Outlined.PowerSettingsNew
    "fan" -> Icons.Outlined.Air
    "humidifier" -> Icons.Outlined.WaterDrop
    "cover" -> if (state?.attributes?.get("device_class") == "garage") Icons.Outlined.Garage else Icons.Outlined.Blinds
    "climate" -> Icons.Outlined.Thermostat
    "media_player" -> Icons.Outlined.MusicNote
    "lock" -> if (state?.state == "locked") Icons.Outlined.Lock else Icons.Outlined.LockOpen
    "scene" -> Icons.Outlined.Palette
    "script", "button", "input_button" -> Icons.Outlined.PlayArrow
    else -> Icons.Outlined.Info
}

/** The nearest of the app's icons to the one the room has in Home Assistant (a Material Design icon's name). */
private fun roomIcon(mdi: String): ImageVector = when {
    "garage" in mdi -> Icons.Outlined.Garage
    "bed" in mdi -> Icons.Outlined.Bed
    "sofa" in mdi || "television" in mdi -> Icons.Outlined.Weekend
    listOf("stove", "fridge", "silverware", "countertop").any { it in mdi } -> Icons.Outlined.Kitchen
    listOf("bath", "shower", "toilet").any { it in mdi } -> Icons.Outlined.Bathtub
    listOf("desk", "chair-rolling", "office", "briefcase").any { it in mdi } -> Icons.Outlined.Work
    listOf("tree", "flower", "grass", "pine").any { it in mdi } -> Icons.Outlined.Yard
    else -> Icons.Outlined.MeetingRoom
}

/** Reading the page from Home Assistant, and following its states, over one [HaSocket]. */
private object HomeConnection {
    /**
     * Connects, reads the page and hands it to [onReady], then keeps [states] up to date until the connection
     * ends. Throws [OwnDashboard] when [path] is a dashboard you made.
     */
    suspend fun run(c: Context, path: String, states: MutableMap<String, HomeState>, onReady: (HaSocket, HomePage) -> Unit) = coroutineScope {
        // Closed however this ends, also when the page closes while it's still connecting.
        var opened: HaSocket? = null
        try {
            val sock = withContext(Dispatchers.IO) { HaSocket.open(c).also { opened = it } }
            Outage.answered()
            val ended = CompletableDeferred<Unit>()
            sock.onClosed = { ended.complete(Unit) }
            if (sock.closed) ended.complete(Unit)
            val page = read(sock, path)
            val first = CompletableDeferred<Unit>()
            val wanted = page.entities
            if (wanted.isNotEmpty()) {
                sock.subscribe(JSONObject().put("type", "subscribe_entities").put("entity_ids", JSONArray(wanted))) { event ->
                    launch(Dispatchers.Main) {
                        follow(event, states)
                        first.complete(Unit)
                    }
                }
                // The first event has every state, so the cards appear all at once with something to say.
                withTimeoutOrNull(5_000) { first.await() }
            }
            onReady(sock, page)
            ended.await()
        } finally {
            opened?.close()
        }
    }

    /** The page's favorites and rooms, asked for all at once. */
    private suspend fun read(sock: HaSocket, path: String): HomePage = coroutineScope {
        val panels = async { sock.call(JSONObject().put("type", "get_panels")).optJSONObject("result") }
        val floors = async { sock.list("config/floor_registry/list") }
        val areas = async { sock.list("config/area_registry/list") }
        val devices = async { sock.list("config/device_registry/list") }
        val registry = async { sock.call(JSONObject().put("type", "config/entity_registry/list_for_display")).optJSONObject("result") }
        val settings = async { sock.call(JSONObject().put("type", "frontend/get_system_data").put("key", "home")).optJSONObject("result")?.optJSONObject("value") }
        // Which dashboard is the default: the one this user chose, or the one set for everyone.
        suspend fun chosen(type: String) = sock.call(JSONObject().put("type", type).put("key", "core"))
            .optJSONObject("result")?.optJSONObject("value")?.let { text(it, "default_panel") }
        val own = async { chosen("frontend/get_user_data") }
        val everyone = async { chosen("frontend/get_system_data") }
        // Not every Home Assistant has the suggestions (usage_prediction comes with default_config).
        val suggested = async {
            try {
                strings(sock.call(JSONObject().put("type", "usage_prediction/common_control").put("limit", HomePages.SUGGESTED * 2))
                    .optJSONObject("result")?.optJSONArray("entities"))
            } catch (e: IOException) {
                emptyList()
            }
        }

        val oldOverview = panels.await()?.optJSONObject("lovelace")?.optJSONObject("config") != null
        if (!HomePages.isHome(HomePages.opens(path, own.await(), everyone.await()), oldOverview)) throw OwnDashboard()

        val deviceAreas = objects(devices.await()).associate { it.optString("id") to text(it, "area_id") }
        val entries = objects(registry.await()?.optJSONArray("entities")).map { e ->
            // "ec" is there for settings and diagnostics, "hb" for hidden ones; Home Assistant's page leaves out both.
            HomeEntry(e.optString("ei"), text(e, "ai") ?: deviceAreas[e.optString("di")], hidden = e.has("ec") || e.optBoolean("hb"))
        }
        val home = settings.await()
        val suggestions = if (home?.optBoolean("hide_suggested_entities") == true) emptyList() else suggested.await()
        HomePages.build(
            HomePages.favorites(strings(home?.optJSONArray("favorite_entities")), suggestions, entries),
            objects(floors.await()).map { HomeFloor(it.optString("floor_id"), it.optString("name")) },
            objects(areas.await()).map {
                HomeArea(it.optString("area_id"), it.optString("name"), text(it, "floor_id"), text(it, "icon").orEmpty(), text(it, "temperature_entity_id"))
            },
            entries,
        )
    }

    /**
     * One event of subscribe_entities, Home Assistant's compressed states: "a" has whole states (s: the state,
     * a: its attributes), "c" what changed ("+" new values, "-" attributes that are gone), "r" removed entities.
     */
    private fun follow(event: JSONObject, states: MutableMap<String, HomeState>) {
        event.optJSONObject("a")?.let { added ->
            added.keys().forEach { id ->
                val e = added.optJSONObject(id) ?: return@forEach
                states[id] = HomeState(e.optString("s"), attributes(e.optJSONObject("a")))
            }
        }
        event.optJSONObject("c")?.let { changed ->
            changed.keys().forEach { id ->
                val old = states[id] ?: return@forEach
                val plus = changed.optJSONObject(id)?.optJSONObject("+")
                val gone = strings(changed.optJSONObject(id)?.optJSONObject("-")?.optJSONArray("a")).toSet()
                states[id] = HomeState(plus?.let { text(it, "s") } ?: old.state, old.attributes - gone + attributes(plus?.optJSONObject("a")))
            }
        }
        strings(event.optJSONArray("r")).forEach { states.remove(it) }
    }

    private fun attributes(a: JSONObject?): Map<String, Any?> = a?.keys()?.asSequence()?.associateWith { a.opt(it) }.orEmpty()

    private fun objects(a: JSONArray?): List<JSONObject> = if (a == null) emptyList() else (0 until a.length()).mapNotNull { a.optJSONObject(it) }

    private fun strings(a: JSONArray?): List<String> = if (a == null) emptyList() else (0 until a.length()).map { a.optString(it) }

    /** A text that may be missing or null (optString makes null the word "null"). */
    private fun text(o: JSONObject, name: String): String? = if (o.isNull(name)) null else o.optString(name).ifBlank { null }
}
