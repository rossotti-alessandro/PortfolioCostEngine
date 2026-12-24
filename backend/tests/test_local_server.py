"""SC-1.10: the one client for local model servers talks to this machine only and sends the options given."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from pce.extraction import local_server


@pytest.mark.parametrize("url", ["http://127.0.0.1:8091", "http://localhost:1/", "http://[::1]:9"])
def test_loopback_urls_are_accepted(url):
    assert local_server.check_url(url)


@pytest.mark.parametrize(
    "url", ["https://api.example.com", "http://10.0.0.5:8091", "http://127.0.0.1.evil.io"]
)
def test_any_other_host_is_refused(url):
    with pytest.raises(local_server.NotLoopback):
        local_server.chat(url, "page text")


def test_chat_sends_the_question_and_options_and_never_uses_a_proxy(monkeypatch):
    seen = {}

    class Server(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"choices": []}')

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")  # nothing listens there
    monkeypatch.setenv("no_proxy", "")
    content = local_server.picture(b"png", "What is this?")
    got = local_server.chat(f"http://127.0.0.1:{srv.server_port}/", content, max_tokens=5, stop=["END"])
    srv.server_close()
    assert got == {"choices": []}
    assert seen["path"] == "/v1/chat/completions"
    assert seen["body"] == {
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "max_tokens": 5,
        "stop": ["END"],
    }
    assert content[0]["image_url"]["url"] == "data:image/png;base64,cG5n"
