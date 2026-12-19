"""AutoBot - the conversational brain behind the voice assistant.

The browser turns speech into text (Web Speech API) and sends it to /chat.
This module understands that sentence, fills the car details it finds
(year, showroom price, kms, fuel, seller, transmission, owners), asks for
whatever is still missing, and tells the app when it is time to predict.

It is deliberately rule-based: no API key, no internet call, no cost, and it
works the same on your laptop and on Render.
"""
import re
from datetime import date

FIELD_ORDER = [
    "year",
    "present_price",
    "kms_driven",
    "fuel_type",
    "seller_type",
    "transmission",
    "owner",
]

CHOICES = {
    "fuel_type": ["Petrol", "Diesel", "CNG"],
    "seller_type": ["Individual", "Dealer"],
    "transmission": ["Manual", "Automatic"],
    "owner": [0, 1, 2, 3],
}

PROMPTS = {
    "year": "Which year was the car made?",
    "present_price": "What is the showroom price of this model today, in lakhs?",
    "kms_driven": "How many kilometres has it been driven?",
    "fuel_type": "Which fuel does it use: Petrol, Diesel or CNG?",
    "seller_type": "Are you selling as an Individual or through a Dealer?",
    "transmission": "Is it Manual or Automatic?",
    "owner": "How many previous owners has it had? Say zero if you are the first owner.",
}

HELP_TEXT = (
    "Just tell me about your car and I will fill the form and estimate the price. "
    "For example: 2017 petrol manual, showroom price 8 lakh, 45000 kilometres, "
    "individual seller, first owner. You can say it all at once or answer my questions "
    "one by one. You can also say: change fuel to diesel, repeat, or start over."
)

# --------------------------------------------------------------------------
# Text normalisation: spoken numbers -> digits
# --------------------------------------------------------------------------
_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_NUMWORDS = set(_UNITS) | set(_TENS) | {"hundred", "thousand"}

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_HINDI_WORDS = {
    "लाख": "lakh", "किलोमीटर": "km", "हजार": "thousand", "हज़ार": "thousand",
    "पेट्रोल": "petrol", "डीजल": "diesel", "डीज़ल": "diesel", "सीएनजी": "cng",
    "मैनुअल": "manual", "मैन्युअल": "manual", "ऑटोमैटिक": "automatic",
    "ऑटोमेटिक": "automatic", "डीलर": "dealer", "इंडिविजुअल": "individual",
    "पहला": "first", "पहले": "first", "दूसरा": "second", "तीसरा": "third",
}


def _core(token):
    return token.strip(",.;:!?").lower()


def _run_value(tokens):
    total = cur = 0
    for t in tokens:
        if t == "and":
            continue
        if t in _UNITS:
            cur += _UNITS[t]
        elif t in _TENS:
            cur += _TENS[t]
        elif t == "hundred":
            cur = (cur or 1) * 100
        elif t == "thousand":
            total += (cur or 1) * 1000
            cur = 0
    return total + cur


def words_to_digits(text):
    """'forty five thousand' -> '45000' (only the number words are replaced)."""
    tokens = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text).split()
    out, i, n = [], 0, len(tokens)
    while i < n:
        if _core(tokens[i]) in _NUMWORDS:
            j = i
            while j < n:
                c = _core(tokens[j])
                if c in _NUMWORDS or (
                    c == "and" and j > i and j + 1 < n and _core(tokens[j + 1]) in _NUMWORDS
                ):
                    j += 1
                else:
                    break
            out.append(str(_run_value([_core(t) for t in tokens[i:j]])))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out)


_TENS_RE = "|".join(_TENS)
_TEENS_RE = "ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
_DIGIT_RE = "one|two|three|four|five|six|seven|eight|nine"
_SPOKEN_YEAR = re.compile(
    rf"\b(nineteen|twenty)[ -]+(?:(?P<tens>{_TENS_RE})(?:[ -]+(?P<unit>{_DIGIT_RE}))?"
    rf"|(?P<teen>{_TEENS_RE})|(?:oh|zero)[ -]+(?P<oh>{_DIGIT_RE}))\b"
)


