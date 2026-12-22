"""Link tests: collecting the packets of a burst and working out the results.

The ground station asks KestrelSAT for a burst with the command "40,<test point>".
KestrelSAT answers with an ACK and then n numbered $LT packets. Comparing the
numbers that arrive with 1..n shows which packets were lost. No widgets here,
so all of it can be tested without a screen.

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

import csv
import datetime
import math
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .telemetry import Line

COMMAND = 40
PACKETS = 100                    # per burst, unless KestrelSAT says otherwise
INTERVAL_S = 0.05                # KestrelSAT sends 20 packets per second
START_TIMEOUT_S = 2.0            # wait this long for the ACK or a first packet
END_MARGIN_S = 2.0               # wait this long after the last packet was due

WAITING, RUNNING, DONE, NO_REPLY = "waiting", "running", "done", "no reply"


@dataclass
class Packet:
    number: int                  # k, from 1 to n
    rssi_dbm: Optional[int]
    when: datetime.datetime


@dataclass
class TestPoint:
    """One burst, measured at one place."""
    number: int
    range_m: float
    note: str = ""
    radio_power: Optional[int] = None
    sent: int = PACKETS
    when: datetime.datetime = field(default_factory=datetime.datetime.now)
    packets: Dict[int, Packet] = field(default_factory=dict)

    @property
    def received(self) -> int:
        return len(self.packets)

    @property
    def loss_percent(self) -> float:
        return 100.0 * (self.sent - self.received) / self.sent

    @property
    def rssi(self) -> List[int]:
        return [p.rssi_dbm for p in self.packets.values() if p.rssi_dbm is not None]

    @property
    def mean(self) -> Optional[float]:
        values = self.rssi
        return sum(values) / len(values) if values else None

    @property
    def std_dev(self) -> Optional[float]:
        """Sample standard deviation (divides by N - 1, like MATLAB's std)."""
        values = self.rssi
        if len(values) < 2:
            return None
        mean = sum(values) / len(values)
        return math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))


class LinkTest:
    """The test points of one session, and the burst in progress, if any."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self.clear()

    def clear(self):
        self.points: List[TestPoint] = []
        self.current: Optional[TestPoint] = None
        self.state = DONE
        self.next_number = 1
        self._deadline = 0.0
        self._started = datetime.datetime.now()

    @property
    def busy(self) -> bool:
        return self.state in (WAITING, RUNNING)

    def request(self, range_m: float, note: str = "",
                radio_power: Optional[int] = None) -> str:
        """Begin a new test point. Returns the command to send."""
        self.current = TestPoint(self.next_number, range_m, note, radio_power)
        self.next_number += 1
        return self.retry()

    def retry(self) -> str:
        """The command again, for the same test point."""
        self.state = WAITING
        self._deadline = self._clock() + START_TIMEOUT_S
        return f"{COMMAND},{self.current.number}"

    def line_received(self, line: Line, rssi_dbm: Optional[int]) -> bool:
        """Take in one line. Returns True if it belonged to the current burst."""
        # In NO_REPLY we still listen: the reply may only have been late.
        if self.current is None or self.state == DONE:
            return False
        if line.type == "ACK" and line.fields.get("cmd") == str(COMMAND):
            if line.fields.get("arg") != str(self.current.number):
                return False
            if self.state != RUNNING:
                self._run(self.current.sent)
            return True
        if line.type != "LT" or line.fields.get("tp") != str(self.current.number):
            return False
        try:
            k, n = int(line.fields["k"]), int(line.fields["n"])
        except (KeyError, ValueError):
            return False
        if not 1 <= k <= n:
            return False
        self.current.sent = n
        self.current.packets[k] = Packet(k, rssi_dbm, datetime.datetime.now())
        self._run(n - k)
        if k == n:
            self._finish()
        return True

    def _run(self, packets_to_come: int):
        # KestrelSAT numbers its packets, so we know when the last one is due
        # even if a long run of them is lost. Allow for it being 20% slow.
        self.state = RUNNING
        self._deadline = (self._clock() + 1.2 * INTERVAL_S * packets_to_come
                          + END_MARGIN_S)

    def _finish(self):
        self.state = DONE
        if self.current not in self.points:
            self.points.append(self.current)

    def stop(self):
        """The user ended the burst early. The point is not kept, because we
        cannot know how many packets were sent, so its loss is unknown."""
        if self.busy:
            self.state = DONE
            self.current = None

    def tick(self) -> bool:
        """Call a few times a second. Returns True if the state changed."""
        if not self.busy or self._clock() < self._deadline:
            return False
        if self.state == WAITING:
            self.state = NO_REPLY
        else:
            self._finish()
        return True

    def remove(self, point: TestPoint):
        self.points.remove(point)
        if self.current is point:
            self.current = None

    # -- files -------------------------------------------------------------
    def save(self, folder: str) -> List[str]:
        """Write both CSV files, replacing this session's earlier ones."""
        os.makedirs(folder, exist_ok=True)
        stem = os.path.join(folder, f"linktest_{self._started:%Y%m%d_%H%M%S}")
        summary, packets = stem + "_summary.csv", stem + "_packets.csv"

        def number(value, decimals=2):
            return "" if value is None else round(value, decimals)

        def power(point):
            return "" if point.radio_power is None else point.radio_power

        with open(summary, "w", newline="", encoding="utf-8") as f:
            out = csv.writer(f)
            out.writerow(["test_point", "range_m", "note", "radio_power", "time", "sent",
                          "received", "loss_percent", "rssi_mean_dBm", "rssi_std_dB",
                          "rssi_min_dBm", "rssi_max_dBm"])
            for p in self.points:
                out.writerow([p.number, p.range_m, p.note, power(p),
                              f"{p.when:%Y-%m-%d %H:%M:%S}", p.sent, p.received,
                              number(p.loss_percent), number(p.mean), number(p.std_dev),
                              min(p.rssi, default=""), max(p.rssi, default="")])
        with open(packets, "w", newline="", encoding="utf-8") as f:
            out = csv.writer(f)
            out.writerow(["test_point", "range_m", "note", "radio_power", "packet",
                          "rssi_dBm", "time"])
            for p in self.points:
                for k in sorted(p.packets):
                    got = p.packets[k]
                    out.writerow([p.number, p.range_m, p.note, power(p), k,
                                  "" if got.rssi_dbm is None else got.rssi_dbm,
                                  f"{got.when:%Y-%m-%d %H:%M:%S.%f}"[:-3]])
        return [summary, packets]
