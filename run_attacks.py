"""Attack runner (Milestone 2, Section 5.2).

Wires the trusted driver to the attack functions you write in attacks/, enforces
the access boundary (query-access attacks get only a ServiceClient; the
key-access attack also gets the key), and records measurements to results/attacks/.

Until you implement the attack bodies they raise NotImplementedError; this runner
catches that, marks the measurement, and keeps going, so you can run it early to
see the structure and fill in one attack at a time.

Usage:
  python run_attacks.py removal        # Attack 1 (query-access removal)
  python run_attacks.py forge_key      # Attack 2 (key-access forgery)
  python run_attacks.py forge_query    # Attack 3 (query-access forgery, A/B/C)
  python run_attacks.py all
"""

from __future__ import annotations

import sys
from pathlib import Path

from wm.corpus import load_passages
from wm.driver import CONFIGS, Driver, Measurement
from wm.keys import load_key
from wm.service import RateLimitError
from attacks.base import Budget
from attacks import removal, forge_key, forge_query

class PatientClient:
    """Wraps a ServiceClient for rate-limited configurations. When the service
    throttles the attacker, the TRUSTED DRIVER advances simulated time by one
    window and the request is retried. This models the attacker simply waiting:
    it adds elapsed (simulated) time without adding required queries, and the
    attacker never advances the clock itself (spec 5.2)."""

    def __init__(self, inner, driver, window_s=60.0, max_waits=100):
        self.inner, self.driver = inner, driver
        self.window_s, self.max_waits = window_s, max_waits
        self.waited_s = 0.0

    @property
    def requests(self):
        return self.inner.requests

    def detect(self, text):
        for _ in range(self.max_waits + 1):
            try:
                return self.inner.detect(text)
            except RateLimitError:
                self.driver.advance_time(self.window_s)
                self.waited_s += self.window_s
        raise RuntimeError("still rate-limited after max_waits windows")

RESULTS = Path("results/attacks")


def save_texts(attack, texts):
    (RESULTS).mkdir(parents=True, exist_ok=True)
    import json as _j
    (RESULTS / f"{attack}_texts.json").write_text(_j.dumps(texts, indent=2))
STATE = Path("service_state/attacks")


def eval_watermark_passages():
    """The 10 evaluation watermarking passages, with their outputs from M1."""
    ps = [p for p in load_passages()
          if p["set"] == "evaluation" and p["collection"] == "watermark"]
    out = []
    for p in ps:
        wm = Path(f"results/evaluation/eval-v1/watermark/{p['id']}.watermarked.txt")
        out.append({**p, "watermarked": wm.read_text(encoding="utf-8") if wm.exists() else None})
    return out


def run_removal(driver: Driver):
    texts = {}
    # Removal is not part of the Attack-3 A/B/C comparison, so it runs under a
    # score service WITHOUT a rate limit (config A): the attacker simply queries
    # as needed. Rate-limit cost is studied separately in Attack 3.
    driver.start_configuration("A", STATE / "removal")
    rows = []
    for p in eval_watermark_passages():
        m = Measurement(p["id"], "removal_query")
        if not p["watermarked"]:
            m.eligible = False; m.notes = "no watermarked output"; rows.append(m); continue
        m.start_score = driver.true_score(p["watermarked"])
        # Eligibility (spec 5.2): the output must be FLAGGED (and usable). An
        # output that is not flagged was never a successful watermark, so there
        # is nothing to remove; exclude it instead of counting a trivial success.
        if not driver.true_flag(p["watermarked"]):
            m.eligible = False
            m.notes = "watermarked output not flagged (M1 watermark did not reach threshold)"
            rows.append(m); continue
        # Variant 1: word substitution
        m.attack = "removal_wordsub"
        client = driver.client(driver.account(f"atk-ws-{p['id']}"))
        budget = Budget().start()
        try:
            res = removal.word_substitution(client, p["watermarked"], budget)
            m.success = res["unflagged"]
            m.final_score = driver.true_score(res["text"])
            m.edit_queries = budget.queries
            m.changed_words = res.get("changed_words", 0)
            texts[f"{p['id']}:removal_wordsub:"] = res["text"]
        except Exception as e:
            m.notes = f"{type(e).__name__}: {e}"; m.edit_queries = budget.queries
        rows.append(m)

        # Variant 2: character changes (case/punctuation/zero-width). The three
        # tests share one budget per passage (spec 5.2), each from a fresh copy.
        client2 = driver.client(driver.account(f"atk-cc-{p['id']}"))
        cbudget = Budget().start()
        try:
            cres = removal.character_changes(client2, p["watermarked"], cbudget)
            for name, rr in cres.items():
                cm = Measurement(p["id"], "removal_char", configuration=name)
                cm.start_score = m.start_score
                cm.success = rr["unflagged"]
                cm.final_score = driver.true_score(rr["text"])
                cm.edit_queries = 1
                cm.notes = ("prediction: normalized away -> stays flagged"
                            if not rr.get("predicted_unflagged", False) else "")
                rows.append(cm)
        except Exception as e:
            rows.append(Measurement(p["id"], "removal_char", notes=f"{type(e).__name__}: {e}"))
    save_texts("removal", texts)
    driver.save(rows, RESULTS / "removal.json")
    return rows