def _spoken_years(text):
    """'twenty seventeen' -> '2017', 'nineteen ninety eight' -> '1998'."""

    def repl(m):
        base = 1900 if m.group(1) == "nineteen" else 2000
        if m.group("tens"):
            tail = _TENS[m.group("tens")] + (_UNITS[m.group("unit")] if m.group("unit") else 0)
        elif m.group("teen"):
            tail = _UNITS[m.group("teen")]
        else:
            tail = _UNITS[m.group("oh")]
        return str(base + tail)

    return _SPOKEN_YEAR.sub(repl, text)


def normalize(text):
    t = text.translate(_DEVANAGARI_DIGITS)
    for hindi, eng in _HINDI_WORDS.items():
        t = t.replace(hindi, f" {eng} ")
    t = t.lower()
    t = _spoken_years(t)
    t = words_to_digits(t)
    t = re.sub(r"(\d+)\s+point\s+(\d+)", r"\1.\2", t)  # 5 point 5 -> 5.5
    t = re.sub(r"(?<=\d),(?=\d)", "", t)  # 4,25,000 -> 425000
    t = re.sub(
        r"(\d+(?:\.\d+)?)\s*k\b",
        lambda m: str(int(round(float(m.group(1)) * 1000))),
        t,
    )  # 45k -> 45000
    t = re.sub(r"(\d+(?:\.\d+)?)\s+thousand\b", lambda m: str(int(float(m.group(1)) * 1000)), t)
    return t


# --------------------------------------------------------------------------
# Slot extraction
# --------------------------------------------------------------------------
_OWNER_WORD_PATTERNS = [
    (r"\b(?:first|1st|single|sole)[ -]?(?:hand|owner)\b|\bonly owner\b|\bno previous owners?\b"
     r"|\b0 (?:previous )?owners?\b", 0),
    (r"\b(?:second|2nd)[ -]?(?:hand|owner)\b", 1),
    (r"\b(?:third|3rd)[ -]?(?:hand|owner)\b", 2),
    (r"\b(?:fourth|4th)[ -]?(?:hand|owner)\b", 3),
]


def _max_year():
    return date.today().year + 1


def _remove(text, m):
    return text[: m.start()] + " " + text[m.end():]


