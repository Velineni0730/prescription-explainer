import difflib, json, pathlib, re

LEXICON = json.loads((pathlib.Path(__file__).resolve().parent.parent / "data" / "lexicon.json").read_text("utf-8"))
_NAMES = {a.lower(): g for g, v in LEXICON.items() for a in [g, *v["aliases"]]}
_FORM = r"^(?:tab|tablet|cap|capsule|syp|syrup|inj|injection|oint|drops?|susp|t|c)\b\.?\s*"


def clean_name(name):
    s = re.sub(_FORM, "", str(name or "").strip().lower())
    s = re.sub(r"\b\d+(\.\d+)?\s*(mg|mcg|g|ml|iu)\b", "", s)
    s = re.sub(r"[\s\-]+\d+(\.\d+)?$", "", s.strip())       # "dolo 650" -> "dolo"
    return re.sub(r"\s+", " ", s).strip(" .-")


def lookup(name):
    """(generic, info, match) where match is 'exact', 'possible' (never auto-corrected) or None."""
    n = clean_name(name)
    if n in _NAMES:
        return _NAMES[n], LEXICON[_NAMES[n]], "exact"
    close = difflib.get_close_matches(n, list(_NAMES), 1, 0.8) if len(n) >= 4 else []
    if close:
        return _NAMES[close[0]], LEXICON[_NAMES[close[0]]], "possible"
    return None, None, None
