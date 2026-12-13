import argparse
import json
import shlex
import socket
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

from thuum.human import read_wav, write_wav

RATE = 16000
MARK_AT, MARK_S, MARK_HZ = 1.0, 0.3, 1000
LEAD, GAP, TAIL = 3.0, 4.0, 2.0
BLOCK = RATE // 50


def program(args):
    t = np.arange(int(MARK_S * RATE)) / RATE
    parts = [np.zeros(int(MARK_AT * RATE), "<i2"), (12000 * np.sin(2 * np.pi * MARK_HZ * t)).astype("<i2")]
    parts.append(np.zeros(int(LEAD * RATE) - sum(map(len, parts)), "<i2"))
    schedule, at = [], LEAD
    for path in args.clips:
        clip = read_wav(path)
        schedule.append({"clip": path.name, "start": at, "end": at + len(clip) / RATE})
        parts += [clip, np.zeros(int(GAP * RATE), "<i2")]
        at += len(clip) / RATE + GAP
    write_wav(args.wav, np.concatenate(parts))
    args.schedule.write_text(json.dumps(schedule, indent=1))


def feed(args):
    data = read_wav(args.wav).tobytes()
    chunk = RATE // 10 * 2
    with open(args.fifo, "wb", buffering=0) as out:
        t0 = time.time()
        for i in range(0, len(data), chunk):
            out.write(data[i : i + chunk])
            ahead = t0 + (i + chunk) / (2 * RATE) - 0.2 - time.time()
            if ahead > 0:
                time.sleep(ahead)


def is_mark(block):
    spectrum = np.abs(np.fft.rfft(block.astype(float)))
    peak = np.argmax(spectrum[1:]) + 1
    return np.sqrt(np.mean(block.astype(float) ** 2)) > 4000 and abs(peak * RATE / len(block) - MARK_HZ) <= 50


def run(args):
    schedule = json.loads(args.schedule.read_text())
    control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    record = subprocess.Popen(
        [*shlex.split(args.recorder), "--raw", "--format=s16le", "--channels=1", f"--rate={RATE}", "--latency-msec=20"],
        stdout=subprocess.PIPE,
    )

    def drive(mark):
        for i, hold in enumerate(schedule):
            for at, down in ((hold["start"] - args.pre, 1), (hold["end"] + args.post, 0)):
                wait = mark + at - MARK_AT - time.time()
                if wait > 0:
                    time.sleep(wait)
                control.sendto(f"R grip {down}".encode(), ("127.0.0.1", 47811))
                print(f"{time.time():.3f} {i} {'press' if down else 'release'} {hold['clip']}", flush=True)

    started, driver, run_in, stop = time.time(), None, 0, None
    with open(args.recording, "wb") as out:
        while stop is None or time.time() < stop:
            raw = record.stdout.read(BLOCK * 2)
            if not raw:
                break
            now = time.time()
            out.write(raw)
            if driver is None:
                run_in = run_in + 1 if is_mark(np.frombuffer(raw, "<i2")) else 0
                if run_in == 3:
                    print(f"mark at {now:.3f}", flush=True)
                    driver = threading.Thread(target=drive, args=(now - 3 * BLOCK / RATE,))
                    driver.start()
                elif now - started > args.wait:
                    raise SystemExit(f"no mark heard in {args.wait:.0f} s")
            elif stop is None and not driver.is_alive():
                stop = now + TAIL
    record.terminate()


def main():
    parser = argparse.ArgumentParser(description="Recorded holds through the headset's microphone and the VR Shout binding")
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("program", help="join hold clips after a 1 kHz mark into one file and its schedule")
    p.add_argument("wav", type=Path)
    p.add_argument("schedule", type=Path)
    p.add_argument("clips", type=Path, nargs="+")
    p.set_defaults(func=program)
    p = sub.add_parser("feed", help="write a program into a pipe source at real time")
    p.add_argument("wav", type=Path)
    p.add_argument("fifo", type=Path)
    p.set_defaults(func=feed)
    p = sub.add_parser("run", help="record the capture source and hold the right grip around each clip, timed from the mark")
    p.add_argument("schedule", type=Path)
    p.add_argument("recording", type=Path)
    p.add_argument("--recorder", default="parecord")
    p.add_argument("--pre", type=float, default=0.5)
    p.add_argument("--post", type=float, default=0.6)
    p.add_argument("--wait", type=float, default=120)
    p.set_defaults(func=run)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
