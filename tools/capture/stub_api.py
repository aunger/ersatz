#!/usr/bin/env python3
"""A stand-in for the Messages API that records each request and answers with a fixed reply.

Point Claude Code at it with ANTHROPIC_BASE_URL, and what Claude Code would
have sent to the model is in the recorded requests. Run by hand:

    stub_api.py [--port N] [--out DIR] [--reply TEXT]

It prints the port it listens on, then serves until interrupted. capture.py
starts one on a thread of its own for each run.
"""

import argparse
import json
import pathlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOT_FOUND = b'{"type":"error","error":{"type":"not_found_error","message":"stub"}}'


def event(name, data):
    return ("event: %s\ndata: %s\n\n" % (name, json.dumps(data))).encode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def record(self, body):
        request = {"method": self.command, "path": self.path,
                   "headers": dict(self.headers.items())}
        try:
            request["body"] = json.loads(body) if body else None
        except ValueError:
            request["body_text"] = body.decode("utf-8", "replace")
        with self.server.lock:
            self.server.requests.append(request)
            number = request["n"] = len(self.server.requests)
        if self.server.out:
            path = self.server.out / ("%05d.json" % number)
            path.write_text(json.dumps(request, indent=1, ensure_ascii=False), encoding="utf-8")
        return request

    def send(self, status, content_type, payload):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self.record(b"")
        self.send(404, "application/json", NOT_FOUND)

    def do_POST(self):
        request = self.record(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        if self.path.split("?")[0].endswith("/count_tokens"):
            return self.send(200, "application/json", b'{"input_tokens":1}')
        if not is_messages(request):
            return self.send(404, "application/json", NOT_FOUND)
        body = request.get("body") or {}
        message = {"id": "msg_stub", "type": "message", "role": "assistant",
                   "model": body.get("model", "stub"), "content": [], "stop_reason": None,
                   "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
        reply = self.server.reply
        if not body.get("stream"):
            message.update(content=[{"type": "text", "text": reply}], stop_reason="end_turn")
            return self.send(200, "application/json", json.dumps(message).encode())
        self.send(200, "text/event-stream", b"".join([
            event("message_start", {"type": "message_start", "message": message}),
            event("content_block_start", {"type": "content_block_start", "index": 0,
                                          "content_block": {"type": "text", "text": ""}}),
            event("content_block_delta", {"type": "content_block_delta", "index": 0,
                                          "delta": {"type": "text_delta", "text": reply}}),
            event("content_block_stop", {"type": "content_block_stop", "index": 0}),
            event("message_delta", {"type": "message_delta",
                                    "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                    "usage": {"output_tokens": 1}}),
            event("message_stop", {"type": "message_stop"}),
        ]))


def is_messages(request):
    """Whether a recorded request is a call to the Messages endpoint itself."""
    return request["method"] == "POST" and request["path"].split("?")[0].endswith("/v1/messages")


def serve(port=0, out=None, reply="ok"):
    """Return a server on 127.0.0.1 that answers every Messages request with `reply`.

    It keeps each request in its `requests` list, and as a JSON file in the
    directory `out` if one is given. Port 0 picks a free port.
    """
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.out, server.reply = out, reply
    server.requests, server.lock = [], threading.Lock()
    return server


def start(server):
    """Serve on a thread of its own, until the server's shutdown() is called."""
    # serve_forever() polls for the shutdown twice a second unless told
    # otherwise, and each shutdown() would wait for the next poll.
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01},
                     daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=0, help="0, the default, picks a free port")
    parser.add_argument("--out", type=pathlib.Path, help="directory for one JSON file per request")
    parser.add_argument("--reply", default="ok", help="the text every Messages request is answered with")
    options = parser.parse_args()
    if options.out:
        options.out.mkdir(parents=True, exist_ok=True)
    server = serve(options.port, options.out, options.reply)
    print(server.server_address[1], flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
