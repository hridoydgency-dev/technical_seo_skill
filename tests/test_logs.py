"""Access log formats, crawler identification, verification and Googlebot analysis."""
import gzip
import ipaddress
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import codes
from tseo.common import InputError
from tseo.logs import LogReader, Verifier, analyze_googlebot, analyze_hits, bot_rows, identify, parse_ranges, request_kind, verify_dns

PHONE = "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X) AppleWebKit/537.36 Chrome/141.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
RANGES = {"google": [ipaddress.ip_network("66.249.66.0/27")]}


def line(path="/", status=200, ip="66.249.66.1", agent=PHONE, day=1):
    return f'{ip} - - [{day:02d}/Nov/2026:10:00:00 +0000] "GET {path} HTTP/1.1" {status} 512 "-" "{agent}"'


def analyse(lines, ranges=RANGES):
    reader = LogReader()
    return analyze_hits([hit for hit in map(reader.parse_line, lines) if hit], Verifier(ranges))


class FormatTests(unittest.TestCase):
    def parse(self, *lines):
        reader = LogReader()
        return [hit for hit in map(reader.parse_line, lines) if hit], reader

    def test_combined_and_virtual_host_prefix(self):
        hits, _ = self.parse(line("/a?b=1"), "shop.example.com:443 " + line("/x", 404), '2001:db8::1 - - [01/Nov/2026:10:00:00 +0100] "GET /six HTTP/2.0" 200 -')
        self.assertEqual([(hit.path, hit.status, hit.host) for hit in hits], [("/a?b=1", 200, None), ("/x", 404, "shop.example.com:443"), ("/six", 200, None)])
        self.assertEqual(hits[2].time.isoformat(), "2026-11-01T10:00:00+01:00")

    def test_json_lines(self):
        cloudflare = {"ClientIP": "66.249.66.1", "ClientRequestURI": "/a?b=1", "EdgeResponseStatus": 503, "ClientRequestUserAgent": PHONE, "EdgeStartTimestamp": 1793527200000000000}
        google = {"httpRequest": {"remoteIp": "66.249.66.2", "requestUrl": "https://example.com/g?x=1", "status": 200, "userAgent": PHONE}, "timestamp": "2026-11-01T10:00:00.123456789Z"}
        hits, _ = self.parse(json.dumps(cloudflare), json.dumps(google))
        self.assertEqual([(hit.path, hit.status, hit.time.year) for hit in hits], [("/a?b=1", 503, 2026), ("/g?x=1", 200, 2026)])

    def test_w3c_from_iis_and_cloudfront(self):
        iis = ["#Software: Microsoft Internet Information Services 10.0", "#Fields: date time cs-method cs-uri-stem cs-uri-query c-ip cs(User-Agent) sc-status",
               "2026-11-01 10:00:00 GET /shop id=4 66.249.66.1 Mozilla/5.0+(compatible;+Googlebot/2.1) 200"]
        cloudfront = ["#Version: 1.0", "#Fields: date\ttime\tc-ip\tcs-method\tcs(Host)\tcs-uri-stem\tsc-status\tcs(User-Agent)\tcs-uri-query".replace("\t", " "),
                      "2026-11-01\t10:00:00\t66.249.66.1\tGET\td1.cloudfront.net\t/a\t200\tMozilla/5.0%20(compatible;%20Googlebot/2.1)\t-"]
        first, second = self.parse(*iis)[0][0], self.parse(*cloudfront)[0][0]
        self.assertEqual((first.path, first.agent), ("/shop?id=4", "Mozilla/5.0 (compatible; Googlebot/2.1)"))
        self.assertEqual((second.path, second.agent, second.host), ("/a", "Mozilla/5.0 (compatible; Googlebot/2.1)", "d1.cloudfront.net"))

    def test_unreadable_lines_are_counted(self):
        hits, reader = self.parse(line(), "garbage", "{broken json", "", '1.2.3.4 - - [01/Nov/2026:10:00:00 +0000] "\\x16\\x03\\x01" 400 0 "-" "-"')
        self.assertEqual((len(hits), reader.lines, reader.parsed, len(reader.unparsed_examples)), (2, 4, 2, 2))

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "access.log.gz"
            path.write_bytes(gzip.compress((line() + "\n").encode()))
            self.assertEqual(len(list(LogReader().read([str(path)]))), 1)
            path.write_bytes(b"not gzip")
            for name in (str(path), str(Path(folder) / "missing.log")):
                with self.assertRaises(InputError):
                    list(LogReader().read([name]))


