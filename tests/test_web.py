"""Exercise parsing, transport policy, CLI and MCP without internet access."""

import json
from pathlib import Path
import socket
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "web-research" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import server
import web

URL = "https://example.org/docs/"
PAGE = """<title>A &amp; B</title><style>hidden</style><h1>Welcome</h1>
<p>Learn <b>today</b>.</p><script>hidden</script><a href="../next">Next</a>"""
SEARCH = """<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fdocs%2F">Our <b>docs</b></a>
<a class="result__a" href="https://example.org/docs/">Duplicate</a>
<a class="result__a" href="https://example.net/">More</a>
<a href="https://example.com">Other</a>"""


def reply(status=200, location=None, body=b"ok", mime="text/plain"):
    item = MagicMock()
    item.__enter__.return_value = item
    item.status = status
    item.getheader.side_effect = lambda key, default=None: location if key == "Location" else default
    item.headers.get_content_type.return_value = mime
    item.headers.get_content_charset.return_value = "utf-8"
    item.read.return_value = body
    return item


class TestWeb(unittest.TestCase):
    @patch("web.fetch", side_effect=[(web.SEARCH_URL, "text/html", SEARCH),
                                    (URL, "text/html", PAGE)])
    def test_search_to_read(self, fetch):
        hits = web.search_web("one & two")["results"]
        self.assertEqual(len(hits), 2)
        self.assertIn("q=one+%26+two", fetch.call_args.args[0])
        self.assertEqual(hits[0], {"title": "Our docs", "url": URL})
        result = web.read_page(hits[0]["url"])
        self.assertEqual(result["title"], "A & B")
        self.assertIn("Learn today.", result["text"])
        self.assertNotIn("hidden", result["text"])
        self.assertEqual(result["links"][0]["url"], "https://example.org/next")

    @patch("web.fetch", return_value=(URL, "text/plain", "日本語abc"))
    def test_paging(self, fetch):
        first = web.read_page(URL, length=3)
        self.assertEqual(first["text"], "日本語")
        last = web.read_page(URL, offset=first["next_offset"])
        self.assertEqual(last["text"], "abc")
        self.assertIsNone(last["next_offset"])

    @patch("web.fetch", return_value=(URL, "text/html", "<title>Challenge</title>"))
    def test_empty_results(self, fetch):
        self.assertIn("error", web.execute("search_web", {"query": "test"}))
        self.assertIn("error", web.execute("read_page", {"url": URL}))

    def test_invalid_arguments(self):
        for args in ({"query": " "}, {"query": "q", "limit": True}, {"query": "q", "limit": 11}):
            self.assertIn("error", web.execute("search_web", args))
        for args in ({"url": URL, "length": 16001}, {"url": URL, "offset": -1}, {}):
            self.assertIn("error", web.execute("read_page", args))

    def test_invalid_urls(self):
        for url in ("file:///etc/passwd", "http://example.org", "https://user:pass@example.org",
                    "https://localhost", "https://example.org:8080/", URL + "\r\nX:1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                web.target(url)

    @patch("web.socket.getaddrinfo")
    def test_private_and_mixed_records(self, dns):
        for addr in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "fd00::1", "224.0.0.1"):
            dns.return_value = [(0, 0, 0, "", (x, 443)) for x in ("1.1.1.1", addr)]
            with self.subTest(addr=addr), self.assertRaises(ValueError):
                web.public_addresses("example.org")

    @patch("web.socket.socket")
    @patch("web.socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443))])
    def test_tls_hostname_matches_checked_destination(self, dns, sock):
        conn = web.PublicConnection("example.org", timeout=10)
        conn._context = MagicMock()
        conn.connect()
        dns.assert_called_once()
        sock.return_value.connect.assert_called_once_with(("1.1.1.1", 443))
        conn._context.wrap_socket.assert_called_once_with(sock.return_value, server_hostname="example.org")

    @patch("web.PublicConnection")
    def test_redirect_policy(self, connection):
        response = connection.return_value.getresponse
        response.side_effect = [reply(302, "/next"), reply()]
        self.assertEqual(web.fetch(URL)[0], "https://example.org/next")
        response.side_effect = [reply(301, "https://localhost/")]
        with self.assertRaises(ValueError):
            web.fetch(URL)
        self.assertEqual(response.call_count, 3)

    @patch("web.PublicConnection")
    def test_response_limits(self, connection):
        for item in (reply(429), reply(mime="application/pdf"), reply(body=b"x" * 2_000_001)):
            connection.return_value.getresponse.return_value = item
            with self.assertRaises(ValueError):
                web.fetch(URL)

    @patch("web.fetch", side_effect=socket.gaierror())
    def test_offline(self, fetch):
        self.assertIn("Network", web.execute("read_page", {"url": URL})["error"])

    @patch("web.fetch", return_value=(URL, "text/html", PAGE))
    def test_mcp_success(self, fetch):
        result = server.handle({"jsonrpc": "2.0", "method": "tools/call", "id": 4,
                                "params": {"name": "read_page", "arguments": {"url": URL}}})["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(json.loads(result["content"][0]["text"])["title"], "A & B")

    def test_mcp_process(self):
        requests = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "read_page", "arguments": {"url": "file:///x"}}},
            {"id": 4, "method": "ping"},
        ]
        lines = "\n".join(json.dumps(dict(r, jsonrpc="2.0")) for r in requests)
        proc = subprocess.run([sys.executable, "-B", SCRIPTS / "server.py"], input=lines + "\n",
                              capture_output=True, text=True, check=True, timeout=10)
        init, listing, failure, ping = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in listing["result"]["tools"]], ["search_web", "read_page"])
        self.assertTrue(failure["result"]["isError"])
        self.assertEqual(ping["result"], {})

    @patch("web.fetch", return_value=(URL, "text/html", PAGE))
    def test_prompt(self, fetch):
        prompt = web.make_prompt("What is the title?", [URL, URL])
        fetch.assert_called_once_with(URL)
        self.assertIn("What is the title?", prompt)
        self.assertIn("A & B", prompt)
        self.assertIn(URL, prompt)
        self.assertNotIn("hidden", prompt)

    @patch("web.fetch", side_effect=socket.gaierror())
    def test_prompt_handles_failures(self, fetch):
        with self.assertRaises(ValueError):
            web.make_prompt("Question", [URL] * 4)
        fetch.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Could not read source 1"):
            web.make_prompt("Question", [URL])

    def test_cli(self):
        proc = subprocess.run([sys.executable, "-B", SCRIPTS / "web.py", "read", "file:///x"],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("error", json.loads(proc.stdout))


if __name__ == "__main__":
    unittest.main()
