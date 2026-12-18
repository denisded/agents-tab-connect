"""Chrome native host. One request at a time, without an HTTP listener."""

import json
import os
import queue
import secrets
import struct
import sys
import threading
import time
from multiprocessing import AuthenticationError
from multiprocessing.connection import Listener

from .channel import KEY, ORIGIN, STATE, address
from .protocol import filter_result, validate

MAX_MESSAGE = 2_000_000
HEADER = struct.Struct("=I")


def send(message):
    data = json.dumps(message, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(HEADER.pack(len(data)) + data)
    sys.stdout.buffer.flush()


def receive():
    header = sys.stdin.buffer.read(HEADER.size)
    if not header:
        return None
    size, = HEADER.unpack(header)
    if not 0 < size <= MAX_MESSAGE:
        raise ValueError("invalid native message length")
    return json.loads(sys.stdin.buffer.read(size))


def exchange(payload, replies):
    job = validate(payload)
    identifier = secrets.token_hex(16)
    send({"id": identifier, "job": job})
    deadline = time.monotonic() + 12
    while True:
        # A previous navigation may have finished after its caller timed out.
        reply = replies.get(timeout=max(0, deadline - time.monotonic()))
        if reply.get("id") == identifier:
            return filter_result(payload, reply["result"])


def serve(listener, replies):
    while True:
        try:
            with listener.accept() as client:
                if not client.poll(5):
                    continue
                try:
                    payload = json.loads(client.recv_bytes(65536))
                    result = exchange(payload, replies)
                except (KeyError, ValueError, TypeError, AttributeError):
                    result = {"error": "invalid_request_or_reply"}
                except queue.Empty:
                    result = {"error": "chrome_timeout"}
                client.send_bytes(json.dumps(result, ensure_ascii=False).encode())
        except (AuthenticationError, EOFError, OSError):
            continue


def main():
    if len(sys.argv) < 2 or sys.argv[1] != ORIGIN:
        raise SystemExit("Start the host from Agents Chrome Connect.")
    if os.name == "nt":
        import msvcrt

        for stream in (sys.stdin, sys.stdout):
            msvcrt.setmode(stream.fileno(), os.O_BINARY)
    STATE.mkdir(mode=0o700, exist_ok=True)
    if STATE.is_symlink() or STATE.is_junction():
        raise SystemExit("Invalid state directory")
    if os.name != "nt" and (STATE.stat().st_uid != os.getuid() or STATE.stat().st_mode & 0o077):
        raise SystemExit("Private state directory required")
    key = secrets.token_bytes(32)
    replies = queue.Queue(maxsize=4)
    with Listener(address(key), authkey=key) as listener:
        pending = KEY.with_suffix(f".{os.getpid()}.tmp")
        with pending.open("xb") as file:
            if os.name != "nt":
                os.fchmod(file.fileno(), 0o600)
            file.write(key)
        pending.replace(KEY)
        try:
            send({"ready": True})
            threading.Thread(target=serve, args=(listener, replies), daemon=True).start()
            try:
                while (reply := receive()) is not None:
                    try:
                        replies.put_nowait(reply)
                    except queue.Full:
                        pass
            except ValueError:
                raise SystemExit("Invalid native message") from None
        finally:
            if KEY.exists() and KEY.read_bytes() == key:
                KEY.unlink()
