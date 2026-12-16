"""Convert spoken number phrases to concise caption figures (and expand figures for TTS).

Voice says numbers in words; captions display clean figures (e.g. 'one dollar fifty' -> '$1.50',
'forty-two million' -> '42 million', 'sixty-nine percent' -> '69%', 'three cents' -> '3¢').
Small numbers (< 10) used as normal words ('people pay for one', 'one more trick',
'the two of them', 'three times bigger', 'first', 'half') remain words.
"""
from __future__ import annotations

import re
from typing import Any

UNITS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
TENS: dict[str, int] = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
SCALES: dict[str, str] = {
    "thousand": "thousand",
    "million": "million",
    "billion": "billion",
    "trillion": "trillion",
}
ORDINAL_SCALES: dict[str, int] = {
    "hundredth": 100,
    "thousandth": 1_000,
    "millionth": 1_000_000,
    "billionth": 1_000_000_000,
}
ORDINAL_UNITS: dict[str, int] = {
    "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
    "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
    "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50,
    "sixtieth": 60, "seventieth": 70, "eightieth": 80, "ninetieth": 90,
}
ORDINAL_LOW: dict[str, int] = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9,
}


def _ordinal_suffix(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _fmt_ordinal(n: int) -> str:
    body = f"{n:,}" if abs(n) >= 1000 else str(n)
    return f"{body}{_ordinal_suffix(n)}"


def _parse_compound_ordinal(core: str) -> int | None:
    if core in ORDINAL_UNITS:
        return ORDINAL_UNITS[core]
    if "-" in core:
        parts = core.split("-")
        if len(parts) == 2 and parts[0] in TENS and parts[1] in ORDINAL_LOW:
            return TENS[parts[0]] + ORDINAL_LOW[parts[1]]
    return None
UNIT_WORDS = {
    "dollar", "dollars", "euro", "euros", "cent", "cents", "percent",
    "thousand", "million", "billion", "trillion",
    "day", "days", "hour", "hours", "year", "years",
    "store", "stores", "member", "members", "item", "items",
}
PRICE_CUES = {
    "cost", "costs", "price", "priced", "pay", "pays", "paid",
    "plan", "fee", "fees", "for", "only", "just", "at",
}


def _strip_punct(tok: str) -> tuple[str, str, str]:
    """Return (leading_punct, core_lower, trailing_punct)."""
    m = re.match(r"^([^\w$€£¢]*)(.*?)([^\w%¢]*)$", tok)
    if not m:
        return "", tok.lower(), ""
    return m.group(1), m.group(2).lower(), m.group(3)


def _parse_compound_int(core: str) -> int | None:
    """Parse a single token like 'forty-two', 'sixty-nine', 'twenty', 'five' into int."""
    if core in UNITS:
        return UNITS[core]
    if core in TENS:
        return TENS[core]
    if "-" in core:
        parts = core.split("-")
        if len(parts) == 2 and parts[0] in TENS and parts[1] in UNITS and 1 <= UNITS[parts[1]] <= 9:
            return TENS[parts[0]] + UNITS[parts[1]]
    return None


def _parse_number_words(cores: list[str], start: int) -> tuple[float | int | None, int, bool]:
    """Parse a spoken cardinal/decimal number starting at `start`.
    Returns (value, end_idx_exclusive, is_decimal). Handles up to 999,999 (before scale word)."""
    n = len(cores)
    i = start
    if i >= n:
        return None, start, False

    val = _parse_compound_int(cores[i])
    if val is None:
        return None, start, False

    total = val
    i += 1

    # "two hundred [and] forty-five"
    if i < n and cores[i] == "hundred" and 1 <= total <= 9:
        total *= 100
        i += 1
        if i < n and cores[i] == "and":
            # Only consume 'and' if followed by a number word
            if i + 1 < n and _parse_compound_int(cores[i + 1]) is not None:
                i += 1
        if i < n:
            nxt = _parse_compound_int(cores[i])
            if nxt is not None and nxt < 100:
                total += nxt
                i += 1
                if nxt in TENS.values() and i < n:
                    u = UNITS.get(cores[i])
                    if u is not None and 1 <= u <= 9:
                        total += u
                        i += 1
    elif val in TENS.values() and i < n:
        # "forty two" (unhyphenated)
        u = UNITS.get(cores[i])
        if u is not None and 1 <= u <= 9:
            total += u
            i += 1

    # "two thousand one hundred"
    if i < n and cores[i] == "thousand" and total < 1000:
        # Check if followed by another hundred/tens (e.g. "two thousand one hundred") -> combine into 2100
        if i + 1 < n and _parse_compound_int(cores[i + 1]) is not None:
            sub, sub_end, _ = _parse_number_words(cores, i + 1)
            if isinstance(sub, int) and sub < 1000:
                return total * 1000 + sub, sub_end, False

    # Decimal: "one point five" / "five point nine" / "eleven point seven"
    if i + 1 < n and cores[i] == "point":
        dec_digits: list[str] = []
        j = i + 1
        while j < n and cores[j] in UNITS and UNITS[cores[j]] < 10:
            dec_digits.append(str(UNITS[cores[j]]))
            j += 1
        if dec_digits:
            return float(f"{total}.{''.join(dec_digits)}"), j, True

    return total, i, False


def _fmt_num(val: int | float, is_decimal: bool) -> str:
    if is_decimal or isinstance(val, float):
        s = f"{float(val):.4f}".rstrip("0").rstrip(".")
        return s
    return f"{int(val):,}" if abs(int(val)) >= 1000 else str(int(val))


def display_tokens(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group consecutive spoken number words into single caption tokens with figure display text.
    Preserves start time of the first word and end time of the last word in each group."""
    if not words:
        return []

    n = len(words)
    parsed = [_strip_punct(str(w.get("word", ""))) for w in words]
    cores = [p[1] for p in parsed]

    out: list[dict[str, Any]] = []
    i = 0
    while i < n:
        lead_p, core, trail_p = parsed[i]

        # 0. Compound ordinals >= 10 ("twenty-first" -> 21st, "tenth" -> 10th)
        ord_single = _parse_compound_ordinal(core)
        if ord_single is not None:
            out.append({
                "word": f"{lead_p}{_fmt_ordinal(ord_single)}{trail_p}",
                "start": words[i]["start"],
                "end": words[i]["end"],
            })
            i += 1
            continue

        # 1. Year patterns: "nineteen eighty-five" -> 1985, "twenty twenty-four" -> 2024
        if core in ("nineteen", "twenty") and i + 1 < n and not trail_p:
            y2 = _parse_compound_int(cores[i + 1])
            prev_is_price = i > 0 and cores[i - 1] in PRICE_CUES
            if y2 is not None and 10 <= y2 <= 99 and not (prev_is_price and y2 in (99, 95, 49, 50, 25, 75)):
                century = 1900 if core == "nineteen" else 2000
                yr = century + y2
                if 1900 <= yr <= 2099:
                    end_p = parsed[i + 1][2]
                    out.append({
                        "word": f"{lead_p}{yr}{end_p}",
                        "start": words[i]["start"],
                        "end": words[i + 1]["end"],
                    })
                    i += 2
                    continue

        # 2. Spoken dollars + cents: "one dollar fifty" / "one dollar and fifty cents" -> "$1.50"
        val, end_i, is_dec = _parse_number_words(cores, i)
        if val is not None and not is_dec and isinstance(val, int) and val < 1000:
            # Check for "dollar(s) <cents>" (e.g. "one dollar fifty")
            if end_i < n and cores[end_i] in ("dollar", "dollars") and not parsed[end_i - 1][2]:
                j = end_i + 1
                if j < n and cores[j] == "and" and not parsed[end_i][2]:
                    j += 1
                if j < n and not parsed[end_i][2]:
                    cents = _parse_compound_int(cores[j])
                    if cents is not None and 1 <= cents <= 99:
                        k = j + 1
                        if k < n and cores[k] in ("cent", "cents") and not parsed[j][2]:
                            k += 1
                        end_p = parsed[k - 1][2]
                        out.append({
                            "word": f"{lead_p}${val}.{cents:02d}{end_p}",
                            "start": words[i]["start"],
                            "end": words[k - 1]["end"],
                        })
                        i = k
                        continue

            # Check for spoken prices: "four ninety-nine", "nine ninety-nine", "twelve ninety-nine", "one fifty"
            if 1 <= val <= 99 and end_i == i + 1 and end_i < n and not trail_p:
                prev_is_price = i > 0 and cores[i - 1] in PRICE_CUES
                nxt_core = cores[end_i]
                cents = _parse_compound_int(nxt_core)
                if cents is not None and 10 <= cents <= 99:
                    is_spoken_price = False
                    if 1 <= val <= 9:
                        is_spoken_price = (
                            "-" in nxt_core
                            or (val == 1 and nxt_core == "fifty")
                            or (prev_is_price and nxt_core in TENS)
                        )
                    else:
                        is_spoken_price = (
                            ("-" in nxt_core or nxt_core in TENS)
                            and (cents in (99, 95, 49, 50, 25, 75, 90) or prev_is_price)
                        )
                    if is_spoken_price:
                        end_p = parsed[end_i][2]
                        out.append({
                            "word": f"{lead_p}${val}.{cents:02d}{end_p}",
                            "start": words[i]["start"],
                            "end": words[end_i]["end"],
                        })
                        i = end_i + 1
                        continue

        # 3. General cardinal / decimal number + optional scale + optional currency/unit
        if val is not None:
            # Ensure no sentence-ending punctuation splits the number itself
            internal_break = any(parsed[k][2] for k in range(i, end_i - 1))
            if not internal_break:
                j = end_i
                scale_word: str | None = None
                if j < n and not parsed[j - 1][2] and cores[j] in SCALES:
                    scale_word = SCALES[cores[j]]
                    j += 1

                # Check trailing ordinal scale ("one hundred thousandth" -> 100,000th)
                if j < n and not parsed[j - 1][2] and cores[j] in ORDINAL_SCALES and not is_dec and isinstance(val, int):
                    ord_val = val * ORDINAL_SCALES[cores[j]]
                    end_p = parsed[j][2]
                    out.append({
                        "word": f"{lead_p}{_fmt_ordinal(ord_val)}{end_p}",
                        "start": words[i]["start"],
                        "end": words[j]["end"],
                    })
                    i = j + 1
                    continue

                # Check trailing unit / currency word
                next_core = cores[j] if (j < n and not parsed[j - 1][2]) else ""

                # Case A: "... [scale] dollar(s)/euro(s)" -> "$303 billion", "$33", "€15.5 billion", "€24"
                if next_core in ("dollar", "dollars", "euro", "euros"):
                    end_p = parsed[j][2]
                    num_s = _fmt_num(val, is_dec)
                    sym = "€" if next_core.startswith("euro") else "$"
                    disp = f"{sym}{num_s} {scale_word}" if scale_word else f"{sym}{num_s}"
                    out.append({
                        "word": f"{lead_p}{disp}{end_p}",
                        "start": words[i]["start"],
                        "end": words[j]["end"],
                    })
                    i = j + 1
                    continue

                # Case B: "... cent(s)" -> "3¢"
                if next_core in ("cent", "cents") and scale_word is None:
                    end_p = parsed[j][2]
                    num_s = _fmt_num(val, is_dec)
                    out.append({
                        "word": f"{lead_p}{num_s}¢{end_p}",
                        "start": words[i]["start"],
                        "end": words[j]["end"],
                    })
                    i = j + 1
                    continue

                # Case C: "... percent" -> "69%"
                if next_core == "percent" and scale_word is None:
                    end_p = parsed[j][2]
                    num_s = _fmt_num(val, is_dec)
                    out.append({
                        "word": f"{lead_p}{num_s}%{end_p}",
                        "start": words[i]["start"],
                        "end": words[j]["end"],
                    })
                    i = j + 1
                    continue

                # Case D: number + scale ("42 million", "245 million", "1.5 billion"; exact integer thousand -> "4,000", "670,000")
                if scale_word is not None:
                    end_p = parsed[j - 1][2]
                    if scale_word == "thousand" and not is_dec and isinstance(val, int) and val < 1000:
                        disp = f"{val * 1000:,}"
                    else:
                        num_s = _fmt_num(val, is_dec)
                        disp = f"{num_s} {scale_word}"
                    out.append({
                        "word": f"{lead_p}{disp}{end_p}",
                        "start": words[i]["start"],
                        "end": words[j - 1]["end"],
                    })
                    i = j
                    continue

                # Case E: number + unit word (days, hours, years, stores, members, items) -> group "<num> <unit>"
                if next_core in ("day", "days", "hour", "hours", "year", "years",
                                 "store", "stores", "member", "members", "item", "items"):
                    end_p = parsed[j][2]
                    num_s = _fmt_num(val, is_dec)
                    out.append({
                        "word": f"{lead_p}{num_s} {next_core}{end_p}",
                        "start": words[i]["start"],
                        "end": words[j]["end"],
                    })
                    i = j + 1
                    continue

                # Case F: standalone number >= 10 or decimal -> convert to figure (small < 10 stays words!)
                if is_dec or float(val) >= 10:
                    end_p = parsed[j - 1][2]
                    num_s = _fmt_num(val, is_dec)
                    out.append({
                        "word": f"{lead_p}{num_s}{end_p}",
                        "start": words[i]["start"],
                        "end": words[j - 1]["end"],
                    })
                    i = j
                    continue

        # Default: keep token unchanged
        out.append(dict(words[i]))
        i += 1

    return out


# -- TTS speech expansion helper for scripts written with figures -------------

_ONES_W = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
           "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS_W = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _int_to_words(n: int) -> str:
    if n < 0:
        return "minus " + _int_to_words(-n)
    if n < 20:
        return _ONES_W[n]
    if n < 100:
        t, u = divmod(n, 10)
        return _TENS_W[t] if u == 0 else f"{_TENS_W[t]}-{_ONES_W[u]}"
    if n < 1000:
        h, r = divmod(n, 100)
        return f"{_ONES_W[h]} hundred" if r == 0 else f"{_ONES_W[h]} hundred and {_int_to_words(r)}"
    if n < 1_000_000:
        th, r = divmod(n, 1000)
        return f"{_int_to_words(th)} thousand" if r == 0 else f"{_int_to_words(th)} thousand {_int_to_words(r)}"
    return str(n)


def _num_str_to_words(s: str) -> str:
    clean = s.replace(",", "")
    if "." in clean:
        a, b = clean.split(".", 1)
        left = _int_to_words(int(a)) if a else "zero"
        right = " ".join(_ONES_W[int(ch)] for ch in b if ch.isdigit())
        return f"{left} point {right}".strip()
    return _int_to_words(int(clean))


def speech_text(text: str) -> str:
    """Expand figures in script text to spoken words for TTS (leaves already-worded text unchanged)."""
    out = str(text or "")

    # $1.50 (dollars + cents) -> "one dollar fifty"; $12.99 -> "twelve ninety-nine"
    def _rep_price(m: re.Match) -> str:
        d = int(m.group(1).replace(",", ""))
        c = int(m.group(2))
        dw = _int_to_words(d)
        unit = "dollar" if d == 1 else "dollars"
        if c == 0:
            return f"{dw} {unit}"
        if c == 99:
            return f"{dw} {_int_to_words(c)}"
        return f"{dw} {unit} {_int_to_words(c)}"

    out = re.sub(r"\$(\d[\d,]*)\.(\d{2})\b(?!\s*(?:thousand|million|billion|trillion)\b)", _rep_price, out)

    # $303 billion / $5.9B -> "three hundred and three billion dollars"
    scale_map = {"k": "thousand", "m": "million", "b": "billion", "t": "trillion"}

    def _rep_dollar_scale(m: re.Match) -> str:
        num = _num_str_to_words(m.group(1))
        sc = m.group(2).lower()
        sc = scale_map.get(sc, sc)
        return f"{num} {sc} dollars"

    out = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion|[KMBT])\b", _rep_dollar_scale, out, flags=re.IGNORECASE)

    # $65 -> "sixty-five dollars"
    out = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)\b", lambda m: f"{_num_str_to_words(m.group(1))} {'dollar' if m.group(1) == '1' else 'dollars'}", out)

    # 3¢ -> "three cents"
    out = re.sub(r"\b(\d+)\s*¢", lambda m: f"{_int_to_words(int(m.group(1)))} {'cent' if m.group(1) == '1' else 'cents'}", out)

    # 69% -> "sixty-nine percent"
    out = re.sub(r"\b(\d[\d,]*(?:\.\d+)?)%", lambda m: f"{_num_str_to_words(m.group(1))} percent", out)

    return out
