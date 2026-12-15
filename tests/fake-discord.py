#!/usr/bin/env python3
"""A stand-in for Discord's desktop program, for testing the presence without Discord.

  python3 tests/fake-discord.py --dir /tmp/xdg            answer and print every presence
  python3 tests/fake-discord.py --dir /tmp/xdg --stall     accept, then never answer
  python3 tests/fake-discord.py --dir /tmp/xdg --close-after-first  drop the client after one reply
  python3 tests/fake-discord.py --dir /tmp/xdg --close-frame-after-first  send CLOSE and keep it open
  python3 tests/fake-discord.py --dir /tmp/xdg --seconds 60

Point the game's XDG_RUNTIME_DIR at the same folder. It makes discord-ipc-0 there, which
is where the game looks first. Every presence it receives is printed as one line of JSON,
so a test can look for a name, a picture key or a difficulty's hover.

--stall is for the check that a Discord which stops answering cannot hang the game: the
socket is accepted and then left unread and unanswered. --close-after-first closes each
client after its first presence reply, so a test can check that the host reconnects and
sends the same presence again without a new one. --close-frame-after-first instead sends
an opcode-2 CLOSE frame and keeps the socket open, so a queued CLOSE is tested too.
"""
import argparse
import json
import os
import socket
import struct
import sys
import threading
import time


def read_exactly(conn, count):
    data = b""
    while len(data) < count:
        part = conn.recv(count - len(data))
        if not part:
            return None
        data += part
    return data


def frame(op, payload):
    data = payload.encode("utf-8") if isinstance(payload, str) else payload
    return struct.pack("<II", op, len(data)) + data


def answer(conn, stall, close_after_first, close_frame_after_first):
    while True:
        head = read_exactly(conn, 8)
        if head is None:
            return
        op, length = struct.unpack("<II", head)
        body = read_exactly(conn, length) if length else b""
        if body is None:
            return
        if stall:
            continue  # read, but never answer: the game must not wait for this
        if op == 0:
            conn.sendall(frame(1, json.dumps({
                "cmd": "DISPATCH", "evt": "READY", "nonce": None,
                "data": {"v": 1, "config": {}, "user": {"id": "246810121416182022", "username": "fake"}},
            })))
            print("handshake", flush=True)
        elif op == 1:
            text = body.decode("utf-8", "replace")
            print(text, flush=True)
            try:
                nonce = json.loads(text).get("nonce")
            except ValueError:
                nonce = None
            conn.sendall(frame(1, json.dumps({"cmd": "SET_ACTIVITY", "evt": None,
                                              "nonce": nonce, "data": None})))
            if close_after_first:
                return
            if close_frame_after_first:
                conn.sendall(frame(2, json.dumps({"code": 1000, "message": "test close"})))
                while conn.recv(4096):
                    pass
                return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", required=True, help="the folder to put discord-ipc-0 in")
    parser.add_argument("--stall", action="store_true", help="never answer")
    parser.add_argument("--close-after-first", action="store_true",
                        help="close each client after its first presence reply")
    parser.add_argument("--close-frame-after-first", action="store_true",
                        help="send a CLOSE frame after the first presence reply and keep the socket open")
    parser.add_argument("--seconds", type=float, default=600, help="how long to listen")
    args = parser.parse_args()

    path = os.path.join(args.dir, "discord-ipc-0")
    if os.path.exists(path):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(path)
    server.listen(4)
    server.settimeout(1.0)
    end = time.time() + args.seconds
    print("listening on " + path, flush=True)

    # Each connection is answered on its own thread: a client that opens a second one (the game
    # does while it looks for Discord) must not be left waiting behind the first.
    def serve(conn):
        try:
            answer(conn, args.stall, args.close_after_first, args.close_frame_after_first)
        except OSError:
            pass
        finally:
            conn.close()

    while time.time() < end:
        try:
            conn, _ = server.accept()
        except socket.timeout:
            continue
        print("connection", flush=True)
        threading.Thread(target=serve, args=(conn,), daemon=True).start()
    server.close()
    os.unlink(path)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
