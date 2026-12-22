"""A pretend ground XBee with a pretend KestrelSAT on the far end.

Used by TEST MODE with Remote Connection. It has the same methods the app uses
on a serial port, and it speaks real API frames, so the whole receive path is
exercised without hardware. Signal strength and packet loss depend on a
simulated range: type "range,200" to move KestrelSAT to 200 m.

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
import random
import threading
import time

from . import telemetry, xbee_api

PAN_ID = 0x0007
CHANNEL = 0x0C

# Rough outdoor link: +8 dBm transmit power, 40 dB lost in the first metre at
# 2.4 GHz, then a path-loss exponent a little worse than free space.
TX_POWER_DBM = 8.0
POWER_DBM = (-5.0, -1.0, 2.0, 5.0, TX_POWER_DBM)   # rough steps for PL = 0 to 4
LOSS_AT_1M_DB = 40.0
PATH_LOSS_EXPONENT = 2.7
FADING_DB = 3.0
WEAKEST_DBM = -95.0         # half of all packets are lost at this level

HEARTBEAT_S = 1.0
BURST_INTERVAL_S = 0.05     # 20 packets per second
LINE_LENGTH = 70

MENU = [
    "[MENU] Simulated KestrelSAT",
    "  0  Stop",
    "  1  Show this menu",
    "  2  Status",
    "  3  Toggle LED",
    "  30  EPS test (simulated I-V sweep)",
    "  40,<test point>  Link-test burst of 100 packets",
    "  range,<metres>  Move the simulated KestrelSAT (TEST MODE only)",
]


class SimulatedRadio:
    """Stands in for serial.Serial. All timing comes from clock()."""

    def __init__(self, range_m: float = 10.0, seed=None, clock=time.monotonic):
        self.range_m = range_m
        self.power = 4                       # KestrelSAT's PL setting
        self._clock = clock
        self._random = random.Random(seed)
        self._lock = threading.Lock()        # written by the GUI, read by the reader
        self._from_app = xbee_api.ApiDecoder()
        self._to_app = bytearray()
        self._start = clock()
        self._next_heartbeat = self._start + HEARTBEAT_S
        self._seq = 0
        self._led = False
        self._queue = []                     # (time due, line type, fields)

    # -- the part of serial.Serial the app uses ----------------------------
    @property
    def in_waiting(self) -> int:
        with self._lock:
            self._run()
            return len(self._to_app)

    def read(self, size: int = 1) -> bytes:
        with self._lock:
            data = bytes(self._to_app[:size])
            del self._to_app[:size]
            return data

    def write(self, data: bytes) -> int:
        with self._lock:
            for frame in self._from_app.feed(data):
                self._handle_frame(frame)
        return len(data)

    def close(self):
        pass

    # -- the radio link ----------------------------------------------------
    def _rssi(self, power_dbm: float = TX_POWER_DBM) -> int:
        loss = (LOSS_AT_1M_DB
                + 10 * PATH_LOSS_EXPONENT * math.log10(max(self.range_m, 1.0)))
        return round(power_dbm - loss + self._random.gauss(0, FADING_DB))

    def _gets_through(self, rssi: int) -> bool:
        chance = 1 / (1 + math.exp(-(rssi - WEAKEST_DBM) / 1.5))
        return self._random.random() < chance

    def _downlink(self, text: str):
        """Send one packet of text from KestrelSAT to the ground."""
        rssi = self._rssi(POWER_DBM[self.power])
        if self._gets_through(rssi):
            self._to_app += xbee_api.build_frame(
                bytes([xbee_api.RX_16, 0, 0, min(-rssi, 255), 0]) + text.encode())

    def _send_line(self, line_type: str, **fields):
        # The number goes up even if the packet is lost: that is how the
        # ground station notices.
        self._downlink(telemetry.build_line(line_type, self._seq, **fields) + "\n")
        self._seq = (self._seq + 1) % telemetry.SEQ_MODULUS

    # -- what KestrelSAT and the ground XBee do ----------------------------
    def _handle_frame(self, frame):
        if not isinstance(frame, xbee_api.OtherFrame):
            return
        payload = frame.payload
        if frame.frame_type == xbee_api.AT_COMMAND:
            command = payload[2:4]
            value = {b"AP": b"\x01", b"AO": b"\x02", b"BD": b"\x07",
                     b"ID": PAN_ID.to_bytes(2, "big"), b"CH": bytes([CHANNEL]),
                     }.get(command)
            self._to_app += xbee_api.build_frame(
                bytes([xbee_api.AT_RESPONSE, payload[1]]) + command
                + (b"\x00" + value if value else b"\x02"))
        elif frame.frame_type == xbee_api.REMOTE_AT_COMMAND:
            self._remote_at(payload[1], payload[13:15], payload[15:])
        elif frame.frame_type == xbee_api.TX_16:
            self._to_app += xbee_api.build_frame(
                bytes([xbee_api.TX_STATUS, payload[1], 0]))
            text = payload[5:].decode("utf-8", "replace").strip()
            if text.startswith("range,"):    # a test control, not a radio command
                self._set_range(text)
            elif self._gets_through(self._rssi()):
                self._handle_command(text)

    def _remote_at(self, frame_id: int, command: bytes, value: bytes):
        """KestrelSAT's XBee answers by itself; the microcontroller never knows."""
        uplink = self._rssi()
        status, answer = 4, b""              # 4 = no reply came back
        if self._gets_through(uplink):
            if command == b"PL" and value and value[0] < len(POWER_DBM):
                self.power = value[0]
                status = 0
            elif command == b"DB":
                status, answer = 0, bytes([min(-uplink, 255)])
        self._to_app += xbee_api.build_frame(
            bytes([xbee_api.REMOTE_AT_RESPONSE, frame_id]) + bytes(10) + command
            + bytes([status]) + answer)

    def _set_range(self, text: str):
        try:
            self.range_m = max(1.0, float(text.split(",")[1]))
        except ValueError:
            return
        self._to_app += xbee_api.build_frame(
            bytes([xbee_api.RX_16, 0, 0, 40, 0])
            + f"[TEST MODE] Simulated range is now {self.range_m:g} m\n".encode())

    def _handle_command(self, text: str):
        command, _, arg = text.partition(",")
        known = ("0", "1", "2", "3", "30", "40")
        if command not in known:
            self._send_line("ERR", cmd=command or "none", msg="unknown command")
            return
        self._send_line("ACK", cmd=command, **({"arg": arg.split(",")[0]} if arg else {}))
        now = self._clock()
        if command == "0":
            self._queue.clear()
            self._downlink("[INFO] Stopped.\n")
        elif command == "1":
            for line in MENU:
                self._downlink(line + "\n")
        elif command == "2":
            self._send_line("ST", up_s=int(now - self._start), bat_V=3.74,
                            sent=self._seq)
        elif command == "3":
            self._led = not self._led
            self._downlink(f"[INFO] LED {'on' if self._led else 'off'}.\n")
        elif command == "30":
            self._queue = [self._eps_point(now, i) for i in range(50)]
        elif command == "40":
            args = arg.split(",") + ["", ""]
            count = int(args[1]) if args[1].isdigit() else 100
            self._queue = [
                (now + i * BURST_INTERVAL_S, "LT",
                 {"tp": args[0] or "0", "k": i + 1, "n": count, "pad": ""})
                for i in range(count)]

    def _eps_point(self, now: float, i: int):
        volts = 6.9 * i / 49
        milliamps = max(0.0, 110 * (1 - math.exp((volts - 6.9) / 0.4)))
        return (now + i * 0.1, "TP",
                {"t_ms": i * 100, "V": f"{volts:.3f}", "I_mA": f"{milliamps:.2f}"})

    def _run(self):
        """Do whatever has come due since last time."""
        now = self._clock()
        while self._queue and self._queue[0][0] <= now:
            _, line_type, fields = self._queue.pop(0)
            if "pad" in fields:              # fill the line to its set length
                bare = len(telemetry.build_line(line_type, self._seq, **fields)) + 1
                fields = dict(fields, pad="x" * max(0, LINE_LENGTH - bare))
            self._send_line(line_type, **fields)
            self._next_heartbeat = now + HEARTBEAT_S     # quiet during a test
        if now >= self._next_heartbeat:
            self._send_line("HB", up_s=int(now - self._start), mode="idle", bat_V=3.74)
            self._next_heartbeat = now + HEARTBEAT_S
