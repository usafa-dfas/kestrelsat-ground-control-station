"""Saves $ lines as CSV files, next to the text log.

While logging is on, every kind of data line goes to its own file: for a log
called run1.txt, test points go to run1_TP.csv and heartbeats to run1_HB.csv.
A test that sends different fields starts another file (run1_TP_2.csv), so each
file is a clean table with one header row.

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
import os
from typing import Dict, List, Optional, Tuple

from .telemetry import Line

# Answers to commands belong in the text log, not in a table.
NOT_SAVED = ("ACK", "ERR")


class DataLog:
    def __init__(self, log_path: str):
        self._stem = os.path.splitext(log_path)[0]
        self._files: Dict[Tuple, tuple] = {}       # (type, field names) -> (file, writer)
        self.paths: List[str] = []

    def write(self, line: Line, rssi_dbm: Optional[int]):
        if line.type in NOT_SAVED or not line.fields:
            return
        # The filler in a link-test packet is not data.
        fields = {k: v for k, v in line.fields.items() if k != "pad"}
        kind = (line.type, tuple(fields))
        if kind not in self._files:
            self._files[kind] = self._open(line.type, fields)
        now = datetime.datetime.now()
        self._files[kind][1].writerow(
            [f"{now:%Y-%m-%d %H:%M:%S.%f}"[:-3], line.seq,
             "" if rssi_dbm is None else rssi_dbm, *fields.values()])

    def _open(self, line_type: str, fields):
        count = sum(1 for used in self._files if used[0] == line_type)
        # The type came over the link, so keep only what is safe in a file name.
        name = "".join(c for c in line_type if c.isalnum()) or "data"
        path = f"{self._stem}_{name}" + (f"_{count + 1}" if count else "") + ".csv"
        file = open(path, "w", newline="", encoding="utf-8")
        writer = csv.writer(file)
        writer.writerow(["pc_time", "seq", "rssi_dBm", *fields])
        self.paths.append(path)
        return file, writer

    def flush(self):
        for file, _ in self._files.values():
            file.flush()

    def close(self):
        for file, _ in self._files.values():
            file.close()
        self._files.clear()
