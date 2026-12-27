# Camera mode

Camera mode shows your Home Assistant's cameras on a TV, a wall tablet or a phone: a grid of still pictures, or one camera live, full screen. It's off unless you turn it on, on each device, and it only runs while it's open: nothing watches your cameras in the background, and nothing pops up over other apps. Lena opens it when you ask her to, and you can keep talking to her while a picture is up.

It uses the cameras Home Assistant already has, so it works with any camera integration. It's written with **UniFi Protect** in mind: a camera's high, medium and low streams count as one camera, and its motion, person, vehicle and doorbell sensors are found on its own device.

## Turn it on

1. Choose the cameras once, in Home Assistant: **Settings → Devices & services → Lena → Configure → Displays → Cameras displays may show**. A room can have its own list there (**One display's photos and cameras**). A camera that isn't chosen never appears.
2. On each device that may show them: **Settings → Show the house's cameras** (needs Home Assistant connected).
3. Open it: on a TV, the **Cameras** card in the TV home's Lena row, right after **Talk to Lena**; on a tablet or phone, the camera button on the wall display's bar. Or **Open the cameras** in Settings, or [ask Lena](#ask-lena). On a TV, camera mode isn't on the dashboards' bar: a dashboard there is only Home Assistant's.

**UniFi Protect:** Home Assistant turns on only each camera's high resolution stream. Turn on the **low resolution** one too (the camera's device page in Home Assistant, its camera entities), so the grid's pictures come from it and your console isn't asked for full-size snapshots.

## Ask Lena

"Hey Lena, can you bring up the back yard camera?" opens that camera live, full screen. Say it the way you like: "show me the driveway", "back yard camera please", "pull up the front door feed", "let me see what's going on out back". "Show the cameras" opens the grid.

She keeps listening while the cameras are up, so you never have to touch the screen:

| Say her name, then | |
|---|---|
| "Show the front door instead", "the driveway" | Another camera, in place of the one that's up |
| "Next camera", "go back to the previous camera" | One further, or one back |
| "Show all the cameras" | The grid |
| "Stop showing the camera", "close it", "I'm done with the camera" | Back to what was there before |
| "Put the driveway on the living room TV" | That camera on another display |
| Anything else | She answers as always, and the picture stays up |

- **Her name** works here when the display listens for it anyway (**Settings → Listen for her name**). Without it: the microphone button in the bar, or on a remote, hold OK in the spotlight or press the search button. While she's listening or talking, the camera's sound is off, and it comes back when she's done.
- **When two cameras fit** ("the garage", with one inside and one outside), she asks which.
- **Only the cameras chosen for that display,** and only where **Show the house's cameras** is on. She can't switch that on, and says where it is. Only somebody asking opens a camera, never Lena by herself or an automation.
- **"Check the back yard camera"** is something else: she [looks at it herself](../home-assistant/Integration.md#cameras) and tells you what she sees.
- **With the camera's sound on,** she can be harder to reach on a tablet, whose speaker is right beside its microphone. Come closer, or turn the sound off.

She can bring up [other screens too](../home-assistant/Integration.md#showing-things-on-screen).

## How it looks

Like UniFi Protect's live view: the pictures fill the whole screen, on a TV too, edge to edge with hairline gaps and nothing else taking room. The grid picks how many go across so each picture keeps close to its shape, and the last row's pictures widen to fill it, so no cell is empty. Each picture has only a small label in its corner: its name, and **Motion** (with an orange edge) while it sees motion. A tick marks a selected camera, and a blue edge the one the remote is on. Full screen, the corner says **Live** with a red dot once the live picture moves (**Connecting…** until then).

The bar (**Cameras**, the view and how many, the date and time) floats over the top only for a few seconds after a touch or a key press, then fades away. On a touch screen it also has back, the views and a microphone button to talk to Lena; on a TV, what the remote's keys do. While Home Assistant can't be reached, **Reconnecting** shows along the bottom.

## The views

| View | What it shows |
|---|---|
| **Show all** | Every camera chosen for this display, in a grid of still pictures, refreshed every 2 seconds. A camera that sees motion gets an amber edge. |
| **Selected only** | The same grid with only the cameras you selected (all of them while none are). |
| **Spotlight select** | One camera live, full screen. Left and right go to the camera before or after. |
| **Spotlight on motion** | The grid until a camera sees motion, then that camera live until 30 seconds after its motion stops, then the grid again. If two cameras see motion, the newest wins. |
| **Rotate** | Each selected camera (or each included one, when none are selected) live in turn, 10 seconds each. Motion interrupts it the same way, then it carries on. |

From any grid, choosing a camera puts it live in the spotlight; Back returns to the grid. It opens on the view you used last, **Show all** the first time.

## The remote and touch

| Do | TV remote | Tablet or phone |
|---|---|---|
| Move between pictures | Arrows | Scroll |
| Spotlight a camera | OK | Tap |
| Select or unselect a camera | Hold OK | Long press |
| Next or previous camera in the spotlight | Right, left | The arrows on the picture |
| Turn the spotlight's sound on or off | OK | The speaker button on the picture |
| Choose the view | Menu (☰) | Touch the screen, then the views along the top |
| Back to the grid, then out | Back | Back |
| Talk to Lena | Her name, hold OK in the spotlight, the search button, or Menu | Her name, or the microphone button in the bar |

In a grid, holding OK selects a camera instead of talking to Lena. In the spotlight it talks to her, as everywhere else.

## Motion and sound

**Motion** is people, vehicles and the doorbell, from the sensors on the camera's own device. A camera that can't tell people apart uses its motion sensor.

**Sound** is off every time camera mode opens. In the spotlight, the speaker button (OK on a remote) turns it on, for a camera that has sound. It goes quiet while you talk with Lena.

The doorbell's ring comes from UniFi Protect's doorbell event, which needs the integration set up with a local Protect user (not "API key only").

## How it plays

- **Still pictures** come from Home Assistant's camera proxy, fetched by the app with its token, kept in memory only. Home Assistant scales each one to the size it's shown at (a grid tile, or the whole screen behind the spotlight), so a 4K camera doesn't send a full-size picture for a small tile. Each camera is fetched on its own: a picture appears as soon as it arrives, and a camera slow to answer doesn't hold up the others.
- **Live**: everything comes from Home Assistant, never from the cameras, so cameras on their own network (a VLAN only Home Assistant can reach) work without changing it. Three ways, each tried when the one before gives no picture:
  1. Home Assistant's own **WebRTC** stream (its built-in go2rtc), in a small page inside the app; not on a TV, where a page's video can stay black. The app does every message to Home Assistant, so the page never holds the token. The picture runs about a quarter of a second behind, which keeps it smooth over Wi-Fi when a few packets arrive late. It has 12 seconds to draw a picture.
  2. Home Assistant's **HLS** stream, played by Android's own video decoding (Google's Media3 player) from Home Assistant's own address. So it works when only that address can be reached (Home Assistant behind Traefik or another reverse proxy, with no other port open), and with H.265 (UniFi Protect's **Enhanced encoding**) on any device that decodes it, as nearly all do. It stays a few seconds behind. 45 seconds to draw a picture: Home Assistant answers only once its stream from the camera has two pieces of video ready, and a stream that isn't preloaded takes a while to start.
  3. Home Assistant's **picture stream** (MJPEG, `/api/camera_proxy_stream`), read by the app with its token: still pictures one after another, but it works wherever still pictures do. The spotlight says **Live, picture by picture**.

  If none gives a picture, the spotlight keeps showing still pictures and says so. **Live** shows only once a picture is there: for HLS the app looks at the video itself, and one that plays but stays black moves on to the next way. If a live picture stops while you watch, the spotlight goes back to **Connecting…** over a still picture while the next way is tried. A camera starts at the way that last drew its video (WebRTC or HLS), remembered on each device for a day, rather than waiting through the ones that fail every time camera mode opens. If it fails, the others are tried after it, and if none works the camera starts from the top next time. The picture stream is never remembered, so a camera gets its video back as soon as there is any. When a camera has no live video, the app's log (Settings → Software version → Logs) has one line for it with each way's reason (while Home Assistant can't be reached at all, its one "Can't reach Home Assistant" entry says so instead); Android's log (`adb logcat -s Lena/Cameras`) has every way that failed, even when the next one worked.
- **Motion**: one subscription to the included cameras' sensors and events, while camera mode is open.
- **If the live picture is slow to start** (Connecting… for a long time, then a picture that lags behind), it's on HLS. In Home Assistant, the camera's entity settings have **Preload stream**: turn it on, so its stream is already running when camera mode asks. For less delay the device must reach WebRTC (below), and the camera must send H.264: with UniFi Protect, turn **Enhanced encoding** (H.265) off in the camera's settings.
- **Home Assistant behind a reverse proxy** (Traefik, nginx, Caddy) with only its address open: WebRTC can't work there, because its video doesn't travel over that address but straight from the machine Home Assistant runs on, on go2rtc's own ports. Each camera tries WebRTC once a day, gives up after 12 seconds and plays over HLS through the address the app already uses; nothing needs opening. (Only if you want WebRTC's lower delay: the devices must reach go2rtc's WebRTC port on Home Assistant's machine, which means opening a port; HLS is the way that needs none.)
- **If the spotlight says "Live, picture by picture"**, there was no video; the app's log (Settings → Software version → Logs) says why for each camera, in its "has no live video" line ("HLS: HTTP 404 Not Found", "HLS: no picture within 45 s", "HLS: this device can't play the camera's video"). In Home Assistant, the camera's entity must offer a stream (UniFi Protect: the channel's RTSPS stream turned on in Protect, and **Disable the RTSP stream** off in the integration's options).
- **If a camera's still pictures fail** ("GET /api/camera_proxy/camera.… failed: HTTP 500 Internal Server Error" in the app's log), Home Assistant couldn't get a snapshot of it: its own camera card shows no picture either, even if its live stream plays. With UniFi Protect, check that the camera is connected in Protect and that the local Protect user Home Assistant signs in with may view it (a camera adopted after the user's role was set up may not be covered); Home Assistant's log (filter "unifiprotect") has the reason. The picture stream (way 3) uses the same snapshots, so it fails too; WebRTC and HLS don't need them.
- Only one camera plays live at a time, which a TV box handles comfortably.
- **If the connection ends** (Home Assistant restarting, the Wi-Fi dropping), camera mode connects again by itself, after 2, 5, 10 and then 30 seconds, or as soon as the network comes back. The view, the cameras you selected and the last pictures stay on screen meanwhile, with a line saying it's connecting again. If the live picture's page crashes, a new one takes its place.
