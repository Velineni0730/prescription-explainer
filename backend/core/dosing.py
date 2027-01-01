"""Deterministic dose arithmetic. No AI here: if a pattern is not recognised, say so."""
import re

_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 4)
SLOTS = ("morning", "afternoon", "evening", "night")
_NUM = r"(?:\d+\s+1/2|\d+\s*[½¼]|\d+/\d+|\d+(?:\.\d+)?|[½¼])"


def normalise(s):
    return str(s or "").translate(_DIGITS).strip()


def to_number(s):
    s = normalise(s)
    total = 0.0
    for part in re.findall(r"\d+/\d+|\d+(?:\.\d+)?|[½¼]", s):
        if part == "½": total += .5
        elif part == "¼": total += .25
        elif "/" in part:
            a, b = part.split("/")
            if int(b) == 0: return None
            total += int(a) / int(b)
        else: total += float(part)
    return total


def parse_dose_qty(s):
    """'1 tab' -> 1, '2 tsp' -> 2. A strength such as '500 mg' is not a count."""
    s = normalise(s).lower()
    if not s or re.search(r"\d\s*(mg|mcg|µg|g|iu)\b", s):
        return None
    m = re.match(rf"\s*({_NUM})\s*(?:x\s*)?(tab|tablet|cap|capsule|pill|ml|tsp|teaspoon|tbsp|drop|puff|sachet|unit|spoon)?s?\.?\s*$", s)
    if m:
        return to_number(m.group(1))
    words = {"one": 1, "two": 2, "three": 3, "half": .5}
    m = re.match(r"\s*(one|two|three|half)\b", s)
    return words[m.group(1)] if m else None


