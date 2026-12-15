#!/usr/bin/env python3
"""A stand-in for the bot's sheet endpoint, for testing the send without the bot.

  python3 tests/fake-sheet.py --cert cert.pem --key key.pem --port-file port --log log

It listens on 127.0.0.1, on a port it picks, and writes that port to --port-file. Every
request it gets is written to --log as one JSON line: method, path, headers and body. It
answers 200 {"ok":true} and closes, as the endpoint does for a sheet with a good key. Tests use
a certificate for localhost (tests/sheet_send_test.sh makes one), so the host's TLS check
is the real one.
"""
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--port-file", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--seconds", type=float, default=15.0, help="how long to listen")
    args = parser.parse_args()

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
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
                body = b'{"ok":true}'
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " +
                             str(len(body)).encode("ascii") + b"\r\nConnection: close\r\n\r\n" + body)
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
