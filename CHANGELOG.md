# Changelog

## v4.0.0 (beta, not released)

### New

**Remote Connection (XBee).** The Connection tab now has two link types. Direct
Connection (USB) works as before. Remote Connection expects a ground XBee in API mode
(`KestrelSAT_ground_profile_2014.xpro`, 115200 baud), wraps what you send in XBee frames,
and unwraps what arrives. Every packet comes with its own signal strength. On connecting,
the app reads the ground XBee's settings and says so if the wrong profile is loaded.

**KestrelSAT `$` lines.** Both link types understand the numbered, checksummed lines
described in `05b_lab-code/PROTOCOL.md` in the course repository. Test points (`$TP`) go to
the plots by name. Plain `name:value` lines still work as before.

**Link status.** The status bar shows whether KestrelSAT is alive, the last signal
strength, and how many lines arrived, were lost, or were damaged. Heartbeats are hidden
from the monitor unless "Show heartbeats" is on; they are always written to the log file.

**Command check.** When KestrelSAT does not reply to a numbered command within 2 s, the
monitor says so and the Resend button sends it again. Older firmware that never sends
`$` lines is left alone.

**Remote TEST MODE.** TEST MODE with Remote Connection simulates KestrelSAT and both radios,
with signal strength and packet loss that depend on range. Send `1` for its menu, `40,1`
for a 100-packet burst, or `range,200` to move it 200 m away.

**Link Test tab.** Type the range, click Request Burst, and KestrelSAT sends 100 numbered
packets. The tab shows the RSSI statistics, a histogram, which packets were lost, and how
RSSI and loss change with range. Every test point is saved to CSV files in the `linktests`
folder. If the request is lost on the way up, Retry sends it again.

**Instructor radio controls.** Off by default, in Preferences. They change the transmit
power of KestrelSAT's XBee over the air and read how strongly it hears the ground.

**Data tables.** While logging is on, each kind of `$` line is also saved to its own CSV file
beside the log, with one column per field plus the PC time, sequence number and RSSI.

### Not available over Remote Connection

The Camera tab and ZMODEM file transfer, which need a USB connection.

## v3.3.0

### New

**Camera tab for the ArduCAM Mega.** Astro 331 Lab 5 previously sent students to Arducam's
own GUI tool for the imaging payload; the whole lab now runs inside the GCS. Take a
picture, pick the format, resolution and quality, watch the transfer with a progress bar
and ETA, and save. Preview mode streams frames for framing and coarse focus.

The viewer is built for what the lab actually measures. Fit, 1:1 and stepped zoom with
drag-to-pan, because a 2048x1536 resolution chart fitted to an 800px window has thrown
away most of the pixels being measured, and a two-click ruler that reports the distance
between points in image pixels - which is how you read off the finest line pair the
camera still resolves.

**Focus assist.** Every capture is scored by Laplacian variance over a fixed 512x512
block of native pixels, shown with a session history bar that highlights the best. Task 5
asks students to rotate the lens and retake until focus stops improving; this turns that
into a number going up. Readings are only comparable at the same distance, resolution and
lighting, and the tab says so.

**Capture bookkeeping.** A thumbnail strip of the session's images, a distance field that
feeds the default filename as the lab requires, and optional auto-save of every capture
into `captures/`. A saved JPEG is written byte for byte as it arrived from the camera, so
nothing is re-encoded.

The resolution list comes from the module's own `supportResolution` bitmask, so a 3MP
camera is never offered a resolution it cannot produce. Camera Info reports the module,
its limits and the firmware and SDK versions.

TEST MODE synthesises a resolution-chart frame and feeds it through the real codec and
parser, so the tab - and the whole lab workflow - can be rehearsed without hardware.

