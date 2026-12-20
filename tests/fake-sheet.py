#!/usr/bin/env python3
import argparse
import json
import socket
import ssl
import sys
import time

def read_request(conn):
    data = b""
    while b"\r\n\r\n" not in data:
        part = conn.recv(4096)
        if not part:
            return None
        data += part
    head, _, rest = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    fields = lines[0].split(" ")
    if len(fields) < 3:
        return None
    method, path = fields[0], fields[1]
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        if name:
            headers[name.strip().lower()] = value.strip()
    try:
        length = int(headers.get("content-length", "0"))
    except ValueError:
        length = 0
    body = rest
    while len(body) < length:
        part = conn.recv(4096)
        if not part:
            break
        body += part
    return {
        "method": method,
        "path": path,
        "headers": headers,
        "body": body[:length].decode("utf-8", "replace"),
    }

def host_answer(request, starts):
    try:
        body = json.loads(request["body"] or "{}")
    except ValueError:
        body = {}
    path = request["path"]
    if path == "/host/start":
        return 200, {"ok": True, "session": "sess-%d" % (starts + 1), "code": "ABC123",
                     "code_expires": 123456}
    if path in ("/host/heartbeat", "/host/stop"):
        return 200, {"ok": True}
    if path == "/host/join":
        if body.get("code") == "GOOD":
            return 200, {"ok": True, "name": "Hosty", "address": "192.0.2.10", "port": 6112,
                         "key": "join-key", "fingerprint": "fp123", "passcode": "join-pw"}
        if body.get("code") == "NOPW":
            return 200, {"ok": True, "name": "Hosty", "address": "192.0.2.10", "port": 6112,
                         "key": "join-key", "fingerprint": "fp123"}
        if body.get("code") == "BAD":
            return 200, {"ok": True, "name": "Bad\nName", "address": "192.0.2.10", "port": 6112,
                         "key": "join-key", "fingerprint": "fp123"}
        if body.get("code") == "NOFP":
            return 200, {"ok": True, "name": "Hosty", "address": "192.0.2.10", "port": 6112,
                         "key": "join-key"}
        if body.get("code") == "OFF":
            return 403, {"ok": False, "why": "invites"}
        return 404, {"ok": False, "why": "unknown code"}
    return 404, {"ok": False, "why": "unknown route"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--port-file", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--seconds", type=float, default=15.0, help="how long to listen")
    parser.add_argument("--host", action="store_true", help="answer the host-session routes")
    args = parser.parse_args()

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    server.settimeout(1.0)
    with open(args.port_file, "w", encoding="ascii") as port_file:
        port_file.write(str(server.getsockname()[1]))
    log = open(args.log, "a", encoding="utf-8", buffering=1)
    print("listening on 127.0.0.1:%d" % server.getsockname()[1], flush=True)
    starts = 0
    end = time.time() + args.seconds
    while time.time() < end:
        try:
            raw, _ = server.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            conn = context.wrap_socket(raw, server_side=True)
            request = read_request(conn)
            if request:
                log.write(json.dumps(request) + "\n")
                status = 200
                answer = {"ok": True}
                if args.host:
                    status, answer = host_answer(request, starts)
                    if request["path"] == "/host/start":
                        starts += 1
                body = json.dumps(answer).encode("utf-8")
                reason = "OK" if status == 200 else "Not Found"
                conn.sendall(("HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
                              % (status, reason, len(body))).encode("ascii") + body)
            conn.close()
        except (ssl.SSLError, OSError) as exc:
            print("fake-sheet: %s" % exc, file=sys.stderr, flush=True)
            try:
                raw.close()
            except OSError:
                pass
    server.close()
    log.close()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
