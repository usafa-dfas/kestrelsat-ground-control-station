"""Remote Connection through the real app, against the simulated radio.

Run:  QT_QPA_PLATFORM=offscreen xvfb-run -a python tests/test_remote.py
"""
import json
import os
import sys
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import kestrelsat.app as sg
from kestrelsat import link as link_mod, telemetry

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def monitor(app):
    return app.received_text.get("1.0", tk.END)


def run(root, ms):
    root.after(ms, root.quit)
    root.mainloop()


if os.path.exists(sg.SETTINGS_FILE):
    os.remove(sg.SETTINGS_FILE)
root = tk.Tk()
app = sg.SerialGUI(root)
root.update()

print("Connecting")
check(app.link_mode_var.get() == link_mod.DIRECT, "Direct Connection is the default")
app.link_buttons[1].invoke()
check(app.baud_var.get() == "115200", "choosing Remote selects 115200 baud")
app.port_var.set("TEST MODE")
app.connect()
app.serial_connection._random.seed(1)
run(root, 1600)
text = monitor(app)
check("Ground XBee ready: PAN ID 7, channel C" in text, "the ground radio is checked")
check("$HB" not in text, "heartbeats are hidden from the monitor")
check("KestrelSAT alive" in app.link_label.cget("text")
      and "RSSI" in app.link_label.cget("text"),
      "status bar: %s" % app.link_label.cget("text"))
check(str(app.link_buttons[0].cget("state")) == "disabled", "link type is locked while connected")

print("Commands")
app.send_entry.insert(0, "30")
app.send_data()
check(app.link.pending_command == "30", "waits for the ACK")
run(root, 1500)
check(app.link.pending_command is None and "$ACK" in monitor(app), "ACK received")
check(sorted(app.plots[0].channels) == ["I_mA", "V", "t_ms"],
      "test points reach the plots by name: %s" % sorted(app.plots[0].channels))

print("A command that never arrives")
app.serial_connection._handle_command = lambda text: None
app.send_entry.insert(0, "3")
app.send_data()
run(root, 2600)
check("No reply to '3'" in monitor(app), "is reported")
check(str(app.resend_btn.cget("state")) == "normal", "Resend becomes available")
del app.serial_connection._handle_command
app.resend_btn.invoke()
run(root, 500)
check("[INFO] LED on." in monitor(app), "Resend sends it again")
check(str(app.resend_btn.cget("state")) == "disabled", "and then switches off")

print("Direct-only features")
check(app.write_bytes(b"\x55") is False, "camera bytes are not sent over the radio")
check(str(app.camera.take_btn.cget("state")) == "disabled"
      and "Direct Connection" in app.camera.banner_var.get(), "the Camera tab says why")
app.disconnect()
check(app.link_label.cget("text") == "" and
      str(app.link_buttons[0].cget("state")) == "normal", "disconnecting clears the status")
with open(sg.SETTINGS_FILE) as f:
    check(json.load(f)["link_mode"] == link_mod.REMOTE, "the link type is remembered")

print("Direct Connection with $ lines")
app.link.reset(link_mod.DIRECT)
app.is_connected = True
app.plots[0].clear_plot_data()
app.plots[0].delimiter = " "
app.first_line_received = False
app.display_received_data(
    (telemetry.build_line("TP", 1, V=3.7, I_mA=5) + "\n"
     + telemetry.build_line("HB", 2, bat_V=3.7) + "\n"
     + telemetry.build_line("TP", 5, V=3.8, I_mA=6) + "\n").encode())
check(sorted(app.plots[0].channels) == ["I_mA", "V"],
      "only TP lines are plotted, whatever the delimiter")
check(app.link.counter.good == 3 and app.link.counter.lost == 2,
      "a whole first line is kept, and gaps are counted")
app.is_connected = False
app.on_closing()
if os.path.exists(sg.SETTINGS_FILE):
    os.remove(sg.SETTINGS_FILE)

print()
if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("all remote-connection tests passed")
