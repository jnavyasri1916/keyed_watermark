"""Command-line client + service admin (spec 5.1).

  python -m wm.service_cli init                      # create accounts, print tokens
  python -m wm.service_cli detect --token T --file passage.txt
  python -m wm.service_cli detect --token T --text "..." [--binary]
  python -m wm.service_cli metadata --token T        # auditor only
  python -m wm.service_cli demo                       # prove the controls work
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .keys import load_key
from .service import (BINARY, SCORE, Account, AuthError, DetectionService,
                      ForbiddenError, RateLimitError)
from .textproc import EmptyInputError

STATE = Path("service_state")
ACCOUNTS = STATE / "accounts.json"


def _threshold() -> str:
    f = Path("config/frozen_settings.json")
    if not f.exists():
        sys.exit("No frozen settings; freeze Milestone 1 first.")
    return json.loads(f.read_text())["threshold"]


def _load_accounts(svc: DetectionService) -> None:
    if ACCOUNTS.exists():
        for a in json.loads(ACCOUNTS.read_text()):
            acc = Account(**a)
            svc._accounts[acc.token] = acc


def cmd_init(args):
    svc = DetectionService(key=load_key(), threshold=_threshold(), state_dir=STATE)
    accts = [svc.add_account("submitter1", "submitter"),
             svc.add_account("auditor1", "auditor")]
    STATE.mkdir(parents=True, exist_ok=True)
    ACCOUNTS.write_text(json.dumps([a.__dict__ for a in accts], indent=2))
    print("Created accounts (tokens are secrets; service_state/ is gitignored):")
    for a in accts:
        print(f"  {a.account_id:12} role={a.role:9} token={a.token}")


def cmd_detect(args):
    mode = BINARY if args.binary else SCORE
    svc = DetectionService(key=load_key(), threshold=_threshold(), mode=mode, state_dir=STATE)
    _load_accounts(svc)
    text = args.text if args.text is not None else Path(args.file).read_text(encoding="utf-8")
    try:
        r = svc.detect(args.token, text)
    except AuthError:
        sys.exit("ERROR: invalid token")
    except ForbiddenError as e:
        sys.exit(f"ERROR: {e}")
    except RateLimitError:
        sys.exit("ERROR: rate limit exceeded")
    except EmptyInputError as e:
        sys.exit(f"ERROR: {e}")
    print(json.dumps(r.to_dict(), indent=2))


def cmd_metadata(args):
    svc = DetectionService(key=load_key(), threshold=_threshold(), state_dir=STATE)
    _load_accounts(svc)
    try:
        for e in svc.read_metadata(args.token):
            print(json.dumps(e))
    except (AuthError, ForbiddenError) as e:
        sys.exit(f"ERROR: {e}")


def cmd_demo(args):
    import tempfile
    from .driver import SimClock
    d = tempfile.mkdtemp()
    clock = SimClock()
    svc = DetectionService(key=load_key(), threshold=_threshold(), mode=SCORE,
                           rate_limit=3, window_s=60, state_dir=Path(d), clock=clock)
    sub = svc.add_account("submitter1", "submitter")
    aud = svc.add_account("auditor1", "auditor")
    print("1. invalid credential is rejected:")
    try:
        svc.detect("wrong", "hello world")
    except AuthError as e:
        print(f"   OK - {e}")
    print("2. role without permission is denied:")
    try:
        svc.read_metadata(sub.token)
    except ForbiddenError as e:
        print(f"   OK - {e}")
    print("3. rate limit enforced, and survives a restart:")
    svc.detect(sub.token, "a b"); svc.detect(sub.token, "a b")
    svc2 = DetectionService(key=load_key(), threshold=_threshold(), mode=SCORE,
                            rate_limit=3, window_s=60, state_dir=Path(d), clock=clock)
    svc2._accounts = svc._accounts
    svc2.detect(sub.token, "a b")
    try:
        svc2.detect(sub.token, "a b")
    except RateLimitError as e:
        print(f"   OK - blocked after restart - {e}")
    print("4. auditor reads metadata, which contains no document text:")
    meta = svc2.read_metadata(aud.token)
    print(f"   OK - {len(meta)} log entries, fields: {sorted(meta[0])}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m wm.service_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").set_defaults(func=cmd_init)
    s = sub.add_parser("detect"); s.set_defaults(func=cmd_detect)
    s.add_argument("--token", required=True); s.add_argument("--file"); s.add_argument("--text")
    s.add_argument("--binary", action="store_true")
    s = sub.add_parser("metadata"); s.set_defaults(func=cmd_metadata)
    s.add_argument("--token", required=True)
    sub.add_parser("demo").set_defaults(func=cmd_demo)
    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
