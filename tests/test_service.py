"""Service and driver tests (spec 5.1): auth, roles, logging without document
text, persistent rate limiting across restart, and the two response modes."""

import json
import tempfile
import unittest
from pathlib import Path

from wm.driver import CONFIGS, SimClock
from wm.service import (BINARY, SCORE, AuthError, DetectionService, ForbiddenError,
                        RateLimitError, ServiceClient)

KEY = bytes(range(32))


def make_service(tmp, **kw):
    return DetectionService(key=KEY, threshold="0.60", state_dir=Path(tmp), **kw)


class TestAuthAndRoles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.svc = make_service(self.tmp)
        self.sub = self.svc.add_account("submitter1", "submitter").token
        self.aud = self.svc.add_account("auditor1", "auditor").token

    def test_invalid_token_rejected(self):
        with self.assertRaises(AuthError):
            self.svc.detect("not-a-real-token", "hello world")

    def test_submitter_can_detect(self):
        self.assertIn(self.svc.detect(self.sub, "hello world foo").flagged, (True, False))

    def test_submitter_cannot_read_metadata(self):
        with self.assertRaises(ForbiddenError):
            self.svc.read_metadata(self.sub)

    def test_auditor_can_read_metadata(self):
        self.svc.detect(self.sub, "hello world")
        meta = self.svc.read_metadata(self.aud)
        self.assertTrue(any(e["account"] == "submitter1" for e in meta))


class TestLogging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_log_has_no_document_text(self):
        svc = make_service(self.tmp, mode=SCORE)
        tok = svc.add_account("s", "submitter").token
        svc.detect(tok, "zzuniquewordzz " * 5)
        log = (Path(self.tmp) / "requests.log").read_text()
        self.assertNotIn("zzuniquewordzz", log)
        entry = json.loads(log.splitlines()[-1])
        self.assertTrue(set(entry) >= {"account", "ts", "outcome", "rate_limit"})

    def test_binary_mode_hides_score_everywhere(self):
        svc = make_service(self.tmp, mode=BINARY)
        tok = svc.add_account("s", "submitter").token
        r = svc.detect(tok, "hello world foo bar baz")
        self.assertIsNone(r.score)
        self.assertNotIn("green_fraction", r.to_dict())
        self.assertNotIn("green_fraction", (Path(self.tmp) / "requests.log").read_text())

    def test_score_mode_reports_and_logs_score(self):
        svc = make_service(self.tmp, mode=SCORE)
        tok = svc.add_account("s", "submitter").token
        self.assertIsNotNone(svc.detect(tok, "hello world foo bar baz").score)
        self.assertIn("green_fraction", (Path(self.tmp) / "requests.log").read_text())


class TestRateLimit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.clock = SimClock()

    def test_limit_enforced(self):
        svc = make_service(self.tmp, rate_limit=3, window_s=60, clock=self.clock)
        tok = svc.add_account("s", "submitter").token
        for _ in range(3):
            svc.detect(tok, "hello world")
        with self.assertRaises(RateLimitError):
            svc.detect(tok, "hello world")

    def test_survives_restart(self):
        svc = make_service(self.tmp, rate_limit=3, window_s=60, clock=self.clock)
        tok = svc.add_account("s", "submitter").token
        svc.detect(tok, "a b"); svc.detect(tok, "a b")
        svc2 = DetectionService(key=KEY, threshold="0.60", rate_limit=3, window_s=60,
                                state_dir=Path(self.tmp), clock=self.clock)
        svc2._accounts = svc._accounts
        svc2.detect(tok, "a b")
        with self.assertRaises(RateLimitError):
            svc2.detect(tok, "a b")

    def test_window_resets_with_time(self):
        svc = make_service(self.tmp, rate_limit=2, window_s=60, clock=self.clock)
        tok = svc.add_account("s", "submitter").token
        svc.detect(tok, "a b"); svc.detect(tok, "a b")
        with self.assertRaises(RateLimitError):
            svc.detect(tok, "a b")
        self.clock.advance(61)
        svc.detect(tok, "a b")


class TestClientBoundary(unittest.TestCase):
    def test_client_exposes_only_detect(self):
        svc = make_service(tempfile.mkdtemp())
        client = ServiceClient(svc, svc.add_account("s", "submitter").token)
        self.assertEqual(sorted(m for m in dir(client) if not m.startswith("_")),
                         ["detect", "requests"])
        self.assertFalse(hasattr(client, "key"))


class TestDriverConfigs(unittest.TestCase):
    def test_three_configurations(self):
        self.assertEqual(CONFIGS["A"], {"mode": SCORE, "rate_limit": None})
        self.assertEqual(CONFIGS["B"], {"mode": SCORE, "rate_limit": 20})
        self.assertEqual(CONFIGS["C"], {"mode": BINARY, "rate_limit": 20})


if __name__ == "__main__":
    unittest.main()
