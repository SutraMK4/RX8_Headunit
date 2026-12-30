# RX-8 Head Unit — Project Instructions for Claude

Read this first. It reflects the decisions as of 3 Nov 2026 and supersedes
the June 2026 version (Pi 5 8 GB + NVMe, DSI screen, Mausberry PSU and
OpenAuto Pro are all **no longer the plan**).

## Who and how we work

- Owner: Roger Suter. Claude acts as technical lead: architecture, hardware
  selection, wiring, integration, documentation.
- Deliver complete, runnable files, not fragments. Keep `README.md` and this
  file in sync with the code whenever behaviour or structure changes.
- Roger does the visual design pass himself (`core/theme.py`, screen
  layouts). Claude handles technical scaffolding and integration.
- Roger is new to git: give explicit, copy-pasteable commands for Windows
  PowerShell and Raspberry Pi OS.
- Do not state hardware facts from memory. If unsure, say so and put it on
  the verification backlog below.

## Goal

Replace the factory 7" tilt/pop-out nav unit in a **2004 Mazda RX-8 Grand
Touring** (yellow, 6-port 238 hp, 6-speed manual) with a Raspberry Pi 5 and a
7" touchscreen:

- Live OBD-II gauges
- Android Auto (LIVI) as the main nav and audio source when the phone
  (Android) is connected
- Offline navigation fallback: Organic Maps, Switzerland map
- Audio/source UI and settings
- Keep the Bose amp (Metra 70-7552), steering wheel controls and the factory
  tilt mechanism
- Offline-first: no SIM, no reliance on internet

## Hardware (decided, not yet ordered)

| Part | Choice | Notes |
|---|---|---|
| SBC | Raspberry Pi 5, 4 GB | 8 GB unnecessary |
| Storage | Transcend ESD320A 500 GB USB SSD | Via the hub. NVMe HAT ruled out |
| Display | Waveshare 7" HDMI IPS 1024×600, capacitive | HDMI video + USB touch |
| OBD | OBDLink SX (USB, STN chip) | OBD-II port under dash, driver side |
| GPS | GlobalSat BU-353-S4 USB puck | gpsd on the Pi |
| USB hub | Anker 4-port powered | Own 12V→5V 3 A supply |
| Pi power | 12V→5V 5 A buck, USB-C | **Product not chosen**, see backlog |
| Audio | Metra 70-7552 Bose retention harness | |
| Steering controls | PAC SWI-RC | **Approach unverified**, see backlog |
| Tilt motor | Factory mechanism, buttons and factory screen board stay | No L298N, no Pi wiring (29 Dec 2026: works from the dash buttons). To test: still moves with the nav computer unplugged? |

Power: one ignition-switched 12V tap (add-a-fuse) feeding two separate buck
converters, one for the Pi, one for the hub. Data: HDMI to screen, screen
USB touch back to the Pi, one USB 3.0 cable Pi→hub; hub carries SSD,
OBDLink SX and GPS.

Car data (scan + first drive, 5 Nov 2026): CAN 11-bit 500k, 90 commands,
29 live values — all documented in `RX8_OBD_PIDS.md`. Throttle gauge uses
RELATIVE_THROTTLE_POS (raw THROTTLE_POS idles at ~12 %). Catalyst temp is
parked as a later service metric. Fuel level needs ~60 s smoothing.

Current adapter for testing (Nov 2026): a cheap USB ELM327 v2.1 clone
(USB VID:PID 4C4A:4155, COM5 on the desktop). Answers at 38400 baud; python-obd
auto baud detection fails on it, so config `obd.baud` / logger `--baud 38400`.
The ELM chip is powered by the car's OBD socket, not USB.

## Software stack

| Layer | Technology |
|---|---|
| UI | Python 3 + PyQt5 |
| OBD | python-obd (`obd.Async`) via `core/data_sources.py` |
| Android Auto | LIVI (f-io/LIVI), AppImage, `setup/install_android_auto.sh`. Not OpenDash: old, built from source |
| Offline nav | Organic Maps (Flatpak) launched as a subprocess |
| Switching | `core/external_app.py`: wlrctl + edge tab. Programs keep running in the background |
| GPS | gpsd + gpsd-py3; Organic Maps gets it through `rx8-nmea.service` and geoclue (`setup/install_gps.sh`) |
| Config | JSON at `~/.rx8_headunit/config.json` |
| GPIO | ignition sense: `setup/ignition.py`. Tilt: not on the Pi |

### Dev environment

- Master copy: `F:\VM_STUFF\RX8_Code` on the desktop, pushed to the
  private GitHub repo `SutraMK4/RX8_Headunit`. Other machines clone from
  GitHub.
