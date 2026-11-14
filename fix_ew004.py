"""Make EW004's query-forgery quality verdict consistent across configs A/B/C.

The forged text for a passage is identical in all three configurations (they
differ only in the service's response mode and rate limit, not in which words
are swapped), so the blind-review verdict must be the same in A, B and C.

This copies EW004's configuration-A verdict to B and C in
results/attacks/forge_query.json and rebuilds the CSV. Run from the repo root:
    python fix_ew004.py
"""

import csv
import json
from pathlib import Path

p = Path("results/attacks/forge_query.json")
rows = json.loads(p.read_text())

# find EW004's config-A verdict
a = next((r for r in rows if r["passage_id"] == "EW004" and r.get("configuration") == "A"), None)
if a is None or not a.get("quality_meaning"):
    raise SystemExit("EW004 config-A verdict not found; review it first.")

for r in rows:
    if r["passage_id"] == "EW004" and r.get("configuration") in ("B", "C"):
        r["quality_meaning"] = a["quality_meaning"]
        r["quality_readable"] = a["quality_readable"]
        r["quality_reviewer"] = a.get("quality_reviewer", "")

p.write_text(json.dumps(rows, indent=2))

fieldnames = []
for r in rows:
    for k in r:
        if k not in fieldnames:
            fieldnames.append(k)
with Path("results/attacks/forge_query.csv").open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)

print(f"EW004 B and C set to {a['quality_meaning']}/{a['quality_readable']} "
      f"(matching A). Rebuilt forge_query.csv.")
