#!/usr/bin/env python3
"""Gateway of the agent sandbox: the only way out of the internal network of the agent containers.

Runs in a container (image ptstate/py) that is attached to the internal network and to an ordinary one.

  - An HTTP proxy on port 3128 that accepts only CONNECT to the hosts listed in PROXY_ALLOW
    ("host:port,host:port"); the CLI of the agent reaches a hosted model through it (HTTPS_PROXY).
  - TCP relays listed in PROXY_RELAY ("listen_port=host:port,..."); the CLI reaches a self-hosted
    server through one of them. If PROXY_THINKING_BUDGET is a positive number N, a relay reads the HTTP
    requests and sets, in the body of every POST to /v1/messages, the member "thinking" to
    {"type": "enabled", "budget_tokens": N}; nothing else is changed. (The CLI asks a model that it does
    not know for reasoning of a length that the model chooses; this gives the reasoning of every response
    a fixed limit, which the server enforces.)

Every connection is written to the standard output as "time verdict target", so that the log shows what
the sandbox talked to. Python standard library only.
"""

import asyncio
import json
import os
import sys
import time


def log(verdict, target):
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {verdict} {target}", flush=True)


async def pipe(reader, writer):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError, OSError):
        pass
    finally:
        try:
            writer.close()
        except OSError:
            pass


async def join(r1, w1, r2, w2):
    await asyncio.gather(pipe(r1, w2), pipe(r2, w1))


def make_connect_handler(allowed):
    async def handle(reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=30)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError):
            writer.close()
            return
        parts = head.split(b"\r\n", 1)[0].decode("latin-1").split()
        target = parts[1].lower() if len(parts) >= 2 else ""
        if len(parts) < 3 or parts[0].upper() != "CONNECT" or target not in allowed:
            log("DENY", f"{parts[0] if parts else '?'} {target}")
            writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        host, _, port = target.rpartition(":")
        try:
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(host, int(port)), timeout=30)
        except (OSError, asyncio.TimeoutError) as e:
            log("FAIL", f"{target} ({type(e).__name__})")
            writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        log("ALLOW", target)
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        await join(reader, writer, up_r, up_w)

    return handle


def make_relay_handler(host, port):
    async def handle(reader, writer):
        try:
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=30)
        except (OSError, asyncio.TimeoutError) as e:
            log("FAIL", f"relay {host}:{port} ({type(e).__name__})")
            writer.close()
            return
        log("RELAY", f"{host}:{port}")
        await join(reader, writer, up_r, up_w)

    return handle


def make_http_relay_handler(host, port, budget):
    """A relay that understands HTTP requests: every request goes to the server on a connection of its
    own, a POST to /v1/messages with the reasoning budget set, and the response is passed back as it is."""

    async def handle(reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=600)
            lines = head[:-4].split(b"\r\n")
            method, path = (lines[0].decode("latin-1").split() + ["", ""])[:2]
            headers, length, chunked = [], 0, False
            for h in lines[1:]:
                name = h.split(b":", 1)[0].strip().lower()
                if name == b"content-length":
                    length = int(h.split(b":", 1)[1])
                elif name == b"transfer-encoding":
                    chunked = True
                elif name != b"connection":
                    headers.append(h)
            if chunked:
                log("FAIL", f"relay {host}:{port} (request with chunked body)")
                writer.write(b"HTTP/1.1 501 Not Implemented\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                await writer.drain()
                writer.close()
                return
            body = await reader.readexactly(length) if length else b""
            verdict = "RELAY"
            if method == "POST" and path.split("?")[0] == "/v1/messages":
                try:
                    data = json.loads(body)
                    data["thinking"] = {"type": "enabled", "budget_tokens": budget}
                    body = json.dumps(data).encode()
                    verdict = f"RELAY budget={budget}"
                except (ValueError, TypeError):
                    verdict = "RELAY unchanged(body)"
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=30)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError,
                OSError, ValueError) as e:
            if not isinstance(e, asyncio.IncompleteReadError) or e.partial:
                log("FAIL", f"relay {host}:{port} ({type(e).__name__})")
            writer.close()
            return
        log(verdict, f"{host}:{port} {method} {path.split('?')[0]}")
        up_w.write(b"\r\n".join([lines[0], *headers, b"Content-Length: " + str(len(body)).encode(),
                                 b"Connection: close", b"", b""]) + body)
        try:
            await up_w.drain()
        except (ConnectionError, OSError):
            pass
        # The client may close its side (an aborted request); then the server side is closed as well.
        await join(reader, writer, up_r, up_w)

    return handle


async def main():
    allowed = {x.strip().lower() for x in os.environ.get("PROXY_ALLOW", "").split(",") if x.strip()}
    servers = [await asyncio.start_server(make_connect_handler(allowed), "0.0.0.0", 3128)]
    budget = int(os.environ.get("PROXY_THINKING_BUDGET") or 0)
    for item in os.environ.get("PROXY_RELAY", "").split(","):
        if not item.strip():
            continue
        listen, _, target = item.strip().partition("=")
        host, _, port = target.rpartition(":")
        handler = make_http_relay_handler(host, int(port), budget) if budget > 0 else make_relay_handler(host, int(port))
        servers.append(await asyncio.start_server(handler, "0.0.0.0", int(listen), limit=1 << 20))
    log("START", f"allow={sorted(allowed)} relays={os.environ.get('PROXY_RELAY', '')} thinking_budget={budget}")
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
