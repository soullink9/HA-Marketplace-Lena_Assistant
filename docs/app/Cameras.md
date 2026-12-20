# Camera mode

Camera mode shows your Home Assistant's cameras on a TV, a wall tablet or a phone: a grid of still pictures, or one camera live, full screen. It's off unless you turn it on, on each device, and it only runs while it's open: nothing watches your cameras in the background, and nothing pops up over other apps.

It uses the cameras Home Assistant already has, so it works with any camera integration. It's written with **UniFi Protect** in mind: a camera's high, medium and low streams count as one camera, and its motion, person, vehicle and doorbell sensors are found on its own device.

## Turn it on

1. **Settings → Cameras → Camera mode** on the device (needs Home Assistant connected).
2. Under **Cameras on this TV** (or tablet, or phone), switch on the cameras it may show. A camera that isn't switched on here never appears on this device.
3. Open it: on a TV, the **Cameras** card in the TV home's Lena row, right after **Talk to Lena**; on a tablet or phone, the camera button on the wall display's bar. Or **Open camera mode** in Settings, or ask Lena to "show the cameras" (or "show me the front door camera", which opens that one live). On a TV, camera mode isn't on the dashboards' bar: a dashboard there is only Home Assistant's.

**UniFi Protect:** Home Assistant turns on only each camera's high resolution stream. Turn on the **low resolution** one too (the camera's device page in Home Assistant, its camera entities), so the grid's pictures come from it and your console isn't asked for full-size snapshots.

## How it looks

Like UniFi Protect's live view: the pictures fill the whole screen, on a TV too, edge to edge with hairline gaps and nothing else taking room. The grid picks how many go across so each picture keeps close to its shape, and the last row's pictures widen to fill it, so no cell is empty. Each picture has only a small label in its corner: its name, and **Motion** (with an orange edge) while it sees motion. A tick marks a selected camera, and a blue edge the one the remote is on. Full screen, the corner says **Live** with a red dot once the live picture moves (**Connecting…** until then).

The bar (**Cameras**, the view and how many, the date and time) floats over the top only for a few seconds after a touch or a key press, then fades away. On a touch screen it also has back and the views; on a TV, what the remote's keys do. While Home Assistant can't be reached, **Reconnecting** shows along the bottom.

## The views

| View | What it shows |
|---|---|
| **Show all** | Every included camera, in a grid of still pictures, refreshed every 2 seconds. A camera that sees motion gets an amber edge. |
| **Selected only** | The same grid with only the cameras you selected (all of them while none are). |
| **Spotlight select** | One camera live, full screen. Left and right go to the camera before or after. |
| **Spotlight on motion** | The grid until a camera sees motion, then that camera live until 30 seconds after its motion stops, then the grid again. If two cameras see motion, the newest wins. |
| **Rotate** | Each selected camera (or each included one, when none are selected) live in turn, 10 seconds each. Motion interrupts it the same way, then it carries on. |

From any grid, choosing a camera puts it live in the spotlight; Back returns to the grid. Settings → Cameras → **Show at first** is the view it opens on.

## The remote and touch

| Do | TV remote | Tablet or phone |
|---|---|---|
| Move between pictures | Arrows | Scroll |
| Spotlight a camera | OK | Tap |
| Select or unselect a camera | Hold OK | Long press |
| Next or previous camera in the spotlight | Right, left | The arrows on the picture |
| Choose the view | Menu (☰) | Touch the screen, then the views along the top |
| Back to the grid, then out | Back | Back |

In camera mode, holding OK selects a camera instead of talking to Lena.

## Settings → Cameras

| Setting | Default | |
|---|---|---|
| Camera mode | Off | On each device |
| Each camera | Off | Whether this device may show it |
| Its motion sensor | Found on its device | Or one you pick, or none |
| Show at first | Show all | |
| What counts as motion | People, vehicles and the doorbell | Or any motion, or the doorbell only. A camera that can't tell people apart uses its motion sensor. |
| Take turns every | 10 seconds | 5, 10, 20 or 30 |
| Stay on motion for | 30 seconds | 15, 30 or 60 |
| Sound | Off | The camera in the spotlight |

The doorbell's ring comes from UniFi Protect's doorbell event, which needs the integration set up with a local Protect user (not "API key only").

## How it plays

