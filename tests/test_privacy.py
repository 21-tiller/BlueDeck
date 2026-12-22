"""What the log may contain, and who may talk to the window's local server."""
import http.client
import json
import os
import threading
import unittest

from bluedeck.server import Server
from bluedeck.storage import redact


class Redaction(unittest.TestCase):
    def test_bluetooth_addresses(self):
        for text in ("Device 12:34:56:AB:CD:EF gone", "12-34-56-ab-cd-ef", "BluetoothLE#BluetoothLE12:34:56:ab:cd:ef-9a:bc:de:f0:12:34"):
            out = redact(text).lower()
            self.assertNotIn("34:56", out)
            self.assertNotIn("34-56", out)

    def test_home_folder(self):
        self.assertEqual(redact(os.path.join(os.path.expanduser("~"), "x")), os.path.join("~", "x"))

    def test_plain_text_is_kept(self):
        self.assertEqual(redact("battery bytes: 3c 46 00"), "battery bytes: 3c 46 00")


class FakeApp:
    clients, version, cond, loop = 0, 0, threading.Condition(), None


class LocalServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Server(FakeApp())
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        reply = c.getresponse()
        reply.read()
        c.close()
        return reply

    def test_only_this_pc(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_page_needs_our_host(self):
        self.assertEqual(self.ask("GET", "/").status, 200)
        self.assertEqual(self.ask("GET", "/", Host="evil.example").status, 403)
        self.assertEqual(self.ask("GET", "/", Host="localhost").status, 403)

    def test_page_holds_no_secret(self):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        for path in ("/", "/app.js"):
            c.request("GET", path)
            self.assertNotIn(self.server.token.encode(), c.getresponse().read())
        c.close()

    def test_data_and_commands_need_the_token(self):
        body = json.dumps({"cmd": "mode", "value": 1})
        self.assertEqual(self.ask("GET", "/events").status, 403)
        self.assertEqual(self.ask("POST", "/do", body).status, 403)
        self.assertEqual(self.ask("POST", "/do", body, X_Token="wrong").status, 403)

    def test_other_websites_are_refused_even_with_the_token(self):
        reply = self.ask("POST", "/do", "{}", X_Token=self.server.token, Origin="https://evil.example")
        self.assertEqual(reply.status, 403)

    def test_no_files_outside_the_list(self):
        for path in ("/../app.py", "/settings.json", "/%2e%2e/app.py", "/running.json"):
            self.assertEqual(self.ask("GET", path).status, 404)

    def test_safety_headers(self):
        reply = self.ask("GET", "/")
        self.assertIn("default-src 'none'", reply.headers["Content-Security-Policy"])
        self.assertNotIn("unsafe", reply.headers["Content-Security-Policy"])
        self.assertIsNone(reply.headers["Access-Control-Allow-Origin"])


if __name__ == "__main__":
    unittest.main()
