"""The KestrelSAT line format: checking lines, and counting the ones that got lost.

    $TP,42,I_mA:12.31,V:3.712*44

is a type, a sequence number, name:value fields, and a checksum. The full
description is PROTOCOL.md in astro-331-public/05b_lab-code. Pure text in,
packets out: no UI.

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

from dataclasses import dataclass, field
from typing import Dict, List, Optional

SEQ_MODULUS = 1 << 16
# A jump larger than this is a KestrelSAT that restarted, not lost lines.
MAX_PLAUSIBLE_GAP = 1000


@dataclass
class Line:
    """One line that passed its checksum."""
    type: str
    seq: int
    fields: Dict[str, str] = field(default_factory=dict)
    values: List[str] = field(default_factory=list)   # fields that had no name


def checksum(text: str) -> int:
    """XOR of every character, as in the NMEA sentences GPS receivers send."""
    result = 0
    for byte in text.encode("utf-8"):
        result ^= byte
    return result


def build_line(line_type: str, seq: int, **fields) -> str:
    """Make a line (without its newline). Used by the simulator and the tests."""
    body = ",".join([line_type, str(seq)] + [f"{k}:{v}" for k, v in fields.items()])
    return f"${body}*{checksum(body):02X}"


def looks_framed(text: str) -> bool:
    """True if text contains, or tries to contain, a $ line."""
    return "$" in text and ("*" in text or text.lstrip().startswith("$"))


def parse_line(text: str) -> Optional[Line]:
    """Return the packet in a line, or None if there is no intact one.

    Starts from the last $, because losing a radio packet can glue the front of
    one line onto the next. The checksum keeps that from inventing data.
    """
    start = text.rfind("$")
    if start < 0:
        return None
    body, star, given = text[start + 1:].rstrip().rpartition("*")
    if not star or len(given) != 2:
        return None
    try:
        if int(given, 16) != checksum(body):
            return None
        line_type, seq, *rest = body.split(",")
        line = Line(line_type, int(seq))
    except ValueError:
        return None
    if not line_type or not 0 <= line.seq < SEQ_MODULUS:
        return None
    for item in rest:
        name, colon, value = item.partition(":")
        if colon:
            line.fields[name] = value
        else:
            line.values.append(item)
    return line


class LineCounter:
    """Counts good, damaged and missing lines from their sequence numbers."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.good = 0
        self.bad = 0
        self.lost = 0
        self.restarts = 0
        self._last_seq = None

    def add_bad(self):
        self.bad += 1

    def add_good(self, seq: int):
        self.good += 1
        if self._last_seq is not None:
            gap = (seq - self._last_seq - 1) % SEQ_MODULUS
            if gap <= MAX_PLAUSIBLE_GAP:
                self.lost += gap
            else:
                self.restarts += 1
        self._last_seq = seq
