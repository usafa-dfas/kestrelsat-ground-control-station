"""CSV files of $ lines while logging.

Run:  QT_QPA_PLATFORM=offscreen xvfb-run -a python tests/test_datalog.py
"""
import csv
import os
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import kestrelsat.app as sg
from kestrelsat import telemetry

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


root = tk.Tk()
app = sg.SerialGUI(root)
app.is_connected = True
app.first_line_received = True
seq = 0


def receive(kind, rssi=None, **fields):
    global seq
    app.display_received_data(
        (telemetry.build_line(kind, seq, **fields) + "\n").encode(), rssi)
    seq += 1


with tempfile.TemporaryDirectory() as folder:
    log = os.path.join(folder, "run1.txt")
    sg.filedialog.asksaveasfilename = lambda **kw: log
    receive("TP", V=1)                               # before logging: not saved
    app.start_logging()
    receive("ACK", cmd=30)
    receive("TP", V=3.7, I_mA=12.5)
    receive("HB", up_s=4)
    receive("TP", -61, V=3.8, I_mA=13)
    receive("TP", gyro_Z=1.5)                        # a different test
    receive("TP", V=3.9, I_mA=14)
    receive("LT", -70, tp=1, k=1, n=100, pad="xxxx")
    app.display_received_data(b"$TP,9,V:9*00\nplain text\n")
    app.stop_logging()
    receive("TP", V=5, I_mA=5)                       # after logging: not saved

    check(sorted(os.listdir(folder)) == ["run1.txt", "run1_HB.csv", "run1_LT.csv",
                                         "run1_TP.csv", "run1_TP_2.csv"],
          "files: %s" % sorted(os.listdir(folder)))
    points = rows(os.path.join(folder, "run1_TP.csv"))
    check([r["V"] for r in points] == ["3.7", "3.8", "3.9"],
          "each test keeps its own table, and damaged lines are left out")
    check([r["rssi_dBm"] for r in points] == ["", "-61", ""], "RSSI is saved when there is one")
    check(list(points[0]) == ["pc_time", "seq", "rssi_dBm", "V", "I_mA"], "header row")
    check(len(rows(os.path.join(folder, "run1_TP_2.csv"))) == 1, "other fields, other file")
    check("pad" not in rows(os.path.join(folder, "run1_LT.csv"))[0], "filler is not saved")
    with open(log, encoding="utf-8") as f:
        text = f.read()
    check("plain text" in text and "run1_TP.csv" in text and "Log Ended" in text,
          "the text log is complete and names the tables")

app.is_connected = False
app.on_closing()
if os.path.exists(sg.SETTINGS_FILE):
    os.remove(sg.SETTINGS_FILE)
print()
if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("all data-log tests passed")