- **Still pictures** come from Home Assistant's camera proxy, fetched by the app with its token, kept in memory only. Home Assistant scales each one to the size it's shown at (a grid tile, or the whole screen behind the spotlight), so a 4K camera doesn't send a full-size picture for a small tile. Each camera is fetched on its own: a picture appears as soon as it arrives, and a camera slow to answer doesn't hold up the others.
- **Live**: everything comes from Home Assistant, never from the cameras, so cameras on their own network (a VLAN only Home Assistant can reach) work without changing it. Three ways, each tried when the one before gives no picture:
  1. Home Assistant's own **WebRTC** stream (its built-in go2rtc), in a small page inside the app. The app does every message to Home Assistant, so the page never holds the token. The picture runs about a quarter of a second behind, which keeps it smooth over Wi-Fi when a few packets arrive late. It has 12 seconds to draw a picture.
  2. Home Assistant's **HLS** stream, played by the same page's own small player, with every file fetched by the app from Home Assistant's own address. So it works when only that address can be reached (Home Assistant behind Traefik or another reverse proxy, with no other port open), needs no CORS settings, and doesn't depend on the web view playing HLS by itself (many TV boxes' can't). It stays a second or two behind. 45 seconds to draw a picture: Home Assistant answers only once its stream from the camera has two pieces of video ready, and a stream that isn't preloaded takes a while to start.
  3. Home Assistant's **picture stream** (MJPEG, `/api/camera_proxy_stream`), read by the app with its token: a few pictures a second, but it works wherever still pictures do. The spotlight says **Live, picture by picture**.

  If none gives a picture, the spotlight keeps showing still pictures and says so. **Live** shows only once a frame is actually on screen; a stream that opens but never draws one (WebRTC whose video can't reach the device, or a codec it can't decode) moves on to the next way instead of showing Live over a black screen. A camera starts at the way that last drew its picture, remembered on each device for a day, rather than waiting through the ones that fail every time camera mode opens. Only a way that worked is remembered: if it fails, the others are tried after it (WebRTC included), and if none works the camera starts from the top next time, so a camera that was offline for a while plays again as soon as it's back. When no way gave a camera a picture, the app's log (Settings → Software version → Logs) has one line for it with each way's reason (while Home Assistant can't be reached at all, its one "Can't reach Home Assistant" entry says so instead); Android's log (`adb logcat -s Lena/Cameras`) has every way that failed, even when the next one worked.
- **Motion**: one subscription to the included cameras' sensors and events, while camera mode is open.
- **If the live picture is slow to start** (Connecting… for a long time, then a picture that lags behind): the camera's stream probably isn't one WebRTC can carry, so it ends up on HLS. UniFi Protect's **Enhanced encoding** (H.265) does that; turn it off for the camera in Protect (the camera's settings, Advanced) so its stream is H.264, and it plays over WebRTC within a second or two. In Home Assistant, the camera's entity settings have **Preload stream**: turn it on for a camera that still uses HLS, so its stream is already running when camera mode asks. Android's log (`adb logcat -s Lena/Cameras`) says "trying HLS" for a camera that fell back.
- **Home Assistant behind a reverse proxy** (Traefik, nginx, Caddy) with only its address open: WebRTC can't work there, because its video doesn't travel over that address but straight from the machine Home Assistant runs on, on go2rtc's own ports. Each camera tries WebRTC once a day, gives up after 12 seconds and plays over HLS through the address the app already uses; nothing needs opening. (Only if you want WebRTC's lower delay: the devices must reach go2rtc's WebRTC port on Home Assistant's machine, which means opening a port; HLS is the way that needs none.)
- **If the spotlight says "Live, picture by picture"**, HLS didn't play either; the app's log (Settings → Software version → Logs) says why for each camera, in its "No live picture" line ("HLS: HTTP 404 Not Found", "HLS didn't draw a picture within 45 s", "Home Assistant didn't send master_playlist.m3u8 in time"). In Home Assistant, the camera's entity must offer a stream (UniFi Protect: the channel's RTSPS stream turned on in Protect), and a camera on H.265 needs a device that decodes it.
- **If a camera's still pictures fail** ("GET /api/camera_proxy/camera.… failed: HTTP 500 Internal Server Error" in the app's log), Home Assistant couldn't get a snapshot of it: its own camera card shows no picture either, even if its live stream plays. With UniFi Protect, check that the camera is connected in Protect and that the local Protect user Home Assistant signs in with may view it (a camera adopted after the user's role was set up may not be covered); Home Assistant's log (filter "unifiprotect") has the reason. The picture stream (way 3) uses the same snapshots, so it fails too; WebRTC and HLS don't need them.
- Only one camera plays live at a time, which a TV box handles comfortably.
- **If the connection ends** (Home Assistant restarting, the Wi-Fi dropping), camera mode connects again by itself, after 2, 5, 10 and then 30 seconds, or as soon as the network comes back. The view, the cameras you selected and the last pictures stay on screen meanwhile, with a line saying it's connecting again. If the live picture's page crashes, a new one takes its place.