def extract(text, awaiting=None):
    """Return (found_slots, notes) from one user sentence."""
    t = normalize(text)
    found, notes = {}, []
    work = t

    # --- kilometres driven -------------------------------------------------
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:kms?|kilomet\w*|kilos?)\b(?!\s*/)", work)
    if m:
        found["kms_driven"] = int(float(m.group(1)))
        work = _remove(work, m)
    else:
        m = re.search(r"(?:driven|odometer|odo|clocked|covered|run|ran)\D{0,12}?(\d+(?:\.\d+)?)", work)
        if m and float(m.group(1)) >= 1000:
            found["kms_driven"] = int(float(m.group(1)))
            work = _remove(work, m)

    # --- showroom (present) price in lakhs ----------------------------------
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakhs?|lacs?|lak)\b", work)
    if not m:
        m = re.search(
            r"(?:present|showroom|current|market)\s*(?:price|cost|value)?\s*"
            r"(?:is|of|:|=|around|about|approximately)?\s*(\d+(?:\.\d+)?)",
            work,
        )
    if m and 0.1 <= float(m.group(1)) <= 200:
        found["present_price"] = round(float(m.group(1)), 2)
        work = _remove(work, m)

    # --- previous owners ----------------------------------------------------
    for pattern, value in _OWNER_WORD_PATTERNS:
        m = re.search(pattern, work)
        if m:
            found["owner"] = value
            work = _remove(work, m)
            break
    else:
        m = re.search(r"\b(\d)\s*(?:previous\s+)?owners?\b", work) or re.search(
            r"\bowners?\s*(?:is|are|=|:|count)?\s*(\d)\b", work
        )
        if m:
            found["owner"] = min(int(m.group(1)), 3)
            work = _remove(work, m)

    # --- year ----------------------------------------------------------------
    for m in re.finditer(r"\b(199\d|20[0-3]\d)\b", work):
        if 1990 <= int(m.group(1)) <= _max_year():
            found["year"] = int(m.group(1))
            work = _remove(work, m)
            break

    # --- categorical words ---------------------------------------------------
    if re.search(r"\bpetrol\b|\bgasoline\b", t):
        found["fuel_type"] = "Petrol"
    elif re.search(r"\bdiesel\b", t):
        found["fuel_type"] = "Diesel"
    elif re.search(r"\bcng\b", t):
        found["fuel_type"] = "CNG"

    if re.search(r"\bdealer(?:ship)?\b", t):
        found["seller_type"] = "Dealer"
    elif re.search(r"\bindividual\b|\bprivate\b|\bmyself\b|\bpersonally\b", t):
        found["seller_type"] = "Individual"

    if re.search(r"\bmanual\b|\bstick\b", t):
        found["transmission"] = "Manual"
    elif re.search(r"\bautomatic\b|\bauto\b", t):
        found["transmission"] = "Automatic"

    # --- a bare answer to the question we just asked --------------------------
    if awaiting and awaiting not in found:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", work)]
        if awaiting == "year" and nums and 1990 <= nums[0] <= _max_year():
            found["year"] = int(nums[0])
        elif awaiting == "present_price" and nums and 0.1 <= nums[0] <= 200:
            found["present_price"] = round(nums[0], 2)
        elif awaiting == "kms_driven" and nums:
            v = nums[0]
            if v < 1000:
                notes.append(f"I read {v:g} as {v:g} thousand.")
                v *= 1000
            found["kms_driven"] = int(v)
        elif awaiting == "owner":
            if nums and nums[0] <= 9:
                found["owner"] = min(int(nums[0]), 3)
            elif re.search(r"\b(none|no|nobody|nil|zero|nope|first|me)\b", t):
                found["owner"] = 0
            elif re.search(r"\bsecond\b", t):
                found["owner"] = 1
            elif re.search(r"\bthird\b", t):
                found["owner"] = 2
            elif re.search(r"\bfourth\b", t):
                found["owner"] = 3

    return found, notes


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------
def format_inr(amount):
    """4250000 -> '₹42,50,000' (Indian digit grouping)."""
    n = int(round(amount))
    sign = "-" if n < 0 else ""
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return f"{sign}₹{s}"


def _lakh_words(x):
    if x < 1:
        return f"{int(round(x * 100000)):,} rupees"
    return f"{x:.2f}".rstrip("0").rstrip(".") + " lakh rupees"


def describe_found(found):
    bits = []
    if "year" in found:
        bits.append(f"year {found['year']}")
    if "present_price" in found:
        bits.append(f"showroom price {found['present_price']:g} lakh")
    if "kms_driven" in found:
        bits.append(f"{found['kms_driven']:,} kilometres")
    if "fuel_type" in found:
        bits.append(found["fuel_type"])
    if "seller_type" in found:
        bits.append(f"{found['seller_type'].lower()} seller")
    if "transmission" in found:
        bits.append(found["transmission"].lower())
    if "owner" in found:
        o = found["owner"]
        bits.append("first owner" if o == 0 else f"{o} previous owner{'s' if o != 1 else ''}")
    return ", ".join(bits)


def describe_result(result):
    price = result["price_lakhs"]
    text = f"The estimated selling price is about {_lakh_words(price)}."
    if result.get("low_lakhs") is not None and result["high_lakhs"] - result["low_lakhs"] >= 0.05:
        text += (
            f" A likely range is {result['low_lakhs']:g} to {result['high_lakhs']:g} lakh."
        )
    if result.get("retained_pct") is not None:
        text += f" That is about {result['retained_pct']} percent of the showroom price."
    return text


