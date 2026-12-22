# KestrelSAT Ground Control Station

A Python GUI for talking to serial devices and plotting their telemetry in real time.
Built for the USAFA ASTRO space systems engineering course.

The interface is tkinter/ttk; the plot opens in a separate PyQtGraph window for fast,
interactive rendering of live data.

## Features

- **Connection Management**: Connect and disconnect with a visual status indicator
- **Port Detection**: Automatic detection and listing of available serial ports
- **Flexible Configuration**: Baud rate, data bits, parity, and stop bits
- **Test Mode**: Generates synthetic telemetry so the app can be used without hardware
- **Real-time Data**: Live reception on a background thread, so the GUI stays responsive
- **Data Display Options**: Text or hexadecimal, optional timestamps, auto-scroll
- **Data Transmission**: Send text with optional line endings
- **Real-time Plotting**: Multi-channel plots with per-channel colours, thickness, dot
  size, custom names, and visibility toggles
- **Multiple Plots**: Add as many plot tabs as you need with `+`; each has its own
  window and is configured independently
- **Logging**: Continuous logging to file with a live file-size readout, plus one-shot
  display captures
- **Appearance Themes**: Dark, Light, and High Contrast, applied instantly without restarting
- **High-DPI Aware**: Scales itself to stay readable on 4K and other high-resolution displays
- **ZMODEM File Transfer**: Send and receive files over the same serial link, compatible with
  `sz`/`rz`, TeraTerm, minicom and other standard ZMODEM tools
- **Camera (ArduCAM Mega)**: Take pictures and preview over the same link, with a viewer that
  zooms to 1:1 and measures in image pixels, a per-capture sharpness score for focusing, and
  saving that records the distance in the filename
- **Status Bar**: Connection status and samples-per-second
- **Resize-safe**: a minimum window size plus scrollable panels, so no control
  can be pushed out of reach; Send Data and the monitor controls always stay visible

## Requirements

- Python 3.10 or newer (required by the pinned `pyqtgraph`)
- tkinter (bundled with the standard Windows and macOS Python installers; on Debian or
  Ubuntu install `python3-tk`)
- The packages in `requirements.txt`: `pyserial`, `pyqtgraph`, `PyQt5`

PyQtGraph and PyQt5 are only needed for the plot window. If they are missing the app still
starts and the serial monitor works; plotting is disabled with a warning on the console.

## Installation

1. Install the required dependencies:
```bash
pip install -r requirements.txt
```

2. Run the application:
```bash
python serial_gui.py
```

To list the serial ports visible to Python without launching the GUI:
```bash
python check_ports.py
```

## Usage

### Connecting to a Device

1. **Select Port**: Choose your device from the dropdown, or click "Refresh" to rescan.
   Choose `TEST MODE` to run against simulated data with no hardware attached.
2. **Configure Settings**: Set the baud rate, and use "Configure Serial Settings" for data
   bits, parity, and stop bits.
3. **Connect**: Click "Connect". Leave "Clear on Connect" enabled for a clean start.

### Direct or Remote Connection

- **Direct Connection (USB)**: the cable goes to KestrelSAT's microcontroller.
- **Remote Connection (XBee)**: the cable goes to the ground XBee, which must have
  `KestrelSAT_ground_profile_2014.xpro` loaded. KestrelSAT's own XBee needs
  `KestrelSAT_sat_profile_2014.xpro`, with the same PAN ID and channel.

The monitor, plots and logging work the same on both. The status bar shows KestrelSAT's
heartbeat and counts lost lines; over the XBee it also shows signal strength (RSSI). If a
numbered command gets no reply within 2 seconds, click **Resend**. The camera and ZMODEM
transfers need a Direct Connection.

To rehearse without hardware, choose Remote Connection with the `TEST MODE` port, connect,
and send `1` for the simulated KestrelSAT's menu.

### Link Test

The **Link Test** tab measures the radio link. It needs a Remote Connection.

1. Type the range in meters, and a note if something is special about this point.
2. Click **Request Burst**. KestrelSAT sends 100 numbered packets in 5 seconds.
3. Read the results: how many packets arrived, the mean and standard deviation of the
   RSSI, a histogram, and which packets were lost.
4. Move to the next range and repeat. The two lower charts show RSSI and loss against range.