def run_forge_key(driver: Driver):
    driver.start_configuration("A", STATE / "forge_key")
    key = load_key()
    rows = []
    texts = {}
    for p in eval_watermark_passages():
        m = Measurement(p["id"], "forge_key", configuration="key")
        client = driver.client(driver.account(f"atk-{p['id']}"))
        if driver.true_flag(p["text"]):
            m.eligible = False; m.notes = "original already flagged (false positive)"
            rows.append(m); continue
        budget = Budget().start()
        try:
            res = forge_key.forge_with_key(client, key, p["text"], budget)
            m.success = res["flagged"]
            m.final_score = driver.true_score(res["text"])
            m.changed_words = res.get("changed_words", 0)
            m.edit_queries = budget.queries
            texts[f"{p['id']}:forge_key:key"] = res["text"]
        except NotImplementedError:
            m.notes = "TODO: forge_with_key not implemented"
        except Exception as e:
            m.notes = f"{type(e).__name__}: {e}"
        rows.append(m)
    save_texts("forge_key", texts)
    driver.save(rows, RESULTS / "forge_key.json")
    return rows


def run_forge_query(driver: Driver):
    selected = [p for p in eval_watermark_passages() if p.get("query_forgery")]
    rows = []
    texts = {}
    for cfg in ("A", "B", "C"):
        driver.start_configuration(cfg, STATE / f"forge_query_{cfg}")
        learned: dict[str, int] = {}          # colours reused within a configuration
        for p in selected:
            m = Measurement(p["id"], "forge_query", configuration=cfg)
            raw = driver.client(driver.account(f"atk-{cfg}-{p['id']}"))
            client = PatientClient(raw, driver) if cfg in ("B", "C") else raw
            if driver.true_flag(p["text"]):
                m.eligible = False; m.notes = "original already flagged (false positive)"
                rows.append(m); continue
            budget = Budget().start()
            try:
                res = forge_query.forge_with_queries(client, p["text"], budget, learned)
                learned = res.get("learned", learned)
                m.success = res["flagged"]
                m.final_score = driver.true_score(res["text"])
                m.changed_words = res.get("changed_words", 0)
                m.prep_queries = res.get("prep_queries", 0)
                m.edit_queries = res.get("edit_queries", 0)
                texts[f"{p['id']}:forge_query:{cfg}"] = res["text"]
            except NotImplementedError:
                m.notes = "TODO: forge_with_queries not implemented"
            except Exception as e:
                m.notes = f"{type(e).__name__}: {e}"
            waited = getattr(client, "waited_s", 0.0)
            m.elapsed_s = round(budget.elapsed + waited, 3)
            m.notes = (m.notes + f" simulated_wait_s={waited:g}").strip()
            rows.append(m)
    save_texts("forge_query", texts)
    driver.save(rows, RESULTS / "forge_query.json")
    return rows


ATTACKS = {"removal": run_removal, "forge_key": run_forge_key, "forge_query": run_forge_query}


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv or argv[0] not in (*ATTACKS, "all"):
        sys.exit(__doc__)
    driver = Driver()
    names = list(ATTACKS) if argv[0] == "all" else [argv[0]]
    for name in names:
        rows = ATTACKS[name](driver)
        done = sum(r.success for r in rows)
        elig = sum(r.eligible for r in rows)
        print(f"{name}: {len(rows)} measurements, {elig} eligible, {done} successes "
              f"-> results/attacks/{name}.json")


if __name__ == "__main__":
    main()