- The app runs directly on Windows (`py main.py`) and in the VirtualBox VM
  (Raspberry Pi Desktop, Bullseye i386; VM at `F:\VM_STUFF\MAZDA RX8 HeadUnit\`,
  shared folder mounted with `sudo mount -t vboxsf RX8_Code /media/RX8_Code`).
- Target is a 64-bit Pi 5 on Bookworm: bench-test on the real Pi early.

## Code structure

```
main.py                 AppState → DataManager → MainWindow, starts data
obd_gauges.py           GaugeWidget; set_value(None) shows N/A
core/app_state.py       config (deep-copied defaults), get()/set(), save
core/data_sources.py    SimulatedSource, LiveSource, EmulatorSource, ReplaySource
core/data_manager.py    one active source; values_updated / status_changed
core/diagnostics.py     logging, timed(), record_error(), UI-stall watchdog
core/event_store.py     SQLite events.db: distinct events, sessions, metrics
core/oil_sensors.py     OilSensorSource: oil temp (NTC) + pressure (ratiometric) via ADS1115
core/gps.py             gpsd reader in a daemon thread (fix_changed signal)
core/theme.py           design constants (SCREEN_W/H = 1024×600)
screens/*.py            home, gauges, navigation, audio, settings, main window
screens/debug_panel.py  debug window: metrics, UI stalls, errors, log (D key)
tools/obd_logger.py     scan supported PIDs, record CSV for replay
tools/run_emulator.py   ELM327-emulator launcher with Windows disconnect fix
samples/                small CSV recorded from ELM327-emulator
```

### Layout v2 and the Figma workflow

- Layout is chosen at start: config `display.layout` ("v1" default, "v2", "v3") or
  `py main.py --layout v2`. `MainWindow` picks `HomeScreenV2` + `NavBarV2`
  for v2; other screens are still v1.
- v3 "Ops console" is the direction Roger chose (Dec 2026), all five screens:
  `console_screen.py` (gauges, bottom bar), `console_home.py`, `console_map.py`,
  `console_audio.py`, `console_settings.py`, shared parts in
  `console_widgets.py`. Map and settings inherit their logic from the v1
  screens, so change behaviour there. Gauge limits come from `GAUGE_CONFIGS`.
  Sound: phone -> Bluetooth -> Pi (PipeWire) -> HDMI -> display's 3.5 mm jack ->
  GTA adapter's AUX -> factory radio, which stays. `core/bt_audio.py` controls
  it through busctl, wpctl and bluetoothctl.
  Controls without a function (map search, RECALC, NORTH, playback,
  brightness, timeout, ...) are left out until something is behind them.
- Car test 30 Dec 2026: OBD live through the clone (`usb-Jieli...`, 38400), GPS is a
  u-blox 7 with a 3D fix, tilt button works only with the key in. The GTA adapter runs
  as external changer (radio shows EX); a beep once per second in step with the radio's
  time counter = its data line leaking into the sound, not caused by the Pi.
- The factory screen closes by itself when the key is taken out, so it moves on every
  drive. The mount must allow the full travel: display thickness, plugs (HDMI and USB
  stick out at the side), cable slack and bend radius. The Pi stays off the moving part.
- Key off: `rx8-ignition` writes /run/rx8-ignition/state, `core/key_off.py` covers the
  screen after 2 s and switches the display off with `wlopm`.
- Clock: chrony takes the time from gpsd (`setup/install_clock.sh`).
- OBD polling: `_Poller` in `core/data_sources.py` (RPM every second question, clone
  needs ~0.4 s each); one port user at a time (`_port_thread`); reconnects by itself.
- Car radio: AUDIO > CAR RADIO pairs the GTA. Update: SETTINGS > SYSTEM > UPDATE
  runs `setup/update.sh` (fast-forward only) and `setup/restart.sh`.
- Ignition shutdown: `setup/ignition.py` as system service `rx8-ignition`, GPIO17,
  the Pi holds its own power on through GPIO27 and a hold relay (no timer relay),
  plan in `docs/POWER_PLAN.md`.
- Pi setup: `setup/install_pi.sh` (once), `setup/start.sh` (autostart).
- Figma source: file `CBKo9oyYbDV1pKuGCFEcy5`, frame `2:2` "RX-8 · Night
  drive startup" (1440 × 960). Roger is on Figma Starter with a View seat:
  **6 MCP read calls per month**. Use one `get_design_context` per frame
  (includes screenshot); avoid extra reads.
- The cloud workspace cannot download from figma.com. Put the asset ids in
  `tools/fetch_figma_assets.py`, Roger runs it, then stage the SVGs from
  `assets/<screen>/` via the device bridge. Links expire after 7 days.
- `core/theme.py` v2 section: colours from Figma, `v2px()` scales Figma px
  by 1024/1440, `v2text()` keeps small text ≥ 10 px. Code in
  `home_screen_v2.py` keeps the original Figma coordinates so it can be
  compared with the design.
- The global QSS sets `font-family` on every QLabel, which overrides
  `setFont()`. v2 labels use `v2_widgets.label_style()` (names the family).
- Fonts are bundled (`core/fonts.py`, `assets/fonts/`). Orbitron Bold is
  the League of Moveable Type static file (Qt 5 cannot pick a weight from
  the variable font); its ascent differs, `Canvas.label` corrects baseline.
- Frame 1440 × 960 does not fit 1024 × 600 at one scale: tiles are drawn
  108 instead of 120 Figma px high. Ask Roger to design at 1024 × 600.

### Diagnostics and the UI-thread rule

- **Never block the UI thread** with network, serial, subprocess or file
  waits. Use a daemon thread and a Qt signal (pattern: `core/gps.py`,
  `_ConnectWorker` and `LiveSource._close` in `core/data_sources.py`).
  History: gpsd was polled on the UI thread every 2 s; on Windows a refused
  connection takes ~1 s, so the UI froze periodically. Closing the OBD
  connection also blocked the UI ~0.4 s. Both moved to background threads.
- Wrap anything worth measuring in `with timed("area.action"):` and call
  `record_error("area.action", e)` in except blocks. Metrics record the
  thread; slow UI-thread work shows red in the debug panel.
- `diagnostics.install()` sets `sys.excepthook` / `threading.excepthook`:
  uncaught exceptions are logged with stack and the app keeps running.
- The stall watchdog (250 ms, config `debug.stall_ms`) records the UI
  thread's stack during every freeze. Ask Roger for COPY REPORT from the
  debug panel when he reports lag or errors.
- Records: `~/.rx8_headunit/events.db` is the long-term history: one row
  per *distinct* WARNING+ event (fingerprint = level + logger + message with
  numbers replaced by # + last stack frame), with count / sessions / first
  and last seen / stack. Sessions table has `clean_exit`; a cut-off session
  is reported at next start (with faulthandler crash dump if any). Metrics
  per session are stored at clean exit. Retention 90 days.
- Text log `logs/headunit.log` is short-term: new file per session, last 3
  sessions kept, RepeatFilter suppresses >3 identical messages per minute.
  Ask Roger for EXPORT CSV (EVENTS tab) or COPY REPORT when debugging.
- python-obd adds its own console handler (double printing);
  `adopt_obd_logger()` removes it after `import obd`. pint's "Redefining"
  warnings are silenced.
- `py main.py --debug` = verbose + panel open.

### Data layer contract

- `DataManager` (on `state.data`) emits `values_updated(dict)` with
  `{python-obd command name: float | None}` and
  `status_changed(kind, status, detail)`.
- `None` = not available. Gauges show N/A; never substitute fake values
  when a real source is selected.
- `LiveSource` connects in a daemon thread, then `watch()`es every supported
  command before `start()`. Querying an un-watched command on `obd.Async`
  returns an empty response (this was the original bug).
- Emulator over TCP needs a fixed baudrate (38400); python-obd cannot
  detect one on a socket. `EmulatorSource` does this.
- Start the emulator with `tools/run_emulator.py`, not plain `elm -n 35000`.
  ELM327-emulator only handles ConnectionResetError; on Windows a client
  disconnect is ConnectionAbortedError (WinError 10053), after which plain
  `elm` loops on that error and never accepts another client. Plain `elm`
  also writes a DEBUG trace of every request (~2,600 lines/min) to `elm.log`
  in the current folder; the launcher logs WARNING+ to
  `~/.rx8_headunit/logs/emulator.log` instead (`--emu-verbose` for DEBUG).
- `state.obd_status` is a short summary for the home screen
  (simulated / live / emulator / replay / connecting / error / stopped).
- Add a gauge: append to `GAUGE_CONFIGS` with a `key`; nothing else needed.

## Screen status

| Screen | Status |
|---|---|
| Home | Working. v2 layout from Figma (switch in Settings → Display) |
| Gauges | Working with all four sources (tested against ELM327-emulator) |
| Navigation | Launches Organic Maps, gpsd in background thread, NO FIX fallback. RECALC/NORTH stubs |
| Audio | Skeleton: TODO stubs for OpenDash, volume, source switching, playback |
| Settings | Working. Data source section; brightness is a TODO |

## Decisions and ruled out

- OpenAuto Pro: ruled out (vendor acquired, product discontinued) → OpenDash.
- NVMe HAT: ruled out (wrong form factor for the drive, no real gain).
- Tile server / QWebEngineView map: ruled out for now; Organic Maps subprocess
  is the fallback, Android Auto is the main nav.
- Pi 5 4 GB is sufficient.
- Live OBD failure shows errors and N/A; it does not silently fall back to
  simulation.

## Verification backlog (do not treat as fact)

1. **PAC SWI-RC → Pi.** The SWI-RC makes an aftermarket-stereo remote signal;
   it is not a USB/serial device and the Pi has no analog input. Likely
   alternative: read the RX-8 steering wheel resistor ladder via an ADC
   (e.g. ADS1115 over I²C). Check the SWI-RC manual and RX-8 SWC wiring first.
2. **Graceful shutdown.** Hard power cut on an SSD-booted Pi risks
   corruption. Needs ignition-sense GPIO + hold-up (supercap / small UPS /
   delay) or a read-only root. Decide ACC vs IGN vs constant + sense.
3. **Pi power supply product.** Pick a real product from its datasheet:
   wide 12V input with automotive surge tolerance, 5V ≥ 5 A, Pi 5 connection.
4. **Display config.** Legacy `hdmi_group/hdmi_mode/hdmi_cvt` is probably
   ignored on Pi 5 Bookworm; likely `video=HDMI-A-1:1024x600@60` in
   `cmdline.txt`. Check the Waveshare model's own instructions.
5. **LIVI on the Pi**: installer and window switching written, not yet tried
   on the Pi. Start wired; wireless Android Auto takes over the Pi's Wi-Fi.
6. **Organic Maps position**: gpsd -> geoclue checked on a PC with simulated
   GPS; geoclue -> Organic Maps (desktop portal) not yet tried on the Pi.
7. **Serial port naming.** Use `/dev/serial/by-id/` or udev rules for the
   OBDLink SX and GPS, never "ttyUSB0 comes first".
8. **RX-8 factory GPS antenna connector**: unverified, ignore until the puck
   has been tested in the car.
9. **Oil temp over OBD (PID 0x5C)**: RESOLVED 5 Nov 2026 — not supported. The
   2004–08 RX-8 has no factory oil temp sensor, and the S1 dash oil pressure
   gauge is switch-driven. Decided: aftermarket NTC temp sender + ratiometric
   0.5–4.5 V pressure transducer → one ADS1115 (I²C) → `core/oil_sensors.py`,
   merged over the main source by DataManager. Plan: `RX8_OIL_SENSORS_PLAN.md`.
   Low-pressure warning: Roger's MX-5 method (warm-idle baseline; MX-5 sits
   1.8–2.2 bar) — RX-8 baseline must be measured first. Rejected: Arduino+MCP2515
   broadcasting frames onto the car's CAN bus (risk to ECU/ABS/EPS bus).
   Later idea: listen-only CAN HAT for fast native data (needs RX-8 CAN IDs).
10. **VM vs target.** VM is 32-bit x86 Bullseye; target is 64-bit Bookworm.

## Project plan

**Phase 0 — dev environment.** Done on the desktop. Laptop: re-clone from
GitHub, install Python from python.org (tick "Add to PATH"),
`py -m pip install -r requirements.txt`.

**Phase 1 — OBD pipeline.** Done: data-source layer, emulator test, N/A
handling, replay, logger. Remaining: run `obd_logger.py scan` and record
idle + drive logs in the RX-8; decide which gauges stay based on the scan.

**Phase 2 — software.** Audio screen (OpenDash launcher, same subprocess
pattern as navigation, source switching); settings brightness and GPS port by
`/dev/serial/by-id/`; navigation install on the Pi; systemd autostart;
graceful shutdown on ignition-off.

**Phase 3 — procurement.** Resolve backlog items 1–3 first, then order.

**Phase 4 — bench bring-up on the Pi.** Bookworm 64-bit on the SSD, display
config, gpsd, OBDLink, Organic Maps, LIVI.

**Phase 5 — car install.** Fuse tap and power, ignition sense, SWC
interface, tilt motor, GPS placement, Bose harness, mounting.

**Phase 6 — polish.** Roger's design pass, real-world testing.

## Open questions for Roger

- 12V source: ACC, IGN, or constant + ignition sense?
- Keep factory steering wheel controls via an ADC instead of the PAC unit?
- Physical space: where do the Pi and hub sit, how much depth behind the screen?

## Known cosmetic debt

- Gauge tick labels clip at the bottom of the arc; unit labels overlap the
  bottom ticks (`obd_gauges.py`).
- Fullscreen checkbox in Settings has no visible box with the current style.
