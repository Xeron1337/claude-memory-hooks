#!/usr/bin/env python3
"""A tiny search server for trying hooks/vault_recall.py: word overlap over a folder of notes.

Usage:  python3 tools/demo_search_server.py FOLDER [PORT]       (default port 8770)
It listens on this computer only and reads the folder again on every request, so it suits
hundreds of notes, not tens of thousands. Replace it with your own engine that returns the same JSON.
"""
import json
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer


def search(folder, query):
    """Notes sharing the most words with the query, best first."""
    want = {w for w in re.findall(r"\w{4,}", query.lower())}
    hits = []
    for root, _, files in os.walk(folder):
        for fn in files:
            if fn.endswith(".md"):
                try:
                    with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                except OSError as e:   # one locked note must not hide the others
                    print("not readable: %s" % e, file=sys.stderr)
                    continue
                got = want & set(re.findall(r"\w{4,}", (fn + " " + text).lower().replace("-", " ")))
                if got:
                    body = re.sub(r"\A---.*?\n---\s*", "", text, flags=re.S)
                    hits.append({"title": fn[:-3], "score": len(got), "snippet": body[:200]})
    return sorted(hits, key=lambda h: (-h["score"], h["title"]))[:10]


class Handler(BaseHTTPRequestHandler):
    """GET /api?q=text"""

    def do_GET(self):
        """Answer one search."""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("q", [""])[0]
        body = json.dumps({"hits": search(self.server.folder, q)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """Queries are private: do not print them."""


def serve(folder, port):
    """Create the server; the caller runs it."""
    server = HTTPServer(("127.0.0.1", port), Handler)
    server.folder = folder
    return server


if __name__ == "__main__":
    if len(sys.argv) < 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    serve(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8770).serve_forever()
