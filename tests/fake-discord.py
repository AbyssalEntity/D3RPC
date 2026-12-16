#!/usr/bin/env python3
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
            continue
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
                        help="close the connection after its first presence reply")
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