def parse_frequency(raw, dose_qty=None):
    """Returns times_per_day, units per time of day and units_per_day (None when unknown)."""
    s = normalise(raw).lower()
    out = {"status": "unparsed", "times_per_day": None, "schedule": None, "units_per_day": None,
           "as_needed": False, "note": ""}
    if not s:
        out["note"] = "No frequency written."
        return out
    if re.search(r"\b(then|taper\w*|followed)\b", s):
        out["note"] = "Changing or tapering dose: read it with a pharmacist."
        return out
    qty = parse_dose_qty(dose_qty)
    # Anything that is not "every day" must never be counted as a daily dose, even next to 1-0-1.
    if re.search(r"\b(monthly|fortnight\w*|a month|per month|every month|(?:once|twice) in \d+|every \d+ (?:days|weeks)|"
                 r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b", s):
        out["note"] = "Not an every-day medicine: read it with a pharmacist."
        return out
    if re.search(r"\b(weekly|week(?=\s*$)|a week|per week|every week|alternate days?|every other day|qod|eod)\b", s) and \
            re.search(r"\d\s*[-+]\s*\d|\b(twice|thrice|two times|three times|bd|bid|tds|tid)\b", s):
        out["note"] = "Not a simple daily dose: read it with a pharmacist."
        return out

    m = re.search(rf"(?<![\d/])({_NUM})\s*[-+–—]\s*({_NUM})\s*[-+–—]\s*({_NUM})(?:\s*[-+–—]\s*({_NUM}))?", s)
    if m:
        vals = [to_number(v) for v in m.groups() if v is not None]
        if any(v is None or v > 4 for v in vals):
            out["note"] = "Dose pattern has unusual numbers."
            return out
        keys = SLOTS if len(vals) == 4 else ("morning", "afternoon", "night")
        sched = {k: v for k, v in zip(keys, vals) if v}
        out.update(status="ok", schedule=sched, times_per_day=len(sched), units_per_day=sum(vals))
        return out

    t = re.sub(r"(?<=\b[a-z])\.(?=[a-z]\b)", "", s).replace(".", " ")   # b.i.d -> bid
    out["as_needed"] = bool(re.search(r"\b(sos|prn|as needed|when required|if needed)\b", t))
    hours = re.search(r"\b(?:q\s*(\d{1,2})\s*h(?:r|rly|ourly)?|every\s+(\d{1,2})\s*(?:h|hr|hrs|hours?))\b", t)

    if re.search(r"\b(weekly|once a week|once in a week|per week|every week)\b", t):
        if re.search(r"\b(twice|thrice|two times|three times)\b", t):
            out["note"] = "Several times a week: read it with a pharmacist."
            return out
        out.update(status="ok", note="Once a WEEK, not every day.")
        return out
    if re.search(r"\b(alternate days?|every other day|qod|eod)\b", t):
        out.update(status="ok", note="Every OTHER day, not every day.")
        return out

    found = {}
    for n, pat in ((4, r"\b(qid|qds|four times)\b"), (3, r"\b(tds|tid|thrice|three times)\b"),
                   (2, r"\b(bd|bid|twice)\b"), (1, r"\b(od|qd|once)\b")):
        if re.search(pat, t):
            found[n] = True
    if hours:
        h = int(hours.group(1) or hours.group(2))
        if h == 0 or 24 % h:
            out["note"] = "Hourly interval does not divide evenly into a day."
            return out
        found[24 // h] = True
    night = bool(re.search(r"\b(hs|qhs|at bed ?time|bed ?time|at night|nocte)\b", t))
    morning = bool(re.search(r"\b(om|mane|in the morning|every morning)\b", t))
    if not found and (night or morning or re.search(r"\b(daily|a day|per day)\b", t)):
        if not re.search(r"\d\s*(times|x)\b", t):
            found[1] = True
    if len(found) > 1:
        out["note"] = "Conflicting frequency words."
        return out
    if not found:
        if out["as_needed"]:
            out.update(status="ok", note="Only when needed. No limit per day is written: ask the pharmacist.")
        else:
            out["note"] = "Frequency not recognised."
        return out

    n = next(iter(found))
    sched = None
    each = qty if qty is not None else None
    if not hours and not out["as_needed"]:
        slots = {1: (["night"] if night else ["morning"] if morning else []),
                 2: ["morning", "night"], 3: ["morning", "afternoon", "night"], 4: list(SLOTS)}.get(n, [])
        sched = {k: each for k in slots} or None
    note = []
    if out["as_needed"]: note.append(f"Only when needed, up to {n} time(s) a day.")
    if hours: note.append(f"Every {24 // n} hours.")
    if n == 1 and not sched and not out["as_needed"] and not hours: note.append("Time of day not written.")
    if each is None: note.append("Number per dose is not written.")
    out.update(status="ok", times_per_day=n, schedule=sched,
               units_per_day=None if each is None else each * n, note=" ".join(note))
    return out


def time_slot(text):
    """Time of day for a once-daily medicine, from words or a clock time. None if absent or conflicting."""
    t = normalise(text).lower().replace(".", "")
    found = set()
    for hour, ap in re.findall(r"\b(1[0-2]|0?[1-9])(?::\d\d)?\s*([ap])m\b", t):
        h = int(hour) % 12 + (12 if ap == "p" else 0)
        found.add("morning" if 4 <= h < 12 else "afternoon" if 12 <= h < 16 else "evening" if 16 <= h < 20 else "night")
    if re.search(r"\b(hs|qhs|at bed ?time|bed ?time|at night|nocte)\b", t):
        found.add("night")
    if re.search(r"\b(om|mane|in the morning|every morning|before breakfast|after breakfast)\b", t):
        found.add("morning")
    return found.pop() if len(found) == 1 else None


def parse_duration_days(raw):
    s = normalise(raw).lower()
    m = re.search(r"(\d+)\s*/\s*(7|52|12)\b", s)          # 5/7 = 5 days, 2/52 = 2 weeks
    if m:
        return int(m.group(1)) * {"7": 1, "52": 7, "12": 30}[m.group(2)]
    m = re.search(r"(\d+)\s*(day|d\b|week|wk|month|mon)", s)
    if not m:
        return None
    return int(m.group(1)) * (7 if m.group(2) in ("week", "wk") else 30 if m.group(2).startswith("mon") else 1)


def strength_mg(raw):
    """Single-ingredient strength in mg; None for combinations and concentrations."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mg|g|mcg|µg)?\s*", normalise(raw).lower())
    if not m:
        return None
    v, unit = float(m.group(1)), m.group(2) or "mg"
    return v * 1000 if unit == "g" else v / 1000 if unit in ("mcg", "µg") else v