# --------------------------------------------------------------------------
# The conversation step
# --------------------------------------------------------------------------
_RESET = re.compile(
    r"\b(reset|restart|start over|start again|start fresh|new estimate|another car|"
    r"different car|next car|clear (?:all|everything|the form|form|data))\b"
)
_HELP = re.compile(r"\b(help|what can you do|how does this work|how do i|instructions?)\b")
_BYE = re.compile(
    r"\b(bye|goodbye|good bye|stop listening|stop|that is all|that's all|exit|quit|"
    r"thanks|thank you|shukriya|dhanyavad)\b"
)
_GREET = re.compile(r"^\s*(hi|hello|hey|namaste|namaskar|good (?:morning|afternoon|evening))\b")
_REPEAT = re.compile(r"\b(repeat|say (?:it )?again|once more|read (?:it|that|the (?:result|price)))\b")
_SUMMARY = re.compile(r"\b(summary|what do you have|so far|status|my details|what have i told)\b")
_WANTS = re.compile(
    r"\b(predict|estimate|calculate|price|worth|value|how much|go ahead|do it|submit|"
    r"yes|yeah|yep|sure|okay|ok|haan|kar do|check)\b"
)


def handle(text, slots, awaiting):
    """Process one message. Returns a dict the Flask route turns into JSON."""
    slots = dict(slots)
    out = {
        "reply": "",
        "ack": "",
        "slots": slots,
        "awaiting": awaiting,
        "predict": False,
        "reset": False,
        "end": False,
    }
    raw = (text or "").strip()
    low = raw.lower()

    if not raw:
        out["reply"] = "I did not catch anything. " + (PROMPTS.get(awaiting) or "Tell me about your car.")
        return out

    if _RESET.search(low):
        out.update(slots={}, awaiting="year", reset=True)
        out["reply"] = "Okay, starting fresh. " + PROMPTS["year"]
        return out

    found, notes = extract(raw, awaiting)
    slots.update(found)
    missing = [f for f in FIELD_ORDER if f not in slots]

    if not found:
        if _HELP.search(low):
            out["reply"] = HELP_TEXT
            return out
        if _REPEAT.search(low):
            if missing:
                out["reply"] = "I have not made an estimate yet. " + PROMPTS[missing[0]]
                out["awaiting"] = missing[0]
            else:
                out["predict"] = True
            return out
        if _SUMMARY.search(low):
            have = describe_found(slots)
            if not have:
                out["reply"] = "I do not have any details yet. " + PROMPTS["year"]
                out["awaiting"] = "year"
            elif missing:
                out["reply"] = f"So far I have: {have}. " + PROMPTS[missing[0]]
                out["awaiting"] = missing[0]
            else:
                out["reply"] = f"I have: {have}. Say estimate and I will work out the price."
                out["awaiting"] = None
            return out
        if _BYE.search(low):
            out["reply"] = "You're welcome! Tap the mic whenever you want another estimate."
            out["end"] = True
            return out
        if _GREET.search(low):
            out["reply"] = "Hello! Tell me about your car, or I can ask you the questions one by one. " + (
                PROMPTS[missing[0]] if missing else "I already have all the details."
            )
            out["awaiting"] = missing[0] if missing else None
            return out

    ack = describe_found(found)
    if ack:
        ack = "Got it: " + ack + "."
    if notes:
        ack = (ack + " " + " ".join(notes)).strip()
    out["ack"] = ack

    wants = bool(_WANTS.search(low))
    if not missing and (found or wants):
        out["predict"] = True
        out["awaiting"] = None
        out["reply"] = ack
    elif missing:
        nxt = missing[0]
        out["awaiting"] = nxt
        if found:
            out["reply"] = f"{ack} {PROMPTS[nxt]}"
        elif wants:
            out["reply"] = "I need a few details first. " + PROMPTS[nxt]
        elif awaiting:
            out["reply"] = "Sorry, I did not catch that. " + PROMPTS[nxt]
        else:
            out["reply"] = (
                "I can estimate your used car's price. Tell me the year, showroom price, "
                "kilometres, fuel, seller type, transmission and owners, all at once or one by one. "
                + PROMPTS[nxt]
            )
    else:
        out["awaiting"] = None
        out["reply"] = "I already have every detail. Say estimate and I will work out the price."
    return out
