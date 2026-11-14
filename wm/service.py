from __future__ import annotations
import json, secrets, time as _time
from dataclasses import dataclass
from pathlib import Path
from .detector import detect as _detect
from .textproc import EmptyInputError

SCORE, BINARY = "score", "binary"
SCORE_DIGITS = 4


@dataclass(frozen=True)
class Account:
    account_id: str
    role: str
    token: str


ROLES = {"submitter": frozenset({"detect"}),
         "auditor": frozenset({"detect", "read_metadata"})}


class AuthError(Exception): ...
class ForbiddenError(Exception): ...
class RateLimitError(Exception): ...


@dataclass
class Response:
    flagged: bool
    mode: str
    score: float | None = None

    def to_dict(self):
        d = {"flagged": self.flagged, "mode": self.mode}
        if self.mode == SCORE:
            d["green_fraction"] = self.score
        return d


class RateLimiter:
    def __init__(self, path, limit, window_s):
        self.path, self.limit, self.window_s = Path(path), limit, window_s
        self._state = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _flush(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self._state)); tmp.replace(self.path)

    def check_and_count(self, account_id, now):
        s = self._state.get(account_id)
        win = int(now // self.window_s)
        if s is None or s["window"] != win:
            s = {"window": win, "count": 0}
        if s["count"] >= self.limit:
            self._state[account_id] = s; self._flush(); return False, 0
        s["count"] += 1; self._state[account_id] = s; self._flush()
        return True, self.limit - s["count"]


class DetectionService:
    def __init__(self, key, threshold, mode=SCORE, rate_limit=None, window_s=60.0,
                 state_dir=Path("service_state"), clock=_time.time):
        if mode not in (SCORE, BINARY):
            raise ValueError("bad mode")
        self.__key = key
        self._threshold, self.mode, self._clock = threshold, mode, clock
        self._state_dir = Path(state_dir); self._state_dir.mkdir(parents=True, exist_ok=True)
        self._log_path = self._state_dir / "requests.log"
        self._accounts: dict[str, Account] = {}
        self._limiter = (RateLimiter(self._state_dir / "rate.json", rate_limit, window_s)
                         if rate_limit is not None else None)

    def add_account(self, account_id, role):
        if role not in ROLES:
            raise ValueError("bad role")
        acc = Account(account_id, role, secrets.token_urlsafe(24))
        self._accounts[acc.token] = acc
        return acc

    def _authenticate(self, token):
        acc = self._accounts.get(token or "")
        if acc is None:
            self._log("?", "auth_error", None); raise AuthError("invalid token")
        return acc

    @staticmethod
    def _authorized(acc, action):
        return action in ROLES.get(acc.role, frozenset())

    def _log(self, account_id, outcome, rate_status, score=None):
        entry = {"account": account_id, "ts": round(self._clock(), 3),
                 "outcome": outcome, "rate_limit": rate_status}
        if score is not None and self.mode == SCORE:
            entry["green_fraction"] = score
        with self._log_path.open("a") as fh:
            fh.write(json.dumps(entry) + "\n")

    def detect(self, token, text):
        acc = self._authenticate(token)
        if not self._authorized(acc, "detect"):
            self._log(acc.account_id, "forbidden", None)
            raise ForbiddenError(f"role {acc.role} may not detect")
        if self._limiter is not None:
            allowed, _ = self._limiter.check_and_count(acc.account_id, self._clock())
            if not allowed:
                self._log(acc.account_id, "rate_limited", "blocked")
                raise RateLimitError("rate limit exceeded")
        try:
            d = _detect(text, self.__key, self._threshold)
        except EmptyInputError:
            self._log(acc.account_id, "empty_input", "ok"); raise
        score = round(d.score, SCORE_DIGITS)
        self._log(acc.account_id, "flagged" if d.flagged else "unflagged", "ok", score)
        return Response(d.flagged, self.mode, None if self.mode == BINARY else score)

    def read_metadata(self, token):
        acc = self._authenticate(token)
        if not self._authorized(acc, "read_metadata"):
            self._log(acc.account_id, "forbidden", None)
            raise ForbiddenError("not permitted")
        if not self._log_path.exists():
            return []
        return [json.loads(l) for l in self._log_path.read_text().splitlines() if l]


class ServiceClient:
    def __init__(self, service, token):
        self._service, self._token = service, token
        self.requests = 0

    def detect(self, text):
        self.requests += 1
        return self._service.detect(self._token, text)