**Preview keeps up with a fast link.** The RP2040 Adalogger's Lab 5 firmware now sends
over native USB with no per-byte delay, and preview frames arrived faster than the tab
could decode, score, draw and thumbnail every one on the GUI thread, so the picture fell
further and further behind. Preview now draws only the newest frame, at most about ten a
second (slower if drawing takes longer), and skips the rest. Preview frames no longer fill
the capture strip; the last one joins it when preview stops, so it can still be saved, and
auto-save writes that one frame instead of every frame. The sharpness bars show the live
preview readings while it runs. Preview always decodes as JPEG, which is what the firmware
streams, whatever the still format is set to. Frames reach the viewer as raw PPM instead of
PNG, about four times cheaper, which also speeds up redraws after zooming and panning.

**Delete pictures from the history strip.** Each thumbnail has a small x in its corner that
removes it at once, and a Clear all button removes the lot after a confirmation. Deleting
only drops the in-memory copy: files already saved to disk are never touched, so a stray
click cannot destroy a lab record. If the picture on screen is deleted, the viewer moves to
the next one along, or empties if none are left; a live preview frame is left alone.

**Stop Preview no longer leaves the tab stuck.** The firmware sends each preview frame a
few hundred bytes at a time between command checks, so Stop usually lands mid-frame, and
`stop_preivew()` sends its end marker and "streamoff" reply where the rest of the image
should have been. The parser trusted the frame's declared length, read the reply as image
data, and waited forever for the remainder. That left preview "running" and every later
Take Picture or Start Preview refused with "wait for the current capture to finish".
While preview runs, the parser now recognises that sequence inside a frame (it cannot
occur in JPEG data), drops the partial frame and reads the reply. As a backstop, if no
reply arrives within 3 seconds of Stop, the tab stops anyway and clears the half-read
frame.

The reader thread no longer sleeps between reads while the link is busy (a read of 512
bytes or more), and on Windows asks for a 1 MB driver receive buffer instead of the 4 KB
default. A 115200 board never fills 512 bytes in one 10 ms poll, so it is read exactly as
before.

**Camera tab notes match the RP2040.** The banner, capture-time estimate, Preview tooltip,
error messages and README no longer assume a 115200 link. They now say that the RP2040
Adalogger's native USB ignores the baud rate and takes a couple of seconds or less for a
full-resolution JPEG, while the ESP32 Thing Plus still needs 115200 and still takes 30-50
seconds. The "connected at the wrong baud" warning is skipped when the port is a native-USB
board (Adafruit or Raspberry Pi USB vendor ID). The "Preview resolution" question before a
preview larger than 640x480 is gone; full-resolution preview runs at about one frame a
second on the RP2040.

### Notes

No change to the MCU. The same PlatformIO sketch still works with Arducam's GUI tool, so
Task 2 of the lab handout stands as written. On the ESP32 Thing Plus, at 115200 the
firmware's UART write adds 12 us per byte, giving about 10 kB/s, so a full-resolution JPEG
takes 30-50 seconds and preview runs near one frame a second. The README documents an optional firmware patch for
instructors who want that faster.

The camera parser runs inside the existing receive pump and hands back whatever was not
camera traffic, so the monitor and the plots keep working during a capture rather than
being locked out the way a ZMODEM transfer locks them out. This is also a correctness
matter: a JPEG can contain ZMODEM's receive offer, and image bytes reaching the monitor
could otherwise start a file transfer in the middle of a capture.

No new dependencies. `numpy` is now listed explicitly in `requirements.txt`, but it was
already installed as a pyqtgraph dependency.

## v3.2.0

### New

**Multiple plots.** The Plot tab is now `Plot 1`, with a `+` tab beside it that adds
`Plot 2`, `Plot 3`, and so on - each with its own pop-out window titled "Serial Plot N".

Every plot is configured independently: its own delimiter, buffer and plot sizes, x-axis
selection, axis labels, title, and per-channel colours, names and visibility. Pausing or
clearing one plot leaves the others alone, and sample numbering is per plot so clearing
one does not shift another's x-axis. All plots parse every incoming line themselves, so
by default they show the same data - what differs is how each is set up to display it.

"Remove This Plot" closes one and renumbers the rest; the last plot cannot be removed.
Up to 12 plots. With four plots open the receive path still sustains ~80,000 lines/s.

