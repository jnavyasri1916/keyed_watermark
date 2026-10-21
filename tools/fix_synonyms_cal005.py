"""Synonym-list changes made after calibration run cal-004 (before cal-005).

Each change removes a pairing that produced a wrong or unnatural swap during
interactive editing of the calibration passages. Run once from the repository
root:  python tools/fix_synonyms_cal005.py
It prints every change; lines not found are reported and left alone.
"""
from pathlib import Path

CHANGES = {
    # old line                          -> new line ("" = delete), reason
    "good, fine":                       ("", "'do her good', 'to good purpose': idioms"),
    "bad, poor":                        ("bad -> poor", "'poor Mr. Woodhouse' means pitiable, not bad"),
    "friend, companion, comrade":       ("friend, companion", "'comrade' is military/political"),
    "see, behold, observe":             ("see, observe", "'behold' is archaic and grand"),
    "ask, inquire, enquire":            ("inquire, enquire", "'ask it of you' means request"),
    "asked, inquired, enquired":        ("inquired, enquired", "same as above"),
    "feel, sense":                      ("", "'feel a doubt' is not 'sense a doubt'"),
    "go, depart, leave":                ("", "'go out' -> 'depart out'/'leave out'"),
    "hope, expect, trust":              ("hope, trust", "'expect' is a prediction, not a wish"),
    "began, started, commenced":        ("began, commenced", "'had started' -> 'had began'; 'started up'"),
    "brought, fetched, carried":        ("", "'what had brought him' -> 'fetched'"),
    "smiled, grinned":                  ("", "'grinned' changes the tone"),
    "turned, twisted":                  ("", "'twisted' implies discomfort"),
    "looking, gazing, glancing":        ("looking, gazing", "'glancing' is a quick look"),
}

path = Path("data/synonyms.txt")
lines = path.read_text(encoding="utf-8").splitlines()
found = set()
out = []
for line in lines:
    key = line.strip()
    if key in CHANGES:
        new, why = CHANGES[key]
        found.add(key)
        print(f"{key!r:34} -> {new!r:24} ({why})")
        if new:
            out.append(new)
        continue
    out.append(line)
path.write_text("\n".join(out) + "\n", encoding="utf-8")
missing = set(CHANGES) - found
if missing:
    print("\nNot found (already changed?):", ", ".join(sorted(missing)))
print(f"\n{len(found)} lines changed in {path}")
