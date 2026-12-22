"""XBee frames, the $ line format, the link monitor and the simulated radio.

No display needed.   Run:  python tests/test_link.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kestrelsat import link as link_mod, telemetry, xbee_api
from kestrelsat.simulator import SimulatedRadio

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def rx(data, rssi=40):
    """A received-packet frame, as the ground XBee delivers it."""
    return xbee_api.build_frame(bytes([0x81, 0, 0, rssi, 0]) + data)


print("XBee frames")
# This exact frame was sent from XCTU and received by KestrelSAT, 22 Dec 2026.
check(xbee_api.transmit(b"hello\n").hex(" ").upper()
      == "7E 00 0B 01 01 FF FF 00 68 65 6C 6C 6F 0A E1",
      "transmit() matches the frame proven on hardware")
frame, = xbee_api.ApiDecoder().feed(rx(b"hi\n", 45))
check(frame == xbee_api.RxPacket(0, -45, b"hi\n"), "0x81 frame gives data and RSSI")
long_address = bytes(range(8))
frame, = xbee_api.ApiDecoder().feed(
    xbee_api.build_frame(b"\x80" + long_address + b"\x32\x00ok"))
check(frame.rssi_dbm == -50 and frame.data == b"ok", "0x80 (64-bit address) frame too")
try:
    xbee_api.transmit(b"x" * 101)
    check(False, "over-long data is refused")
except ValueError:
    check(True, "over-long data is refused")

print("Frames split and damaged")
wanted = [rx(bytes([0x7E, i, 0x7E])) for i in range(40)]
stream = b"\x7Enoise" + b"".join(wanted)
rng = random.Random(1)
for _ in range(50):
    decoder, got, rest = xbee_api.ApiDecoder(), [], stream
    while rest:
        n = rng.randint(1, 30)
        got += decoder.feed(rest[:n])
        rest = rest[n:]
    if [g.data for g in got] != [bytes([0x7E, i, 0x7E]) for i in range(40)]:
        check(False, "random splits decode identically")
        break
else:
    check(True, "random splits decode identically, with 7E inside the data")
damaged = bytearray(rx(b"one\n") + rx(b"two\n") + rx(b"three\n"))
damaged[len(rx(b"one\n")) + 9] ^= 0x10
got = [f.data for f in xbee_api.ApiDecoder().feed(bytes(damaged))]
check(got == [b"one\n", b"three\n"], "a damaged frame is dropped, its neighbours survive")

print("Line format")
text = telemetry.build_line("TP", 42, I_mA=12.31, V=3.712)
check(text == "$TP,42,I_mA:12.31,V:3.712*44", "example line in PROTOCOL.md is right")
line = telemetry.parse_line(text + "\r")
check(line.type == "TP" and line.seq == 42 and line.fields["V"] == "3.712", "parses back")
check(telemetry.parse_line(text.replace("12.31", "12.32")) is None, "wrong checksum is refused")
check(telemetry.parse_line("Current(mA):12,Voltage(V):3") is None, "plain text is not a packet")
check(telemetry.parse_line("$TP,42,I_m" + text).seq == 42, "recovers the line after a cut-off one")
for junk in ("$", "$*", "$*00", "$TP*04", "$TP,x*00", "*", "$$$*24"):
    check(telemetry.parse_line(junk) is None, "junk %r is refused" % junk)

print("Counting lost lines")
counter = telemetry.LineCounter()
for seq in (10, 11, 14, 15):
    counter.add_good(seq)
check((counter.good, counter.lost) == (4, 2), "a gap of two is two lost")
counter = telemetry.LineCounter()
for seq in (65534, 65535, 0, 2):
    counter.add_good(seq)
check((counter.lost, counter.restarts) == (1, 0), "the count wraps from 65535 to 0")
counter.add_good(50000)
check((counter.lost, counter.restarts) == (1, 1), "a huge jump is a restart, not lost lines")

print("Link monitor")
clock = Clock()
link = link_mod.Link(clock)
link.reset(link_mod.DIRECT)
check(link.unwrap(b"\x7Eraw") == ([(b"\x7Eraw", None)], []), "direct link passes bytes through")
check(link.status()[0] == "", "direct link to old firmware shows no status")
link.command_sent("3")
check(link.pending_command is None, "old firmware is never expected to reply")
link.line_received(telemetry.build_line("HB", 1))
link.command_sent("40,3")
link.line_received(telemetry.build_line("ACK", 2, cmd=4))
check(link.pending_command == "40,3", "an ACK for another command does not count")
link.line_received(telemetry.build_line("ACK", 3, cmd=40))
check(link.pending_command is None, "the right ACK does")
link.command_sent("1")
clock.now += 2.1
notices = link.tick()
check(len(notices) == 1 and link.unanswered_command == "1" and not link.tick(),
      "a silent command is reported once, and can be resent")
clock.now += 3
check(link.status()[1] == "warn", "status turns amber when the heartbeat is late")
clock.now += 10
check(link.status()[1] == "error", "and red when it stops")

print("Ground radio check")


def radio_replies(link, **values):
    out = b""
    for name, value in values.items():
        out += xbee_api.build_frame(b"\x88\x01" + name.encode() + b"\x00" + bytes([value]))
    return link.unwrap(out)[1]


link.reset(link_mod.REMOTE)
link.radio_check()
notices = radio_replies(link, AP=1, AO=2, ID=8, CH=0x0C)
check(len(notices) == 1 and "PAN ID 8, channel C" in notices[0][0]
      and notices[0][1] == "SYSTEM", "a correct radio is reported ready")
link.reset(link_mod.REMOTE)
link.radio_check()
notices = radio_replies(link, AP=2, AO=0, ID=8, CH=0x0C)
check(notices[0][1] == "ERROR" and "AP is 2" in notices[0][0] and "RSSI" in notices[0][0],
      "wrong AP and AO are named")
link.reset(link_mod.REMOTE)
link.radio_check()
clock.now += 2
check("did not answer" in link.tick()[0][0], "a silent radio is reported")

print("Simulated KestrelSAT")


def run(range_m, command, seconds, seed=3):
    clock = Clock()
    radio = SimulatedRadio(range_m, seed=seed, clock=clock)
    link = link_mod.Link(clock)
    link.reset(link_mod.REMOTE)
    radio.write(link.radio_check() + link.wrap(command.encode() + b"\n"))
    lines, rssi, notices = [], [], []
    for _ in range(int(seconds / 0.01)):
        clock.now += 0.01
        chunks, new = link.unwrap(radio.read(radio.in_waiting))
        data = b"".join(chunk for chunk, _ in chunks)
        notices += new
        for text in data.decode().splitlines():
            line = link.line_received(text)
            if line:
                lines.append(line)
                rssi.append(link.rssi_dbm)
    return link, lines, rssi, notices


link, lines, rssi, notices = run(10, "40,3", 6)
burst = [l for l in lines if l.type == "LT"]
check("ready" in notices[0][0], "passes the ground radio check")
check(lines[0].type == "ACK" and lines[0].fields == {"cmd": "40", "arg": "3"}, "ACKs the burst")
check(len(burst) == 100 and link.counter.lost == 0, "100 packets, none lost, at 10 m")
check([l.fields["k"] for l in burst] == [str(k) for k in range(1, 101)], "numbered 1 to 100")
_, _, far_rssi, _ = run(200, "40,3", 6)
check(sum(far_rssi) / len(far_rssi) < sum(rssi) / len(rssi) - 20, "RSSI falls with range")
# Near the edge of range, over ten tries: some requests never reach KestrelSAT,
# and the bursts that do start arrive with packets missing.
tries = [run(200, "40,3", 6, seed)[1] for seed in range(10)]
arrived = [sum(l.type == "LT" for l in lines) for lines in tries]
check(0 in arrived, "at 200 m some burst requests are lost on the way up")
check(any(arrived) and max(arrived) < 100, "and every burst has losses: %s" % arrived)
_, lines, _, _ = run(10, "99", 0.5)
check(lines[0].type == "ERR", "an unknown command is refused, not ignored")

print()
if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("all link tests passed")
