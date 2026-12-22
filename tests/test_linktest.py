"""Link Test: the burst logic, the CSV files, and the tab against the simulated radio.

Run:  QT_QPA_PLATFORM=offscreen xvfb-run -a python tests/test_linktest.py
"""
import csv
import os
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import kestrelsat.app as sg
from kestrelsat import link as link_mod, linktest, linktest_tab, telemetry, xbee_api

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


now = [0.0]


def line(kind, **fields):
    return telemetry.parse_line(telemetry.build_line(kind, 0, **fields))


print("A burst with losses")
test = linktest.LinkTest(clock=lambda: now[0])
check(test.request(25, "dipole, crossed") == "40,1", "asks for test point 1")
test.line_received(line("ACK", cmd=40, arg=1), -50)
for k in range(1, 101):
    now[0] += 0.05
    if k not in (3, 50, 51, 99, 100):
        test.line_received(line("LT", tp=1, k=k, n=100, pad="x"), -60 - k % 2)
check(test.busy and not test.tick(), "still waiting: the last packet may be on its way")
now[0] += 2.5
check(test.tick() and test.state == linktest.DONE, "finishes without the last packet")
point = test.points[0]
check(point.received == 95 and point.loss_percent == 5.0, "95 of 100, 5% lost")
check(abs(point.mean + 60 + 47 / 95) < 1e-9 and abs(point.std_dev - 0.503) < 0.005,
      "mean %.2f dBm, std dev %.3f dB" % (point.mean, point.std_dev))
check(not test.line_received(line("LT", tp=1, k=3, n=100), -60), "nothing is added afterwards")

print("A long fade does not end the burst early")
test.request(100)
test.line_received(line("LT", tp=2, k=1, n=100), -80)      # the ACK was lost
now[0] += 4.0
check(not test.tick(), "still running after 4 s of silence")
test.line_received(line("LT", tp=2, k=100, n=100), -80)
check(len(test.points) == 2 and test.points[1].loss_percent == 98.0, "98% lost")

print("A lost request")
test.request(200)
now[0] += 2.1
check(test.tick() and test.state == linktest.NO_REPLY, "no reply after 2 s")
check(len(test.points) == 2, "it is not counted as a test point")
check(test.retry() == "40,3", "Retry keeps the test point number")
test.line_received(line("ACK", cmd=40, arg=2), -90)
check(test.state == linktest.WAITING, "an ACK for another test point is ignored")
test.line_received(line("ACK", cmd=40, arg=3), -90)
now[0] += 9
test.tick()
check(test.points[-1].loss_percent == 100.0 and test.points[-1].mean is None,
      "an ACK and then silence is 100% loss")
test.request(5)
test.stop()
check(len(test.points) == 3 and not test.busy, "a stopped burst is not kept")

print("CSV files")
with tempfile.TemporaryDirectory() as folder:
    summary, packets = test.save(folder)
    test.save(folder)
    check(len(os.listdir(folder)) == 2, "saving again replaces the session's two files")
    with open(summary, newline="") as f:
        rows = list(csv.DictReader(f))
    check(len(rows) == 3 and rows[0]["note"] == "dipole, crossed"
          and rows[0]["rssi_mean_dBm"] == "-60.49", "summary: %s" % rows[0])
    check(rows[2]["rssi_mean_dBm"] == "" and rows[2]["loss_percent"] == "100.0",
          "a point with no packets has blank RSSI")
    with open(packets, newline="") as f:
        check(len(list(csv.DictReader(f))) == 95 + 2, "one row per received packet")

print("Remote AT frames")
check(xbee_api.remote_at("PL", b"\x02", 5, 0x1234)[3:-1].hex()
      == "1705" + "ff" * 8 + "1234" + "02" + "504c" + "02", "request layout")
reply = xbee_api.parse_payload(bytes.fromhex("9705" + "0013a20012345678" + "0000" + "4442" "00" "3c"))
check(reply.command == "DB" and reply.status == 0 and reply.number == 60, "response layout")

print("The tab")
if os.path.exists(sg.SETTINGS_FILE):
    os.remove(sg.SETTINGS_FILE)
root = tk.Tk()
app = sg.SerialGUI(root)
tab = app.link_test
work = tempfile.TemporaryDirectory()
app.linktests_dir = os.path.join(work.name, "linktests")


def run(ms):
    root.after(ms, root.quit)
    root.mainloop()


run(400)
check(str(tab.request_btn.cget("state")) == "disabled", "needs a Remote Connection")
app.link_buttons[1].invoke()
app.port_var.set("TEST MODE")
app.connect()
app.serial_connection._random.seed(1)
app.notebook.select(tab.frame)
run(300)
errors = []
linktest_tab.messagebox.showerror = lambda *a: errors.append(a)
tab.range_var.set("far")
tab.request()
check(len(errors) == 1 and not tab.test.busy, "a range that is not a number is refused")
for metres in ("20", "150"):
    tab.range_var.set(metres)
    tab.request_btn.invoke()
    run(6300)
near, far = tab.test.points
check(near.received == 100, "all 100 packets arrive up close")
check(far.mean < near.mean - 15, "RSSI falls with range: %.1f then %.1f dBm"
      % (near.mean, far.mean))
check(len(tab.table.get_children()) == 2, "both are in the table")
check(len(os.listdir(app.linktests_dir)) == 2, "and saved without being asked")

print("Instructor radio controls")
check(not tab.instructor.winfo_ismapped(), "are hidden by default")
tab.show_instructor_controls(True)
app.serial_connection.range_m = 5
tab.power_var.set("0")
tab.set_power()
run(500)
check(app.link.sat_power == 0 and app.serial_connection.power == 0, "set the power")
check("Radio power 0 of 4" in app.link_label.cget("text"), "the status bar says so")
tab.read_uplink()
run(400)
check("hears this station at -" in app.received_text.get("1.0", tk.END), "read uplink RSSI")

print("A request that never arrives")
app.serial_connection._handle_command = lambda text: None
tab.range_var.set("5")
tab.request_btn.invoke()
run(2700)
check("Retry" in tab.status_var.get() and str(tab.retry_btn.cget("state")) == "normal",
      "offers Retry")
del app.serial_connection._handle_command
tab.retry_btn.invoke()
run(6300)
check(len(tab.test.points) == 3 and tab.test.points[2].radio_power == 0,
      "Retry works, and the power is recorded")

linktest_tab.messagebox.askyesno = lambda *a: True
tab.table.selection_set("1")
tab.remove_selected()
check([p.number for p in tab.test.points] == [2, 3], "a point can be removed")
app.on_closing()
if os.path.exists(sg.SETTINGS_FILE):
    os.remove(sg.SETTINGS_FILE)
work.cleanup()

print()
if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("all link-test tests passed")
