"""Precision, recall, F1, exact match, hallucination rate and chrF++ against a ground truth."""
import collections, difflib
from .dosing import normalise, parse_frequency, parse_duration_days, parse_dose_qty
from .lexicon import clean_name

FIELDS = ("name", "strength", "dose_qty", "frequency", "duration")


def _canon(field, med):
    if field == "name":
        return clean_name(med.get("name"))
    key = {"frequency": "frequency_raw", "duration": "duration_raw"}.get(field, field)
    v = normalise(med.get(key)).lower()
    if not v:
        return ""
    if field == "frequency":
        d = parse_frequency(v)
        if d["status"] == "ok" and (d["times_per_day"] or d["schedule"]):
            return str((d["times_per_day"], sorted((d["schedule"] or {}).items()), d["as_needed"]))
    if field == "duration" and parse_duration_days(v):
        return str(parse_duration_days(v))
    if field == "dose_qty" and parse_dose_qty(v) is not None:
        return str(parse_dose_qty(v))
    return "".join(v.split()).replace(".", "")


def score_case(pred, gold):
    # a withheld line means the system abstained, so it is not a prediction
    P = [m for m in pred.get("medications", []) if isinstance(m, dict) and not m.get("withheld")]
    G = [m for m in gold.get("medications", []) if isinstance(m, dict)]
    pairs, free = [], list(range(len(G)))
    for p in P:
        best = max(free, default=None, key=lambda i: difflib.SequenceMatcher(None, _canon("name", p), _canon("name", G[i])).ratio())
        if best is not None and difflib.SequenceMatcher(None, _canon("name", p), _canon("name", G[best])).ratio() >= 0.8:
            pairs.append((p, G[best])); free.remove(best)
    count = lambda meds: sum(1 for m in meds for f in FIELDS if _canon(f, m))
    tp = sum(1 for p, g in pairs for f in FIELDS if _canon(f, g) and _canon(f, p) == _canon(f, g))
    n_pred, n_gold = count(P), count(G)
    return {"tp": tp, "pred": n_pred, "gold": n_gold, "exact": int(tp == n_pred == n_gold and len(P) == len(G)),
            "extra_meds": len(P) - len(pairs), "pred_meds": len(P), "missed_meds": len(free)}


def summarise(scores):
    s = collections.Counter()
    for x in scores:
        s.update(x)
    p = s["tp"] / s["pred"] if s["pred"] else 0.0
    r = s["tp"] / s["gold"] if s["gold"] else 0.0
    return {"cases": len(scores), "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0,
            "exact_match": s["exact"] / len(scores) if scores else 0.0,
            "hallucinated_medicines": s["extra_meds"] / s["pred_meds"] if s["pred_meds"] else 0.0,
            "missed_medicines": s["missed_meds"]}


def cer(hyp, ref):
    """Character error rate: edit distance / reference length, ignoring repeated spaces."""
    h, r = " ".join(hyp.split()), " ".join(ref.split())
    row = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        prev, row[0] = row[0], i
        for j, hc in enumerate(h, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (rc != hc))
    return row[-1] / len(r) if r else 0.0


def _grams(seq, n):
    return collections.Counter(tuple(seq[i:i + n]) for i in range(len(seq) - n + 1))


def chrf_pp(hyp, ref, beta=2):
    """chrF++ (character 1-6 grams + word 1-2 grams). Cross-check with sacrebleu before publishing."""
    import re
    words = lambda s: re.findall(r"\w+|[^\w\s]", s, re.U) if s.isascii() else s.split()
    precs, recs = [], []
    for h, r, orders in (("".join(hyp.split()), "".join(ref.split()), range(1, 7)), (words(hyp), words(ref), range(1, 3))):
        for n in orders:
            a, b = _grams(h, n), _grams(r, n)
            if a and b:
                m = sum((a & b).values())
                precs.append(m / sum(a.values())); recs.append(m / sum(b.values()))
    if not precs:
        return 0.0
    p, r = sum(precs) / len(precs), sum(recs) / len(recs)
    return (1 + beta**2) * p * r / (beta**2 * p + r) if p + r else 0.0