**Ctrl+T inserts a Notepad timestamp**, from any tab - it switches to the Notepad so the
stamp is never added somewhere you cannot see. The button now reads
"Insert Timestamp (Ctrl+T)".

**"Show echo"** next to Add carriage return, on by default: turn it off to stop sent data
from being echoed into the Serial Monitor display (and log file, if logging).

### Fixed

**Parts of the interface could become permanently unreachable when the window was
resized.** Measured, not theorised - each of these was reproduced by driving the real
window and reading widget geometry.

- **"Serial Monitor Controls" disappeared after an 80px drag.** Shrinking the window
  from 780px to 700px tall collapsed it to 3px; by 560px the whole "Send Data" row -
  entry, Send button and the option checkboxes - was gone too. Tk's packer allocates
  cavity space in *packing order*, and both rows were packed after the serial monitor's
  `expand=True`, so they were handed the leftovers, which reached zero. They are now
  reserved before the monitor, which absorbs the shrinking instead - it has its own
  scrollbar, so it loses nothing. Both rows now hold their full height down to 300px.
- **The Plot tab's rightmost controls could not be reached at all.** Below ~600px wide
  the "Show Line" toggle and dot-size spinbox were clipped, and the tab scrolled only
  vertically. The scroll region now scrolls horizontally as well. The "Plot Settings"
  panel is naturally 1000px wide, so its Apply and Clear Buffer buttons were previously
  off the right edge even at the default 800px window; they now scroll into view.
- **The window could open larger than the display.** On a 1080p laptop at 150% Windows
  scaling the scaled default became 1200x1170 against a work area of roughly 1040px, so
  the bottom sat below the screen edge before the user touched anything. The launch size
  is now clamped to the work area, and a minimum window size is computed from the rows
  that must stay visible - capped against the display, since a minimum bigger than the
  screen could not be dragged back into range.
- **Modal dialogs could become impossible to dismiss.** Preferences was non-resizable and
  modal with no Escape binding, so at high display scale a Close button below the screen
  edge left no way out but killing the process. Every dialog now closes on Escape, is
  resizable, and is clamped on-screen. Preferences scrolls, Serial Configuration sizes to
  its content instead of a fixed 220x150, and the transfer progress bar is scaled rather
  than a fixed 320px.
- **Removing a plot tab could silently create a replacement.** Destroying a tab moves the
  notebook selection, and when it landed on `+` that was treated as a click - so tearing
  a plot down spawned a new one, including while closing the app.

Scroll regions are now one reusable widget, and the mouse wheel is routed once for the
whole window rather than each region grabbing it: two regions using the old
`bind_all`/`unbind_all` pattern would have deleted each other's binding, and a wheel over
the serial monitor would have scrolled both the monitor and the panel around it.

### Under the hood

The ~1,400 lines of per-plot logic moved out of `SerialGUI` into a `PlotTab` class in
`kestrelsat/plotting.py`, so plot state is per instance rather than per application.

## v3.1.0

The headline features are ZMODEM file transfer, high-DPI support and selectable
themes. Underneath, a code review turned up two bugs that were silently costing
data, and the receive path is now roughly 20x faster.

### New

**ZMODEM file transfer.** Files can be sent and received over the same serial
connection the telemetry uses, so a board with a ZMODEM-capable bootloader or
shell can be loaded and read back without a second cable.

- `File → Send File (ZMODEM)…` and `File → Receive File (ZMODEM)…`
- Automatic downloads: when the connected device offers a file (for example by
  running `sz`), the app spots it in the incoming stream and receives into
  `downloads/` without being asked
- Progress dialog with filename, byte count, percentage and Cancel
- Interoperable with the standard tools — tested directly against `sz` and `rz`
  in both directions, at sizes from 1 byte to 60 KB, with payloads full of bytes
  that require protocol escaping
- Turn it off under `Options → Preferences → File Transfer` (on by default)

