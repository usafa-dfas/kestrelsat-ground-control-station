"""What the app knows about the link to KestrelSAT.

Sits between the serial port and the monitor. In Remote Connection it unwraps
XBee API frames; on either connection it checks $ lines, watches the heartbeat,
counts lost lines, and notices when a command gets no reply. It holds no
widgets: the app asks it for text to show.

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

import time
from typing import List, Optional, Tuple

from . import telemetry, xbee_api

DIRECT = "direct"
REMOTE = "remote"

# Replies are expected well inside this. It covers a busy channel, not a slow lab.
COMMAND_TIMEOUT_S = 2.0
RADIO_CHECK_TIMEOUT_S = 1.5
HEARTBEAT_LATE_S = 3.0
HEARTBEAT_LOST_S = 10.0

# Settings read from the ground XBee on connecting.
RADIO_SETTINGS = ("AP", "AO", "ID", "CH")
GROUND_PROFILE = "KestrelSAT_ground_profile_2014.xpro"

MAX_POWER = 4                    # XBee PL setting: 0 is the weakest, 4 the strongest

Message = Tuple[str, str]        # (text, monitor message type)
Chunk = Tuple[bytes, Optional[int]]   # (data, RSSI in dBm or None over USB)


class Link:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self.mode = DIRECT
        self.decoder = xbee_api.ApiDecoder()
        self.counter = telemetry.LineCounter()
        self.reset(DIRECT)

    @property
    def remote(self) -> bool:
        return self.mode == REMOTE

    def reset(self, mode: str):
        """Start afresh for a new connection."""
        self.mode = mode
        self.decoder.reset()
        self.counter.reset()
        self.rssi_dbm: Optional[int] = None
        self.last_line_time: Optional[float] = None
        self.sat_power: Optional[int] = None           # None until we set it
        self._requested_power = MAX_POWER
        self._sat_address = (xbee_api.BROADCAST, False)
        self._remote_deadline: Optional[float] = None
        self.pending_command: Optional[str] = None     # waiting for its ACK
        self.unanswered_command: Optional[str] = None  # gave up waiting
        self._command_deadline = 0.0
        self._radio = {}
        self._radio_deadline: Optional[float] = None
        self._frame_id = 0

    # -- outgoing ----------------------------------------------------------
    def _next_frame_id(self) -> int:
        self._frame_id = self._frame_id % 255 + 1      # 1-255; 0 means "no reply"
        return self._frame_id

    def wrap(self, data: bytes) -> bytes:
        """Turn text to send into the bytes the port needs."""
        if not self.remote:
            return data
        return xbee_api.transmit(data, self._next_frame_id())

    def radio_check(self) -> bytes:
        """Frames that ask the ground XBee for its settings."""
        self._radio = {}
        self._radio_deadline = self._clock() + RADIO_CHECK_TIMEOUT_S
        return b"".join(xbee_api.at_query(name, self._next_frame_id())
                        for name in RADIO_SETTINGS)

    def set_satellite_power(self, level: int) -> bytes:
        """Frame that sets the transmit power of KestrelSAT's XBee."""
        self._requested_power = level
        return self._remote_at("PL", bytes([level]))

    def read_uplink_rssi(self) -> bytes:
        """Frame that asks KestrelSAT's XBee how strongly it hears us."""
        return self._remote_at("DB")

    def _remote_at(self, command: str, value: bytes = b"") -> bytes:
        self._remote_deadline = self._clock() + COMMAND_TIMEOUT_S
        address, wide = self._sat_address
        return xbee_api.remote_at(command, value, self._next_frame_id(), address, wide)

    def command_sent(self, text: str):
        """Start waiting for an ACK, if this was a command and the firmware
        on the other end is known to send them."""
        self.unanswered_command = None
        self.pending_command = None
        number = text.strip().partition(",")[0]
        if number.isdigit() and self.counter.good:
            self.pending_command = text.strip()
            self._command_deadline = self._clock() + COMMAND_TIMEOUT_S

    # -- incoming ----------------------------------------------------------
    def unwrap(self, data: bytes) -> Tuple[List[Chunk], List[Message]]:
        """Split received bytes into (text with its signal strength, notices).

        Each radio packet is its own chunk, so its RSSI stays with its text.
        """
        if not self.remote:
            return [(data, None)], []
        chunks = []
        notices = []
        for frame in self.decoder.feed(data):
            if isinstance(frame, xbee_api.RxPacket):
                self.rssi_dbm = frame.rssi_dbm
                self._sat_address = (frame.source, frame.wide)
                chunks.append((frame.data, frame.rssi_dbm))
            elif isinstance(frame, xbee_api.TxStatus):
                if not frame.ok:
                    notices.append((f"The ground XBee could not send: {frame.text}.",
                                    "ERROR"))
            elif isinstance(frame, xbee_api.AtResponse) and frame.status == 0:
                self._radio[frame.command] = frame.number
            elif isinstance(frame, xbee_api.RemoteAtResponse):
                notices += self._remote_reply(frame)
        if self._radio_deadline and all(n in self._radio for n in RADIO_SETTINGS):
            notices += self._radio_report()
        return chunks, notices

    def _remote_reply(self, reply: xbee_api.RemoteAtResponse) -> List[Message]:
        if reply.status != 0:
            if self._remote_deadline is None:
                return []
            self._remote_deadline = None
            return [("KestrelSAT's radio did not accept the setting "
                     f"(status {reply.status}).", "ERROR")]
        self._remote_deadline = None
        if reply.command == "DB":
            return [(f"KestrelSAT hears this station at {-reply.number} dBm.", "SYSTEM")]
        if reply.command == "PL":
            self.sat_power = self._requested_power
            return [(f"KestrelSAT's radio power is now {self.sat_power}. It returns to "
                     f"{MAX_POWER} when KestrelSAT loses power.", "SYSTEM")]
        return []

    def line_received(self, text: str) -> Optional[telemetry.Line]:
        """Check one line. Returns the packet, or None for ordinary text."""
        line = telemetry.parse_line(text)
        if line is None:
            if telemetry.looks_framed(text) and self.counter.good:
                self.counter.add_bad()
            return None
        self.counter.add_good(line.seq)
        self.last_line_time = self._clock()
        if line.type in ("ACK", "ERR") and self.pending_command is not None:
            if line.fields.get("cmd") == self.pending_command.partition(",")[0]:
                self.pending_command = None
        return line

    # -- timeouts and status -----------------------------------------------
    def tick(self) -> List[Message]:
        """Call a few times a second. Returns anything worth telling the user."""
        now = self._clock()
        notices = []
        if self._radio_deadline is not None and now >= self._radio_deadline:
            notices += self._radio_report()
        if self._remote_deadline is not None and now >= self._remote_deadline:
            self._remote_deadline = None
            notices.append(("KestrelSAT's radio did not answer.", "ERROR"))
        if self.pending_command is not None and now >= self._command_deadline:
            command, self.pending_command = self.pending_command, None
            self.unanswered_command = command
            notices.append((
                f"No reply to '{command}' within {COMMAND_TIMEOUT_S:g} s. It may not have "
                "reached KestrelSAT. Click Resend to try again.", "ERROR"))
        return notices

    def _radio_report(self) -> List[Message]:
        """Say whether the ground XBee is set up correctly. Runs once."""
        self._radio_deadline = None
        radio = self._radio
        if not radio:
            return [("The ground XBee did not answer. Check the port, and in XCTU load "
                     f"{GROUND_PROFILE} (115200 baud, API mode).", "ERROR")]
        problems = []
        if radio.get("AP", 1) != 1:
            problems.append(f"API mode AP is {radio['AP']}, not 1")
        if radio.get("AO", 2) != 2:
            problems.append(f"AO is {radio['AO']}, not 2, so there will be no RSSI")
        if problems:
            return [(f"Ground XBee settings: {'; '.join(problems)}. In XCTU, load "
                     f"{GROUND_PROFILE}.", "ERROR")]
        pan = f"{radio['ID']:X}" if "ID" in radio else "unknown"
        channel = f"{radio['CH']:X}" if "CH" in radio else "unknown"
        return [(f"Ground XBee ready: PAN ID {pan}, channel {channel}. "
                 "KestrelSAT's XBee must match both.", "SYSTEM")]

    def status(self) -> Tuple[str, str]:
        """(text, theme colour name) for the status bar. Text is empty when
        there is nothing to say: a direct link to firmware without $ lines."""
        if self.last_line_time is None:
            if not self.remote:
                return "", "fg_muted"
            parts = ["No KestrelSAT data yet"]
            if self.rssi_dbm is not None:
                parts = ["Receiving", f"RSSI {self.rssi_dbm} dBm"]
            return " | ".join(parts), "warn"
        age = self._clock() - self.last_line_time
        if age < HEARTBEAT_LATE_S:
            state, colour = "KestrelSAT alive", "ok"
        elif age < HEARTBEAT_LOST_S:
            state, colour = f"Last heard {age:.0f} s ago", "warn"
        else:
            state, colour = f"Link lost? Last heard {age:.0f} s ago", "error"
        parts = [state]
        if self.remote and self.rssi_dbm is not None:
            parts.append(f"RSSI {self.rssi_dbm} dBm")
        if self.sat_power is not None and self.sat_power < MAX_POWER:
            parts.append(f"Radio power {self.sat_power} of {MAX_POWER}")
            if colour == "ok":
                colour = "warn"
        parts.append(f"{self.counter.good} lines, {self.counter.lost} lost"
                     + (f", {self.counter.bad} damaged" if self.counter.bad else ""))
        return " | ".join(parts), colour