class IdentityTests(unittest.TestCase):
    def test_labels(self):
        cases = {PHONE: ("Googlebot smartphone", "google"), "Mozilla/5.0 (compatible; Googlebot/2.1)": ("Googlebot desktop", "google"), "Googlebot-Image/1.0": ("Googlebot-Image", "google"),
                 "AdsBot-Google (+http://www.google.com/adsbot.html)": ("AdsBot-Google", "google-special"), "Mozilla/5.0 (compatible; bingbot/2.0)": ("Bingbot", "bing"),
                 "Mozilla/5.0; compatible; GPTBot/1.3": ("GPTBot", "openai"), "Mozilla/5.0 (Windows NT 10.0) Chrome/141.0": None, "curl/8.5": ("Other bot", "other")}
        self.assertEqual({agent: identify(agent) for agent in cases}, cases)

    def test_ranges(self):
        verifier = Verifier(RANGES)
        self.assertEqual(verifier.verify("66.249.66.5", "google")[0], "verified")
        self.assertEqual(verifier.verify("203.0.113.9", "google")[0], "spoofed")
        self.assertEqual(verifier.verify("66.249.66.5", "bing")[0], "unverified")
        self.assertEqual(verifier.verify("not-an-ip", "google")[0], "unverified")

    def test_dns(self):
        def lookup(name, back="66.249.66.1"):
            with mock.patch("socket.gethostbyaddr", **({"side_effect": name} if isinstance(name, Exception) else {"return_value": (name, [], [])})), \
                    mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (back, 0))]):
                return verify_dns("66.249.66.1", (".googlebot.com",))[0]
        self.assertEqual(lookup("crawl-66-249-66-1.googlebot.com"), "verified")
        self.assertEqual(lookup("crawl-66-249-66-1.googlebot.com", back="9.9.9.9"), "spoofed")
        self.assertEqual(lookup("crawl.googlebot.com.attacker.example"), "spoofed")
        self.assertEqual(lookup("fakegooglebot.com"), "spoofed")
        self.assertEqual(lookup(socket.herror(1, "Unknown host")), "spoofed")
        self.assertEqual(lookup(socket.herror(2, "Host name lookup failure")), "unverified", "a failed lookup is no evidence")

    def test_range_files(self):
        self.assertEqual(len(parse_ranges({"prefixes": [{"ipv4Prefix": "66.249.66.0/27"}, {"ipv6Prefix": "2001:4860:4801:10::/64"}]})), 2)
        for data in ({}, {"prefixes": []}, [], {"prefixes": [{"ipv4Prefix": "rubbish"}]}):
            with self.subTest(data=data), self.assertRaises(InputError):
                parse_ranges(data)


class AnalysisTests(unittest.TestCase):
    def test_spoofed_requests_are_kept_apart(self):
        stats, totals = analyse([line(), line("/wp-login.php", 404, ip="203.0.113.7"), line(agent="Mozilla/5.0 (Windows NT 10.0) Chrome/141.0")])
        self.assertEqual({name: item.hits for name, item in stats.items()}, {"Googlebot smartphone": 1, "Googlebot smartphone (spoofed)": 1})
        self.assertEqual((totals["requests"], totals["not_identified_as_bots"]), (3, 1))
        self.assertEqual(bot_rows(stats)[0]["requests"], 1)

    def test_request_kinds(self):
        paths = {"/a": "clean URL", "/a.css": "static file", "/a?sort=price&page=2": "sort parameter", "/a?utm_source=x": "tracking parameter", "/a?add-to-cart=3": "action parameter",
                 "/a?zzz=1": "other parameter"}
        self.assertEqual({path: request_kind(path) for path in paths}, paths)

    def test_googlebot_findings(self):
        lines = [line(f"/list?color={number}", day=number % 20 + 1) for number in range(90)] + [line("/a", 503, day=3)] * 20 + [line("/b", day=9)] * 10
        stats, _ = analyse(lines)
        rows, issues, notes = analyze_googlebot(stats, important=["https://example.com/b", "https://example.com/never"], site="https://example.com")
        found = {issue["code"]: issue for issue in issues}
        self.assertEqual(set(found), {"log_server_errors", "log_crawl_waste", "log_important_not_crawled"})
        self.assertEqual({issue["evidence_class"] for issue in issues}, {"verified", "strongly_supported"})
        self.assertEqual(found["log_server_errors"]["reach_basis"], [20, 120])
        self.assertEqual([(row["url"][-5:], row["googlebot_requests"]) for row in rows], [("never", 0), ("com/b", 10)])
        self.assertEqual(notes, [])

    def test_unverified_or_short_logs_stay_provisional(self):
        stats, _ = analyse([line("/a", 500)] * 5, ranges={})
        _, issues, notes = analyze_googlebot(stats, important=["https://example.com/never"])
        self.assertEqual({issue["evidence_class"] for issue in issues}, {"potential"})
        self.assertIn("claimed by user agent only", notes[0])
        self.assertIn("The logs cover 1 day(s)", notes[1])

    def test_logs_without_googlebot(self):
        stats, _ = analyse([line(agent="Mozilla/5.0 Chrome/141.0")])
        self.assertEqual(codes(analyze_googlebot(stats)[1]), set())
        self.assertIn("No Googlebot requests", analyze_googlebot(stats)[2][0])


if __name__ == "__main__":
    unittest.main()
