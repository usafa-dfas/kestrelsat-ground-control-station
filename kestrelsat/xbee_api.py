"""XBee API-mode frames: building them, and picking them out of a byte stream.

In Remote Connection the ground XBee runs in API mode (AP = 1). Every message
to or from it is wrapped in a frame:

    7E | length (2 bytes) | payload ... | checksum (1 byte)

The payload starts with a frame type. Only the few types KestrelSAT needs are
handled here. Pure bytes in, frames out: no UI and no serial port, so all of it
can be tested without hardware.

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

from dataclasses import dataclass
from typing import List, Union

START = 0x7E
BROADCAST = 0xFFFF
# Most data one 802.15.4 packet can carry.
MAX_DATA = 100
# No frame we expect is longer than this. A larger length field means the 7E
# was ordinary data, so skip it rather than wait for bytes that never come.
MAX_FRAME = 256

TX_16 = 0x01
AT_COMMAND = 0x08
RX_64 = 0x80
RX_16 = 0x81
AT_RESPONSE = 0x88
TX_STATUS = 0x89
REMOTE_AT_COMMAND = 0x17
REMOTE_AT_RESPONSE = 0x97

TX_STATUS_TEXT = {
    0x00: "sent",
    0x01: "no acknowledgment received",
    0x02: "the channel was busy",
    0x03: "purged",
}


@dataclass
class RxPacket:
    """Data that arrived over the air, with its signal strength."""
    source: int
    rssi_dbm: int
    data: bytes
    wide: bool = False           # True if source is a 64-bit address


@dataclass
class TxStatus:
    """What the ground XBee did with a packet we asked it to send."""
    frame_id: int
    status: int

    @property
    def ok(self) -> bool:
        return self.status == 0

    @property
    def text(self) -> str:
        return TX_STATUS_TEXT.get(self.status, f"error 0x{self.status:02X}")


@dataclass
class AtResponse:
    """Reply to a settings query sent to the ground XBee itself."""
    frame_id: int
    command: str
    status: int
    value: bytes

    @property
    def number(self) -> int:
        return int.from_bytes(self.value, "big")


@dataclass
class RemoteAtResponse:
    """Reply to a command sent over the air to another XBee's own settings."""
    frame_id: int
    command: str
    status: int                  # 0 = done, 4 = no reply came back
    value: bytes

    @property
    def number(self) -> int:
        return int.from_bytes(self.value, "big")


@dataclass
class OtherFrame:
    """A valid frame of a type we do not use."""
    frame_type: int
    payload: bytes


Frame = Union[RxPacket, TxStatus, AtResponse, RemoteAtResponse, OtherFrame]


def checksum(payload: bytes) -> int:
    return 0xFF - (sum(payload) & 0xFF)


def build_frame(payload: bytes) -> bytes:
    return (bytes([START]) + len(payload).to_bytes(2, "big") + payload
            + bytes([checksum(payload)]))


def transmit(data: bytes, frame_id: int = 1, destination: int = BROADCAST) -> bytes:
    """Frame that asks the ground XBee to send data over the air."""
    if len(data) > MAX_DATA:
        raise ValueError(
            f"{len(data)} bytes is too long for one radio packet (limit {MAX_DATA})")
    return build_frame(bytes([TX_16, frame_id]) + destination.to_bytes(2, "big")
                       + b"\x00" + data)


def at_query(command: str, frame_id: int = 1) -> bytes:
    """Frame that asks the ground XBee for one of its own settings."""
    return build_frame(bytes([AT_COMMAND, frame_id]) + command.encode("ascii"))


def remote_at(command: str, value: bytes = b"", frame_id: int = 1,
              destination: int = BROADCAST, wide: bool = False) -> bytes:
    """Frame that reads or sets one setting of another XBee over the air.

    With a value, the setting changes at once, but it is not saved: the other
    XBee goes back to its profile when it loses power.
    """
    # The frame has room for both kinds of address. The unused one is filled
    # with a code that means "see the other one".
    if wide:
        address = destination.to_bytes(8, "big") + b"\xFF\xFE"
    else:
        address = b"\xFF" * 8 + destination.to_bytes(2, "big")
    apply_now = b"\x02"
    return build_frame(bytes([REMOTE_AT_COMMAND, frame_id]) + address + apply_now
                       + command.encode("ascii") + value)


def parse_payload(payload: bytes) -> Frame:
    """Interpret the payload of a frame whose checksum already matched."""
    kind = payload[0] if payload else 0
    # Received data: address, RSSI (as a positive number of -dBm), options, data
    address_len = {RX_16: 2, RX_64: 8}.get(kind)
    if address_len and len(payload) >= address_len + 3:
        body = payload[1 + address_len:]
        return RxPacket(int.from_bytes(payload[1:1 + address_len], "big"),
                        -body[0], bytes(body[2:]), wide=kind == RX_64)
    if kind == TX_STATUS and len(payload) >= 3:
        return TxStatus(payload[1], payload[2])
    if kind == AT_RESPONSE and len(payload) >= 5:
        return AtResponse(payload[1], payload[2:4].decode("ascii", "replace"),
                          payload[4], bytes(payload[5:]))
    if kind == REMOTE_AT_RESPONSE and len(payload) >= 15:
        # type, frame ID, 64-bit address, 16-bit address, command, status, value
        return RemoteAtResponse(payload[1], payload[12:14].decode("ascii", "replace"),
                                payload[14], bytes(payload[15:]))
    return OtherFrame(kind, bytes(payload))


class ApiDecoder:
    """Turns a stream of bytes, split anywhere, into frames."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._buffer = bytearray()
        self.bytes_skipped = 0

    def feed(self, data: bytes) -> List[Frame]:
        self._buffer += data
        buf = self._buffer
        frames = []
        pos = 0
        while True:
            start = buf.find(START, pos)
            if start < 0:
                self.bytes_skipped += len(buf) - pos
                pos = len(buf)
                break
            self.bytes_skipped += start - pos
            pos = start
            if len(buf) - pos < 3:
                break                                  # header still arriving
            length = int.from_bytes(buf[pos + 1:pos + 3], "big")
            if not 1 <= length <= MAX_FRAME:
                self.bytes_skipped += 1
                pos += 1                               # not really a frame start
                continue
            if len(buf) - pos < length + 4:
                break                                  # rest still arriving
            payload = bytes(buf[pos + 3:pos + 3 + length])
            if checksum(payload) != buf[pos + 3 + length]:
                self.bytes_skipped += 1
                pos += 1                               # damaged: look again one byte on
                continue
            frames.append(parse_payload(payload))
            pos += length + 4
        del buf[:pos]
        return frames
