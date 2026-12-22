"""The Link Test tab: ask KestrelSAT for a burst and show how well it arrived.

Copyright (C) 2026 Wyatt Harris
Written in a personal capacity. This is not a work of the United States
Government and was not prepared in the course of official duties.

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""

import math
import tkinter as tk
from tkinter import messagebox, ttk

from . import linktest, scaling, themes
from .link import MAX_POWER
from .simulator import SimulatedRadio
from .widgets import ScrollableFrame, ToolTip

# (name, heading, smallest width). The columns grow to fill the table.
COLUMNS = (("tp", "Point", 46), ("range", "Range (m)", 52), ("note", "Note", 56),
           ("received", "Received", 52), ("loss", "Loss (%)", 48),
           ("mean", "Mean (dBm)", 60), ("std", "Std dev (dB)", 62),
           ("min", "Min", 40), ("max", "Max", 40))


def nice_ticks(low, high, count=5):
    """About `count` round numbers that cover low..high."""
    span = max(high - low, 1e-9)
    raw = span / count
    size = 10 ** math.floor(math.log10(raw))
    step = next(m * size for m in (1, 2, 5, 10) if m * size >= raw)
    first = math.floor(low / step + 1e-9)
    last = math.ceil(high / step - 1e-9)
    return [round(i * step, 10) for i in range(first, last + 1)]


class Chart:
    """A small chart on a Tk canvas: axes, grid, and a hover readout."""

    def __init__(self, parent, scale, height):
        self.scale = scale
        self.canvas = tk.Canvas(parent, height=self.px(height), highlightthickness=0,
                                takefocus=0)
        self._targets = []               # (x, y, text) for the hover readout
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda e: self.canvas.delete("hover"))

    def px(self, n):
        return scaling.px(self.scale, n)

    def begin(self, title, x_label, xticks, yticks):
        """Clear, then draw the frame. x() and y() convert data to pixels."""
        c, colours = self.canvas, themes.CURRENT
        c.delete("all")
        c.configure(bg=colours["plot_bg"])
        self._targets = []
        width, height = c.winfo_width(), c.winfo_height()
        left, right = self.px(48), width - self.px(14)
        top, bottom = self.px(26), height - self.px(36)
        x0, x1, y0, y1 = xticks[0], xticks[-1], yticks[0], yticks[-1]
        self.x = lambda v: left + (v - x0) / (x1 - x0) * (right - left)
        self.y = lambda v: bottom - (v - y0) / (y1 - y0) * (bottom - top)
        self.bottom = bottom
        c.create_text(left, self.px(12), text=title, anchor=tk.W, fill=colours["plot_fg"],
                      font="TkDefaultFont")
        for tick in yticks:
            c.create_line(left, self.y(tick), right, self.y(tick),
                          fill=colours["border_light"])
            c.create_text(left - self.px(6), self.y(tick), text=f"{tick:g}", anchor=tk.E,
                          fill=colours["fg_muted"], font="TkSmallCaptionFont")
        c.create_line(left, bottom, right, bottom, fill=colours["plot_axis"])
        for tick in xticks:
            c.create_text(self.x(tick), bottom + self.px(9), text=f"{tick:g}",
                          fill=colours["fg_muted"], font="TkSmallCaptionFont")
        c.create_text((left + right) / 2, height - self.px(10), text=x_label,
                      fill=colours["fg_muted"], font="TkSmallCaptionFont")

    def empty(self, title, message):
        c, colours = self.canvas, themes.CURRENT
        c.delete("all")
        c.configure(bg=colours["plot_bg"])
        self._targets = []
        c.create_text(self.px(48), self.px(12), text=title, anchor=tk.W,
                      fill=colours["plot_fg"], font="TkDefaultFont")
        c.create_text(c.winfo_width() / 2, c.winfo_height() / 2, text=message,
                      fill=colours["fg_muted"], font="TkDefaultFont")

    def target(self, x, y, text):
        self._targets.append((x, y, text))

    def _on_motion(self, event):
        c, colours = self.canvas, themes.CURRENT
        c.delete("hover")
        near = min(self._targets, default=None,
                   key=lambda t: abs(t[0] - event.x) + abs(t[1] - event.y) / 4)
        if near is None or abs(near[0] - event.x) > self.px(20):
            return
        text = c.create_text(c.winfo_width() - self.px(14), self.px(12), text=near[2],
                             anchor=tk.E, fill=colours["fg"], font="TkSmallCaptionFont",
                             tags="hover")
        box = c.create_rectangle(c.bbox(text), fill=colours["plot_bg"], outline="",
                                 tags="hover")
        c.tag_lower(box, text)


class LinkTestTab:
    def __init__(self, app, parent):
        self.app = app
        self.test = linktest.LinkTest()
        self.shown = None                # the test point in the detail charts
        self._draw_timer = None
        self._save_failed = False
        self.frame = ttk.Frame(parent)
        self.range_var = tk.StringVar()
        self.note_var = tk.StringVar()
        self.power_var = tk.StringVar(value=str(MAX_POWER))
        self.status_var = tk.StringVar()
        self.result_var = tk.StringVar()
        self.file_var = tk.StringVar()
        self._build()
        self.show_instructor_controls(bool(app.settings.get("instructor_radio")))
        self._update_controls()

    def px(self, n):
        return scaling.px(self.app.ui_scale, n)

    # -- construction ------------------------------------------------------
    def _build(self):
        px = self.px
        # Packed first, because Tk gives space in packing order and the charts
        # would take all of it.
        panel = ScrollableFrame(self.frame, vscroll=True)
        panel.pack(side=tk.LEFT, fill=tk.Y, padx=(px(6), 0), pady=px(4))
        panel.canvas.configure(width=px(232))
        box = panel.inner

        point = ttk.LabelFrame(box, text="Test point", padding=px(6))
        point.pack(fill=tk.X, padx=px(6), pady=px(2))
        point.columnconfigure(1, weight=1)
        ttk.Label(point, text="Range (m)").grid(row=0, column=0, sticky=tk.W)
        self.range_entry = ttk.Entry(point, textvariable=self.range_var, width=10)
        self.range_entry.grid(row=0, column=1, sticky=tk.EW, padx=(px(6), 0), pady=px(1))
        self.range_entry.bind("<Return>", lambda e: self.request())
        ttk.Label(point, text="Note").grid(row=1, column=0, sticky=tk.W)
        note = ttk.Entry(point, textvariable=self.note_var, width=10)
        note.grid(row=1, column=1, sticky=tk.EW, padx=(px(6), 0), pady=px(1))
        ToolTip(note, "Optional. What is special about this point, for example "
                      "'antennas crossed'. It is saved with the results.")
        self.request_btn = ttk.Button(point, text="Request Burst", command=self.request)
        self.request_btn.grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=(px(6), 0))
        self.retry_btn = ttk.Button(point, text="Retry", command=self.retry)
        self.retry_btn.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=(px(2), 0))
        ToolTip(self.retry_btn, "Send the request again for the same test point.")
        self.stop_btn = ttk.Button(point, text="Stop", command=self.stop)
        self.stop_btn.grid(row=4, column=0, columnspan=2, sticky=tk.EW, pady=(px(2), 0))
        self.progress = ttk.Progressbar(point, mode="determinate")
        self.progress.grid(row=5, column=0, columnspan=2, sticky=tk.EW, pady=(px(6), 0))
        ttk.Label(point, textvariable=self.status_var, wraplength=px(200)).grid(
            row=6, column=0, columnspan=2, sticky=tk.W, pady=(px(4), 0))

        result = ttk.LabelFrame(box, text="Results", padding=px(6))
        result.pack(fill=tk.X, padx=px(6), pady=px(2))
        ttk.Label(result, textvariable=self.result_var, justify=tk.LEFT,
                  wraplength=px(200)).pack(anchor=tk.W)

        files = ttk.LabelFrame(box, text="Saved data", padding=px(6))
        files.pack(fill=tk.X, padx=px(6), pady=px(2))
        ttk.Label(files, textvariable=self.file_var, wraplength=px(200)).pack(anchor=tk.W)
        self.remove_btn = ttk.Button(files, text="Remove Selected Point",
                                     command=self.remove_selected)
        self.remove_btn.pack(fill=tk.X, pady=(px(6), 0))
        self.clear_btn = ttk.Button(files, text="Start New Session", command=self.clear)
        self.clear_btn.pack(fill=tk.X, pady=(px(2), 0))
        ToolTip(self.clear_btn, "Clear the table and start new CSV files. The files "
                                "already saved are kept.")

        self.instructor = ttk.LabelFrame(box, text="Instructor radio controls",
                                         padding=px(6))
        row = ttk.Frame(self.instructor)
        row.pack(fill=tk.X)
        ttk.Label(row, text="KestrelSAT power").pack(side=tk.LEFT)
        ttk.Combobox(row, textvariable=self.power_var, state="readonly", width=3,
                     values=[str(n) for n in range(MAX_POWER + 1)]).pack(
                         side=tk.LEFT, padx=px(4))
        self.power_btn = ttk.Button(row, text="Set", width=5, command=self.set_power)
        self.power_btn.pack(side=tk.LEFT)
        self.uplink_btn = ttk.Button(self.instructor, text="Read Uplink RSSI",
                                     command=self.read_uplink)
        self.uplink_btn.pack(fill=tk.X, pady=(px(2), 0))
        ttk.Label(self.instructor, wraplength=px(200),
                  text="0 is weakest, 4 is strongest. The answer appears in the "
                       "Serial Monitor.").pack(anchor=tk.W, pady=(px(4), 0))

        right = ttk.Frame(self.frame)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=px(6), pady=px(4))
        self.table = ttk.Treeview(right, columns=[c[0] for c in COLUMNS],
                                  show="headings", height=5, selectmode="browse")
        for name, heading, width in COLUMNS:
            self.table.heading(name, text=heading)
            self.table.column(name, width=px(width), minwidth=px(width),
                              stretch=name not in ("tp", "min", "max"),
                              anchor=tk.W if name == "note" else tk.E)
        self.table.pack(side=tk.BOTTOM, fill=tk.X, pady=(px(4), 0))
        self.table.bind("<<TreeviewSelect>>", self._on_select)

        charts = ttk.Frame(right)
        charts.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        for i in (0, 1):
            charts.columnconfigure(i, weight=1, uniform="charts")
            charts.rowconfigure(i, weight=1, uniform="charts")
        make = lambda: Chart(charts, self.app.ui_scale, 120)
        self.histogram, self.strip = make(), make()
        self.rssi_plot, self.loss_plot = make(), make()
        for i, chart in enumerate((self.histogram, self.strip,
                                   self.rssi_plot, self.loss_plot)):
            chart.canvas.grid(row=i // 2, column=i % 2, sticky=tk.NSEW,
                              padx=px(2), pady=px(2))
            chart.canvas.configure(width=px(200))
            chart.canvas.bind("<Configure>", lambda e: self.draw_soon())

    def show_instructor_controls(self, show):
        if show:
            self.instructor.pack(fill=tk.X, padx=self.px(6), pady=self.px(2))
        else:
            self.instructor.pack_forget()

    # -- buttons -----------------------------------------------------------
    @property
    def _ready(self):
        return self.app.is_connected and self.app.link.remote

    def request(self):
        if not self._ready or self.test.busy:
            return
        try:
            range_m = float(self.range_var.get())
            if not (math.isfinite(range_m) and range_m >= 0):
                raise ValueError
        except ValueError:
            messagebox.showerror("Range", "Type the range in meters, for example 25.")
            self.range_entry.focus_set()
            return
        radio = self.app.serial_connection
        if isinstance(radio, SimulatedRadio):
            radio.range_m = max(1.0, range_m)       # TEST MODE moves KestrelSAT for you
        command = self.test.request(range_m, self.note_var.get().strip(),
                                    self.app.link.sat_power)
        self.shown = self.test.current
        self.table.selection_set(())
        self.app._send_text(command)
        self._refresh()

    def retry(self):
        if self._ready and self.test.state == linktest.NO_REPLY:
            self.app._send_text(self.test.retry())
            self._refresh()

    def stop(self):
        if self.test.busy:
            self.app._send_text("0")
            self.test.stop()
            self.shown = self.test.points[-1] if self.test.points else None
            self.status_var.set("Stopped. This point was not kept.")
            self._refresh(keep_status=True)

    def remove_selected(self):
        point = self._selected()
        if point and messagebox.askyesno(
                "Remove test point", f"Remove test point {point.number} at "
                f"{point.range_m:g} m? It is also removed from the CSV files."):
            self.test.remove(point)
            self.shown = self.test.points[-1] if self.test.points else None
            self._save()
            self._fill_table()
            self._refresh()

    def clear(self):
        if self.test.points and not messagebox.askyesno(
                "Start new session", "Clear the table and start new CSV files?\n"
                "The files already saved are kept."):
            return
        self.test.clear()
        self.shown = None
        self.file_var.set("")
        self._fill_table()
        self._refresh()

    def set_power(self):
        if self._ready:
            self.app._write_port(
                self.app.link.set_satellite_power(int(self.power_var.get())))

    def read_uplink(self):
        if self._ready:
            self.app._write_port(self.app.link.read_uplink_rssi())

    # -- called by the app -------------------------------------------------
    def line_received(self, line, rssi_dbm):
        if self.test.line_received(line, rssi_dbm):
            if self.test.state == linktest.DONE:
                self._point_finished()
            else:
                self.draw_soon()

    def tick(self):
        """About four times a second."""
        if self.test.tick() and self.test.state == linktest.DONE:
            self._point_finished()
        if self._save_failed:
            self._save()                 # try again until it works
        self._refresh(draw=False, keep_status=not self.test.busy
                      and self.test.state != linktest.NO_REPLY)

    def destroy(self):
        if self._draw_timer is not None:
            self.frame.after_cancel(self._draw_timer)
            self._draw_timer = None

    # -- results -----------------------------------------------------------
    def _point_finished(self):
        self.shown = self.test.current
        self._save()
        self._fill_table()
        self.status_var.set(f"Test point {self.shown.number} is finished.")
        self._refresh(keep_status=True)

    def _save(self):
        try:
            summary, _ = self.test.save(self.app.linktests_dir)
            self._save_failed = False
            stem = summary.replace("\\", "/").rsplit("/", 1)[-1][:-len("summary.csv")]
            self.file_var.set(f"linktests/{stem}summary.csv and {stem}packets.csv")
        except OSError:
            # Excel on Windows locks a file it has open.
            self._save_failed = True
            self.file_var.set("NOT SAVED YET. If a CSV file is open in Excel, close it.")

    def _selected(self):
        chosen = self.table.selection()
        return next((p for p in self.test.points if chosen and str(p.number) == chosen[0]),
                    None)

    def _on_select(self, _event=None):
        point = self._selected()
        if point is not None and not self.test.busy:
            self.shown = point
            self._refresh(keep_status=True)

    def _fill_table(self):
        self.table.delete(*self.table.get_children())
        number = lambda v: "-" if v is None else f"{v:.1f}"
        for p in self.test.points:
            self.table.insert("", tk.END, iid=str(p.number), values=(
                p.number, f"{p.range_m:g}", p.note, f"{p.received}/{p.sent}",
                f"{p.loss_percent:.1f}", number(p.mean), number(p.std_dev),
                min(p.rssi, default="-"), max(p.rssi, default="-")))
        if self.shown in self.test.points:
            self.table.selection_set(str(self.shown.number))
            self.table.see(str(self.shown.number))

    def _update_controls(self):
        state = self.test.state
        def enable(button, condition):
            button.config(state=tk.NORMAL if condition else tk.DISABLED)
        enable(self.request_btn, self._ready and not self.test.busy)
        enable(self.retry_btn, self._ready and state == linktest.NO_REPLY)
        enable(self.stop_btn, self._ready and self.test.busy)
        enable(self.remove_btn, self._selected() is not None and not self.test.busy)
        enable(self.clear_btn, not self.test.busy)
        enable(self.power_btn, self._ready and not self.test.busy)
        enable(self.uplink_btn, self._ready and not self.test.busy)

    def _refresh(self, draw=True, keep_status=False):
        self._update_controls()
        p, state = self.shown, self.test.state
        if not self._ready:
            self.status_var.set("Connect with Remote Connection (XBee) on the "
                                "Connection tab first.")
        elif state == linktest.WAITING:
            self.status_var.set(f"Asked for test point {p.number}. Waiting for KestrelSAT.")
        elif state == linktest.RUNNING:
            self.status_var.set(f"Receiving test point {self.test.current.number}.")
        elif state == linktest.NO_REPLY:
            self.status_var.set("No reply. The request may have been lost on the uplink. "
                                "Click Retry.")
        elif not keep_status or self.status_var.get().startswith("Connect with"):
            self.status_var.set("Type the range, then click Request Burst.")
        current = self.test.current
        heard = max(current.packets, default=0) if current else 0
        self.progress.config(maximum=current.sent if current else 1, value=heard)
        self.result_var.set(self._result_text(p))
        if draw:
            self.draw_soon()

    def _result_text(self, p):
        if p is None or not p.packets:
            if p is not None and p in self.test.points:
                return f"Point {p.number}, {p.range_m:g} m\nEvery packet was lost."
            return "No results yet."
        lines = [f"Point {p.number}, {p.range_m:g} m", f"Received: {p.received}"]
        if p in self.test.points:
            lines[1] += f" of {p.sent}"
            lines.append(f"Loss: {p.loss_percent:.1f} %")
        if p.mean is not None:
            lines.append(f"Mean RSSI: {p.mean:.1f} dBm")
            if p.std_dev is not None:
                lines.append(f"Std dev: {p.std_dev:.1f} dB")
            lines.append(f"Min / max: {min(p.rssi)} / {max(p.rssi)} dBm")
        return "\n".join(lines)

    # -- charts ------------------------------------------------------------
    def draw_soon(self):
        """Redraw shortly, once, however many packets arrive before then."""
        if self._draw_timer is None:
            self._draw_timer = self.frame.after(100, self.draw)

    def draw(self):
        if self._draw_timer is not None:
            self.frame.after_cancel(self._draw_timer)
        self._draw_timer = None
        self._draw_histogram()
        self._draw_strip()
        points = sorted(self.test.points, key=lambda p: p.range_m)
        self._draw_rssi(points)
        self._draw_loss(points)

    def _draw_histogram(self):
        chart, c = self.histogram, themes.CURRENT
        values = self.shown.rssi if self.shown else []
        title = "Packets at each RSSI"
        if not values:
            chart.empty(title, "No packets yet")
            return
        counts = {v: values.count(v) for v in set(values)}
        low, high = min(values), max(values)
        middle = (low + high) / 2
        half = max(high - low + 2, 10) / 2           # keep single bars from being huge
        xticks = nice_ticks(middle - half, middle + half)
        chart.begin(title, "RSSI (dBm)", xticks, nice_ticks(0, max(counts.values()), 4))
        width = max(1, (chart.x(1) - chart.x(0)) / 2 - 1)
        for value, count in counts.items():
            x, y = chart.x(value), chart.y(count)
            chart.canvas.create_rectangle(x - width, y, x + width, chart.bottom,
                                          fill=c["accent"], outline="")
            chart.target(x, y, f"{value} dBm: {count} packets")

    def _draw_strip(self):
        """RSSI against packet number, with a mark along the bottom for each lost one."""
        chart, c, p = self.strip, themes.CURRENT, self.shown
        title = "Packets in order (dBm)"
        if p is None or not p.packets:
            chart.empty(title, "No packets yet")
            return
        # During a burst, only packets that should have arrived by now can be lost.
        end = p.sent if p in self.test.points else max(p.packets)
        lost = [k for k in range(1, end + 1) if k not in p.packets]
        values = p.rssi or [0]
        yticks = nice_ticks(min(values) - 5, max(values) + 1, 4)
        chart.begin(title, f"Packet number (red: {len(lost)} lost)",
                    nice_ticks(0, p.sent), yticks)
        r = chart.px(2)
        for k, packet in p.packets.items():
            if packet.rssi_dbm is not None:
                x, y = chart.x(k), chart.y(packet.rssi_dbm)
                chart.canvas.create_oval(x - r, y - r, x + r, y + r, fill=c["accent"],
                                         outline="")
                chart.target(x, y, f"Packet {k}: {packet.rssi_dbm} dBm")
        for k in lost:
            x = chart.x(k)
            chart.canvas.create_line(x, chart.bottom - chart.px(9), x, chart.bottom,
                                     fill=c["error"], width=chart.px(2))
            chart.target(x, chart.bottom, f"Packet {k}: lost")

    def _range_ticks(self, points):
        return nice_ticks(0, max(p.range_m for p in points) or 1)

    def _draw_rssi(self, points):
        chart, c = self.rssi_plot, themes.CURRENT
        title = "Mean RSSI \u00b1 1 std (dBm)"
        heard = [p for p in points if p.mean is not None]
        if not heard:
            chart.empty(title, "No finished test points yet")
            return
        spread = lambda p: p.std_dev or 0
        chart.begin(title, "Range (m)", self._range_ticks(points),
                    nice_ticks(min(p.mean - spread(p) for p in heard) - 1,
                               max(p.mean + spread(p) for p in heard) + 1, 4))
        r, cap = chart.px(4), chart.px(4)
        for p in heard:
            x, y = chart.x(p.range_m), chart.y(p.mean)
            top, bottom = chart.y(p.mean + spread(p)), chart.y(p.mean - spread(p))
            chart.canvas.create_line(x, top, x, bottom, fill=c["accent"])
            for end in (top, bottom):
                chart.canvas.create_line(x - cap, end, x + cap, end, fill=c["accent"])
            chart.canvas.create_oval(x - r, y - r, x + r, y + r, fill=c["accent"],
                                     outline=c["plot_bg"])
            chart.target(x, y, f"Point {p.number}: {p.mean:.1f} dBm at {p.range_m:g} m")

    def _draw_loss(self, points):
        chart, c = self.loss_plot, themes.CURRENT
        title = "Packets lost (%)"
        if not points:
            chart.empty(title, "No finished test points yet")
            return
        chart.begin(title, "Range (m)", self._range_ticks(points), [0, 25, 50, 75, 100])
        r = chart.px(4)
        for p in points:
            x, y = chart.x(p.range_m), chart.y(p.loss_percent)
            chart.canvas.create_oval(x - r, y - r, x + r, y + r, fill=c["accent"],
                                     outline=c["plot_bg"])
            chart.target(x, y, f"Point {p.number}: {p.loss_percent:.1f} % at {p.range_m:g} m")