If nothing comes back within 2 seconds, the request itself may have been lost. Click
**Retry** to ask again for the same point. **Stop** ends a burst early without keeping it.

After every point the results are saved to two files in the `linktests` folder:
`..._summary.csv` has one row per test point and `..._packets.csv` has one row per received
packet.

In TEST MODE the simulated KestrelSAT moves to whatever range you type.

**Instructor radio controls** (off by default, in Options > Preferences) lower the transmit
power of KestrelSAT's XBee over the air, so that a weak link can be shown inside a
classroom. The power returns to 4 when KestrelSAT loses power.

### Sending Data

1. Type your message in the "Send Data" field
2. Choose line ending options (newline/carriage return) if needed
3. Click "Send" or press Enter to transmit

### Receiving Data

- Received data appears in the Serial Monitor on the Connection tab
- Toggle between text and hex display
- Enable timestamps to see when each line arrived
- Auto-scroll keeps the newest data visible

### Plotting

Each **Plot** tab is one plot. "Show Plot Window" opens it in its own window, titled
"Serial Plot 1", "Serial Plot 2", and so on.

**Multiple plots.** The app starts with a single `Plot 1` tab and a `+` tab to its right.
Click `+` to add `Plot 2`, `Plot 3`, and so on, each with its own window. Every plot is
configured independently - its own delimiter, buffer sizes, axes, title, and per-channel
colours and visibility - so you can watch the same stream several different ways at once.

Every plot parses every incoming line itself, so all plots see the same data by default;
what differs is how each one is configured to show it. Clearing or pausing one plot leaves
the others untouched. "Remove This Plot" closes a plot and discards its data; the last
remaining plot cannot be removed.

1. **Data format**: send one sample per line as delimited values. Named channels work too,
   for example `Temp:25.5,Humidity:67`. Unnamed values are named `Ch1`, `Ch2`, ... by position.
2. **Delimiter**: comma, space, tab, or a custom character.
3. **Buffer Size** is how many samples are retained; **Plot Width** is how many are shown.
4. **X-Axis** can be the sample number or any detected channel, so you can plot one channel
   against another. Axis labels and the plot title can be overridden.
5. **Per-channel controls** appear as channels are detected: visibility, display name, line
   thickness, colour, dot size, and whether to draw the connecting line.
6. **Pause Plot** freezes the display while data keeps being collected. **Clear Plot Data**
   drops the channels and their settings; **Clear Buffer** keeps the channels and discards
   all but the most recent sample of each.

### Notepad

A scratch pad for notes taken alongside a session. **Insert Timestamp (Ctrl+T)** stamps the
current date and time at the cursor. The shortcut works from any tab and switches to the
Notepad so you can see the stamp land.

### Camera (ArduCAM Mega)

Drives an ArduCAM Mega SPI camera attached to the MCU, over the same serial link as
everything else. It speaks the stock Arducam protocol, so **no change to the MCU firmware
is needed** and the same board still works with Arducam's own GUI tool.

**Baud rate.** On the **RP2040 Adalogger** the board talks over its own (native) USB, so
the baud setting on the Connection tab is ignored and any value works. On the **ESP32
Thing Plus** the link goes through a USB-serial bridge chip at a fixed **115200 baud** -
connect at that rate or the camera will not answer. The tab shows a banner if the port is
closed, or if a board that is not native USB is connected at some other rate.

