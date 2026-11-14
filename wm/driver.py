from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from .detector import detect as _detect
from .keys import load_key
from .service import BINARY, SCORE, DetectionService, ServiceClient

CONFIGS = {"A": {"mode": SCORE, "rate_limit": None},
           "B": {"mode": SCORE, "rate_limit": 20},
           "C": {"mode": BINARY, "rate_limit": 20}}
WINDOW_S = 60.0


class SimClock:
    def __init__(self, start=0.0): self.t = float(start)
    def __call__(self): return self.t
    def advance(self, s): self.t += s


@dataclass
class Measurement:
    passage_id: str
    attack: str
    configuration: str | None = None
    eligible: bool = True
    success: bool = False
    prep_queries: int = 0
    edit_queries: int = 0
    rejected_queries: int = 0
    elapsed_s: float = 0.0
    changed_words: int = 0
    quality_meaning: str = ""
    quality_readable: str = ""
    start_score: float | None = None
    final_score: float | None = None
    notes: str = ""

    def to_dict(self): return self.__dict__.copy()


class Driver:
    def __init__(self, frozen_path=Path("config/frozen_settings.json"),
                 key_path=Path("secrets/watermark_key.hex")):
        self._frozen = json.loads(Path(frozen_path).read_text())
        self._key = load_key(key_path)
        self._threshold = self._frozen["threshold"]
        self.clock = SimClock()
        self._service = None
        self._config = None

    def start_configuration(self, name, state_dir):
        cfg = CONFIGS[name]; state_dir = Path(state_dir)
        for f in ("rate.json", "requests.log"):
            p = state_dir / f
            if p.exists(): p.unlink()
        self.clock = SimClock()
        self._service = DetectionService(self._key, self._threshold, cfg["mode"],
                                         cfg["rate_limit"], WINDOW_S, state_dir, self.clock)
        self._config = name

    def account(self, account_id, role="submitter"):
        return self._service.add_account(account_id, role).token

    def client(self, token):
        return ServiceClient(self._service, token)

    def advance_time(self, seconds):
        self.clock.advance(seconds)

    def true_score(self, text):
        return _detect(text, self._key, self._threshold).score

    def true_flag(self, text):
        return _detect(text, self._key, self._threshold).flagged

    @staticmethod
    def save(measurements, path):
        path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
        rows = [m.to_dict() for m in measurements]
        path.write_text(json.dumps(rows, indent=2))
        if rows:
            import csv
            with path.with_suffix(".csv").open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
