"""Limits of a web response read by composants.py: size, total duration, redirect, JSON shape. Loopback server only."""
import socket
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from component_case import composants as c  # noqa: E402
from verification_case import AvecSources, pypi  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            if self.path == "/large":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"x" * 5000)
            elif self.path == "/drip-body":
                self.send_response(200)
                self.end_headers()
                self.drip(b"x" * 30)
            elif self.path == "/drip-headers":
                self.wfile.write(b"HTTP/1.0 200 OK\r\nX-Slow: ")
                self.drip(b"x" * 30)
                self.wfile.write(b"\r\n\r\nok")
            elif self.path == "/cut":
                self.send_response(200)
                self.send_header("Content-Length", "10")
                self.end_headers()
                self.wfile.write(b"abc")
            elif self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/target")
                self.send_header("Content-Length", "1000000000")     # announced, never sent
                self.end_headers()
                self.server.release.wait(10)
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def drip(self, octets: bytes):
        for i in range(len(octets)):
            self.wfile.write(octets[i:i + 1])
            time.sleep(0.1)

    def log_message(self, *a):
        pass


class ResponseLimits(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.release = threading.Event()
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.release.set)

    def read(self, path: str, timeout: float = 2.0) -> bytes:
        reader = c.Lecteur({}, timeout)
        reader.bases["pypi"] = f"http://127.0.0.1:{self.server.server_port}"
        return reader.brut("pypi", path)[0]

    def assert_refused(self, path: str, error_type: str, timeout: float = 2.0):
        with self.assertRaises(c.SourceInjoignable) as raised:
            self.read(path, timeout)
        self.assertEqual(raised.exception.type_erreur, error_type)

    def test_response_too_large(self):
        with mock.patch.object(c, "MAX_BYTES", 1000, create=True):
            self.assert_refused("/large", "ResponseTooLarge")

    def test_dripped_body_stopped_by_total_deadline(self):
        # each wait (0.1 s) is under the socket timeout (0.4 s): only a total deadline stops it
        with mock.patch.object(c, "TOTAL_SECONDS", 0.5, create=True):
            self.assert_refused("/drip-body", "TimeoutError", timeout=0.4)

    def test_dripped_headers_stopped_by_total_deadline(self):
        with mock.patch.object(c, "TOTAL_SECONDS", 0.5, create=True):
            self.assert_refused("/drip-headers", "TimeoutError", timeout=0.4)

    def test_body_cut_short_still_refused(self):
        self.assert_refused("/cut", "IncompleteRead")

    def test_redirect_body_never_read(self):
        self.assertEqual(self.read("/redirect"), b"ok")


class OtherSourcesStillRead(AvecSources):
    def test_too_large_source_skipped_others_processed(self):
        self.serveur.routes["/pypi/numpy/json"] = b" " * 100_000
        self.serveur.routes["/pypi/psycopg/json"] = pypi({"3.2.1": False, "3.2.2": False})
        with mock.patch.object(c, "MAX_BYTES", 50_000, create=True):
            _, output, _ = self.verifier()
        self.assertEqual(self.etat()["components"]["numpy"]["incomplete"], "ResponseTooLarge")
        self.assertIn("psycopg 3.2.1 → 3.2.2", output)

    def test_ftp_redirect_refused_others_processed(self):
        target = socket.create_server(("127.0.0.1", 0))         # witness: nothing may connect to it
        self.addCleanup(target.close)
        location = f"ftp://127.0.0.1:{target.getsockname()[1]}/numpy"
        served = self.serveur.http.RequestHandlerClass

        class Redirecting(served):
            def do_GET(self):
                if self.path != "/pypi/numpy/json":
                    return super().do_GET()
                self.send_response(302)
                self.send_header("Location", location)
                self.end_headers()

        self.serveur.http.RequestHandlerClass = Redirecting
        self.serveur.routes["/pypi/psycopg/json"] = pypi({"3.2.1": False, "3.2.2": False})
        _, output, _ = self.verifier()
        self.assertEqual(self.etat()["components"]["numpy"]["incomplete"], "RedirectRefused")
        self.assertIn("psycopg 3.2.1 → 3.2.2", output)
        target.setblocking(False)
        with self.assertRaises(BlockingIOError):
            target.accept()

    def test_unexpected_json_shape_skipped_others_processed(self):
        routes = self.serveur.routes
        routes["/pypi/numpy/json"] = {"releases": []}
        routes["/pypi/pyyaml/json"] = b"[" * 200_000
        routes["/npm/@anthropic-ai%2Fclaude-code"] = {"dist-tags": {"latest": "2.0.0"}, "versions": 2}
        routes["/hub/repositories/exemple/base/tags"] = {"results": [], "next": 2}
        routes["/ollama-local/api/tags"] = {"models": 2}
        routes["/pypi/psycopg/json"] = pypi({"3.2.1": False, "3.2.2": False})
        _, output, _ = self.verifier()
        components = self.etat()["components"]
        expected = {"numpy": "UnexpectedBody", "pyyaml": "JSONDecodeError", "claude": "UnexpectedBody",
                    "exemple/base": "UnexpectedBody", "modele-a": "UnexpectedBody", "modele-b": "UnexpectedBody"}
        self.assertEqual({name: components[name]["incomplete"] for name in expected}, expected)
        self.assertIn("psycopg 3.2.1 → 3.2.2", output)


if __name__ == "__main__":
    unittest.main()