**High-DPI support.** The interface now scales itself so text stays readable on
4K displays. `Options → Preferences → Display Scale` shows what was detected and
lets you override it from 100% to 250%. Two distinct cases are handled: Windows
display scaling at 125/150/200% (the app declares DPI awareness, so Windows stops
bitmap-stretching it and text is drawn crisply), and a 4K panel running at 100%
scaling, where Windows reports a normal 96 DPI but the pixels are physically tiny.

**Appearance themes.** Dark (Mission Control), Light, and High Contrast, selectable
from `Options → Appearance` or Preferences, applied instantly and remembered
between sessions. High Contrast is black-on-white with heavy borders and thicker
plot traces, for reading the screen outdoors. The theme covers the plot window
too — background, axes, grid, legend and default trace colours — while a colour
you pick for a channel yourself is left alone.

**Notepad tab** for keeping notes alongside a session, a **Change Appearance**
button for cycling themes from the toolbar, and an **X-axis width lock** on the
Plot tab.

### Fixed

- **TEST MODE produced no plot data at all.** The simulated telemetry was
  terminated with a literal backslash-n rather than a newline, so no line was
  ever completed: no channels appeared, and the unparsed data accumulated in
  memory at about 1.5 MB/hour. Only the status messages, which take a different
  path, made it look alive.
- **The Tab delimiter never matched.** Same class of bug — a literal backslash-t —
  so selecting "Tab" made every line parse as a single field, with no error shown.
- **The app could become impossible to close.** Closing the serial port was
  unguarded, and that call routinely fails when a USB adapter is unplugged, which
  is the most common reason for disconnecting at all. The exception left the UI
  wedged and stopped the window from being destroyed.
- **Reconnecting could leave two reader threads on one port**, interleaving
  telemetry, because the stop signal was shared between connections.
- **Tooltips on buttons raised an error instead of appearing.**
- Recurring timers were never cancelled at shutdown; the plot window is now closed
  before the interpreter tears down; a malformed line can no longer create
  thousands of channel rows and lock up the interface; and per-channel Tk
  variables are released when channels are cleared instead of leaking.
- The plot legend no longer resurrects hidden channels when another is renamed,
  and no longer loses its theme colours after Clear Plot Data.

### Performance

Measured with `tests/bench.py`:

| | before | after |
|---|---|---|
| Receive path | 4,866 lines/s | 110,075 lines/s |
| Redraw (8 channels × 1000 samples) | 14.79 ms/frame | 2.85 ms/frame |

The reader thread was handing data to the GUI in a way that blocked it until the
interface finished redrawing, so a slow UI directly caused dropped samples. It now
uses a queue drained on the main thread. The serial monitor is also capped at
5,000 lines — nothing trimmed it before, so a long session accumulated hundreds of
thousands of lines in a widget that degrades badly — and writes are batched per
chunk rather than per line.

### Under the hood

- `serial_gui.py` was a single 2,900-line file; it is now a `kestrelsat` package
  with the themes, theming, scaling, channel model and ZMODEM protocol separated
  out. `serial_gui.py` remains the entry point, so the build is unaffected.
- Per-channel state was spread across sixteen parallel dictionaries and
  dynamically-named attributes; it is now one `Channel` record.
- A test suite: seven suites covering themes and contrast ratios, the crash
  regressions above, display scaling, the ZMODEM protocol and its interoperability,
  and the UI. Run with `python tests/run_all.py`.
- The repository tracked 12,503 files, of which 12,486 were build output and a
  checked-in virtualenv. Those are now ignored.
- Releases are built by GitHub Actions on a Windows runner and the executable is
  attached automatically, since PyInstaller cannot cross-compile.

### Upgrading

Settings from v3.0.0 are read as-is; the new `theme`, `ui_scale` and
`zmodem_enabled` keys take their defaults on first run. `serial_gui_settings.json`
is no longer tracked in the repository — see `serial_gui_settings.example.json`.

Python 3.10 or newer is required (the pinned `pyqtgraph` needs it).

## v3.0.0

Icon and splash screen, port list sorted highest-COM-first, a redesigned Plot tab
with the whole tab scrollable and the controls pinned to a bottom bar, and a
revised TEST MODE signal.