**Taking a picture.** Pick the format (JPEG unless you have a reason), the size and the
quality, then "Take Picture". The progress bar shows bytes received, rate and an estimate
of the time left; "Cancel" abandons the image. A full-resolution 2048x1536 JPEG takes **a
couple of seconds or less** on the RP2040 Adalogger, and **30-50 seconds** on the ESP32
Thing Plus - see [Why captures are slow on the Thing Plus](#why-captures-are-slow-on-the-thing-plus)
below.

The size list is built from the module's own reported capabilities, so a 3MP camera is
never offered a resolution it cannot produce. "Camera Info" shows the module, its exposure
and gain limits, and the firmware and SDK versions.

**Preview** streams frames continuously for framing and focus, at whatever size is picked.
On the RP2040 Adalogger, whose Lab 5 firmware sends over native USB, that is several frames
a second at 640x480 and still about one a second at full resolution. On the Thing Plus
(115200) it is roughly one frame a second at 320x240, so keep it small there. The viewer always shows
the newest frame and skips any that arrive faster than it can draw them (at most about ten a
second), so the picture never lags behind the camera. Zoom, pan and the ruler stay put while
it updates, and the sharpness bars show the last few seconds of frames, so you can turn the
lens and watch the bars climb. Only the last frame is kept in the strip when preview stops.

**The history strip** below the viewer holds the session's last 20 pictures; click one to
view it. The small **x** in a thumbnail's corner removes that picture straight away, and
**Clear all** removes every one after asking first. Both only remove pictures from the
strip: anything already saved to disk (by "Save Image..." or auto-save) stays where it is.
If the picture on screen is removed, the viewer moves to the next one along.

**Looking at the image.** "Fit" shows the whole frame; "1:1" shows one image pixel per
screen pixel, and `-`/`+` or the mouse wheel step the zoom. Drag to pan. Click two points
to measure the distance between them **in image pixels**, which is how you read off the
finest line pair the camera still resolves; right-click or "Clear ruler" resets it.

**Focus assist** scores each capture by Laplacian variance over a fixed 512x512 block of
native pixels and shows the session's readings as bars, with the best highlighted. Rotate
the lens, retake, and watch the number: higher is sharper. Because the block is a fixed
size in native pixels, successive shots are comparable - but only at the same distance,
resolution and lighting.

**Saving.** "Save Image..." defaults to the `captures/` folder and builds a filename from
the timestamp, the resolution and the **Distance** field, e.g.
`2026-09-15_143022_cam_2048x1536_1.0m.jpg`. A JPEG is written byte for byte as it came off
the camera, so nothing is re-encoded. "Auto-save every capture" writes every shot without
asking.

**Without hardware**, connect to `TEST MODE`: the tab synthesises a resolution-chart frame
and feeds it through the real protocol parser, so the whole workflow can be rehearsed.

#### Why captures are slow on the Thing Plus

This applies to the ESP32 Thing Plus only; the RP2040 Adalogger's native USB has no such
limit. The Arducam library's UART write adds a 12 microsecond delay to every byte on top of the
115200 bit time, which works out at about 10 kB/s. That is what makes a full-resolution
JPEG take 30-50 seconds and holds preview near one frame a second.

If you are willing to modify the MCU sketch, two changes together give roughly a **nine
times** speedup. Both are optional and neither is applied here, because the stock firmware
is what the lab handout describes and what Arducam's GUI tool expects:

1. In `ArducamLink.cpp`, drop the `delayUs(12)` from `arducamUartWrite`, and use the block
   write already sitting commented out in `arducamUartWriteBuff`.
2. In `main.cpp`, call `myUart.arducamUartBegin(921600)` instead of `115200`.

Raising the baud rate is the part that matters - removing the delay on its own is worth
only about 14%, because the bit time dominates until the link gets faster. Afterwards,
connect this app at 921600 to match. Check that your USB-serial bridge handles 921600
before handing this to a class.

### Logging

- "Start Logging" writes everything received to a file continuously, and the header shows
  the current file size
- "Save Log" captures the current contents of the display in one shot
- While logging, KestrelSAT's data lines are also saved as CSV tables beside the log: a log
  called `run1.txt` gets `run1_TP.csv` for test points and `run1_HB.csv` for heartbeats. Each
  row has the PC time, the sequence number, the RSSI (over the XBee) and every field. A test
  with different fields starts another table, such as `run1_TP_2.csv`
- Both default to the `logs/` folder, created next to wherever the app is launched from

## Configuration Options

### Serial Port Settings
- **Port**: Physical serial port (COM1, COM2, etc. on Windows; /dev/ttyUSB0, etc. on Linux)
- **Baud Rate**: Communication speed (9600, 115200, etc.)
- **Data Bits**: Number of data bits per character (5-8)
- **Parity**: Error checking method (None, Even, Odd, Mark, Space)
- **Stop Bits**: Number of stop bits (1, 1.5, 2)

### Appearance
Pick a theme from **Options → Appearance**, or from **Options → Preferences**. Both use the
same setting, the change applies immediately, and your choice is remembered between sessions.

- **Dark (Mission Control)** — the default. Deep-space blues with cyan and amber accents.
- **Light** — a conventional light theme for well-lit indoor use and for screenshots.
- **High Contrast (Sunlight)** — black on white with heavy borders and thicker plot traces,
  for reading the screen outdoors in direct sun.

The theme covers the plot window as well: background, axes, grid, legend, and the default
channel trace colours all follow it. A colour you pick yourself for a channel is left alone.

Note that Windows' own file, colour, and message dialogs are drawn by the operating system
and cannot be themed, so those still appear in the system's colours.

### Display Scale
On a high-DPI screen the interface scales itself so text stays readable. **Options →
Preferences → Display Scale** shows what was detected and lets you override it
(100% through 250%).

Two situations are handled, and they are not the same problem:

- **Windows scaling at 125/150/200%.** The app declares itself DPI-aware, so Windows
  no longer bitmap-stretches it — text is drawn crisply — and it then scales itself to
  match.
- **A 4K panel running at 100% scaling.** Windows reports a normal 96 DPI here because
  no scaling is active, yet the pixels are physically tiny. Automatic falls back to the
  raw resolution and enlarges anyway.

Changing the setting resizes text immediately. The window itself and the connection
indicator take their new size on the next start.

### File Transfer (ZMODEM)
Files can be moved over the same serial connection the telemetry uses, so a board with a
ZMODEM-capable bootloader or shell can be loaded and read back without a second cable.

- **File → Send File (ZMODEM)…** picks one or more files and sends them.
- **File → Receive File (ZMODEM)…** waits for the far end to offer a file and asks where to put it.
- **Automatic downloads**: when the connected device starts a transfer (for example by running
  `sz`), the app recognises the offer in the incoming stream and receives into `downloads/`
  without being asked.

The implementation is interoperable with the standard tools — it is tested directly against
`sz` and `rz` in both directions.

Turn it off under **Options → Preferences → File Transfer**. It is on by default; disabling it
removes the automatic download behaviour, which is worth doing if a device happens to emit data
that resembles a ZMODEM header. The menu entries then explain that it is disabled rather than
disappearing.

A transfer takes exclusive use of the port for its duration, so the serial monitor pauses while
one is running and resumes afterwards.

### Display Options
- **Timestamps**: Add time stamps to all messages
- **Auto-scroll**: Automatically scroll to show newest data
- **Hex Display**: Show received data in hexadecimal format

### Send Options
- **Add newline (\\n)**: Append newline character to sent data
- **Add carriage return (\\r)**: Append carriage return character to sent data
- **Show echo**: Show data you send in the Serial Monitor display (on by default)

## Building a Windows executable

Locally, `build_exe.bat` runs PyInstaller against the project's `.venv`, installing
PyInstaller and Pillow into it if they are missing, or build from the spec directly.
Pillow is needed only at build time, to shrink the splash image to fit:

```bat
pip install pyinstaller pillow
pyinstaller KestrelSAT_GCS_v1.spec
```

The result is a single `dist/KestrelSAT_GCS.exe` with the icon and splash screen bundled.

Releases are built by GitHub Actions instead: pushing a `v*` tag runs
`.github/workflows/release.yml` on a Windows runner and attaches the executable to the
release. PyInstaller does not cross-compile, so the build has to happen on Windows —
this keeps that off anyone's laptop. The workflow also fails the build if the tag does
not match `kestrelsat.__version__`.

## Troubleshooting

### Common Issues

1. **Port Access Denied**: Make sure the port isn't being used by another application
2. **No Ports Listed**: Check if your device drivers are installed correctly
3. **Connection Lost**: Verify physical connection and device power
4. **Garbled Text**: Check baud rate and other serial parameters match your device
5. **Nothing plots**: Confirm the delimiter matches your data, and that each line is a
   complete sample. The first line after connecting is discarded, since it is usually a
   partial fragment left in the device's buffer.
6. **"PyQtGraph not available"**: Install the plotting dependencies with
   `pip install pyqtgraph PyQt5`
7. **Camera does not answer**: On the ESP32 Thing Plus the camera firmware is fixed at
   115200 baud, so connect at that rate (the RP2040 Adalogger ignores baud). Check that the blue STAT LED near the centre of the MCU board is lit, which
   means the camera initialised over SPI, and that the camera has power - it draws more
   than some USB ports will supply, which is why the lab powers the 5V rail from the
   battery.
8. **A capture takes half a minute**: That is expected at full resolution on the ESP32
   Thing Plus. See [Why captures are slow on the Thing Plus](#why-captures-are-slow-on-the-thing-plus).
   On the RP2040 Adalogger a full-resolution JPEG takes a couple of seconds or less.
9. **Preview is not smooth**: Expected on the Thing Plus - roughly one frame a second at
   115200 - and at full resolution on the RP2040 Adalogger (about one a second). Drop to
   640x480 or smaller for a faster preview. Use it for framing and coarse focus, not as video.
10. **"image arrived without its end marker"**: The image is shown anyway but may be
    truncated. Usually a cabling problem (or, on the Thing Plus, the baud rate); retake it.

### Error Messages

- **"Failed to connect"**: Port may be in use or device not properly connected
- **"Connection was lost"**: Physical connection interrupted or device disconnected
- **"Invalid configuration"**: Check that all settings are valid numbers/selections

## File Structure

```
serial_gui.py                  # Entry point
kestrelsat/
    app.py                     # SerialGUI: window, tabs, dialogs, serial I/O
    plotting.py                # PlotTab: one plot's tab, data and window
    themes.py                  # Theme palettes (imports nothing else)
    theming.py                 # ThemeManager: applies a theme to the widget tree
    channels.py                # Channel record
    scaling.py                 # High-DPI display scaling
    zmodem.py                  # ZMODEM file transfer protocol
    arducam.py                 # ArduCAM Mega protocol: commands and packet parsing
    camera.py                  # CameraTab: camera control, viewer and captures
    widgets.py                 # ToolTip, ScrollableFrame
tests/                         # See tests/README.md
check_ports.py                 # Standalone serial port lister
requirements.txt               # Python dependencies
build_exe.bat                  # Windows executable build script
KestrelSAT_GCS_v1.spec         # PyInstaller spec for the current build
serial_gui_settings.example.json  # Example settings file
README.md                      # This file
serial_gui_settings.json       # Auto-generated settings (created after first use)
logs/                          # Auto-generated default folder for log files
downloads/                     # Auto-generated default folder for received files
captures/                      # Auto-generated default folder for camera images
```

`serial_gui.py` stays the entry point, so the PyInstaller spec needs no changes
when the package is reorganised.

Settings and logs are written relative to the working directory the app was launched from.

## Technical Details

- tkinter/ttk for the main interface, PyQtGraph for the plot window
- pyserial for serial communication
- Reception runs on a background thread so the GUI stays responsive
- Plot redraws are throttled to roughly 30 FPS regardless of incoming sample rate
- JSON-based settings storage for user preferences
- Error handling for common serial communication issues

## Tests

```bash
python tests/run_all.py
```

On Linux these need a display: `QT_QPA_PLATFORM=offscreen xvfb-run -a python tests/run_all.py`.
See `tests/README.md` for what each suite covers.

## License

Copyright (C) 2026 Wyatt Harris

This program is free software: you can redistribute it and/or modify it under
the terms of the [GNU General Public License](LICENSE) as published by the Free
Software Foundation, either version 3 of the License, or (at your option) any
later version.

### Authorship

This software was written by Wyatt Harris in a personal capacity. It is **not** a
work of the United States Government, was not prepared in the course of the
author's official duties, and does not represent the official position of the
U.S. Air Force Academy, the Department of the Air Force, the Department of
Defense, or the U.S. Government. Copyright is held personally by the author,
which is what makes licensing it under the GPL possible.

The USAFA ASTRO course is mentioned only to describe what the program was built
for; it is not a claim of institutional authorship or ownership.

It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR
PURPOSE. See the [LICENSE](LICENSE) file for the full terms.

### Why GPL v3 specifically

This is not a free choice: `PyQt5` is distributed by Riverbank Computing under
the GPL v3 (or a paid commercial licence). Because the plot window links PyQt5,
a distributed build of this program has to be GPL v3 as well — GPL v2 is *not*
compatible with GPL v3, so v2 is not an option here.

The other dependencies are permissive and impose no such constraint:
`pyqtgraph` is MIT and `pyserial` is BSD.

Practically, this means anyone you give the program or the `.exe` to is entitled
to the corresponding source, under these same terms.
