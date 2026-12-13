"""Rule-based PII detectors for Indian personal data (English + Hindi).

All detection is local: regular expressions, checksums (Verhoeff, Luhn,
GSTIN) and context words. No values leave the machine.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

HIGH, MEDIUM, LOW = "high", "medium", "low"


@dataclass
class Match:
    pii_type: str
    category: str
    confidence: str
    start: int
    end: int
    value: str
    count: int = 1
    extra: dict = field(default_factory=dict)


# PII type -> category
CATEGORIES = {
    "Aadhaar": "Government ID",
    "Aadhaar VID": "Government ID",
    "PAN": "Government ID",
    "Voter ID": "Government ID",
    "Passport": "Government ID",
    "Driving licence": "Government ID",
    "Ration card": "Government ID",
    "ABHA number": "Health",
    "ABHA address": "Health",
    "Health ID": "Health",
    "Health data": "Health",
    "Mobile": "Contact",
    "Email": "Contact",
    "Address": "Contact",
    "PIN code": "Contact",
    "Bank account": "Financial",
    "IFSC": "Financial",
    "Card number": "Financial",
    "UPI ID": "Financial",
    "UAN / PF": "Financial",
    "ESIC": "Financial",
    "Salary": "Employment",
    "Employee ID": "Employment",
    "Name": "Personal",
    "Date of birth": "Personal",
    "Age": "Personal",
    "Gender": "Personal",
    "Religion": "Personal",
    "Caste": "Personal",
    "Marital status": "Personal",
    "Vehicle number": "Personal",
    "GSTIN": "Business",
    "Other language": "Language",
}

PRIORITY = {  # higher wins when two matches overlap
    "Aadhaar": 100, "ABHA number": 95, "Card number": 90, "Aadhaar VID": 88,
    "GSTIN": 85, "PAN": 80, "IFSC": 80, "Driving licence": 75, "Passport": 74,
    "Voter ID": 70, "Email": 70, "ABHA address": 72, "UPI ID": 71,
    "Bank account": 65, "UAN / PF": 64, "ESIC": 63, "Health ID": 62,
    "Ration card": 61, "Employee ID": 60, "Mobile": 55, "Date of birth": 50,
    "Name": 45, "Address": 40, "Vehicle number": 35, "Salary": 34,
    "PIN code": 30, "Age": 20, "Gender": 20, "Religion": 20, "Caste": 20,
    "Marital status": 20,
}

# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalise(text: str) -> str:
    """Same-length normalisation (offsets stay valid)."""
    return text.translate(_DEVANAGARI_DIGITS)


# --------------------------------------------------------------------------
# Checksums
# --------------------------------------------------------------------------

_V_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_V_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_valid(num: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = _V_D[c][_V_P[i % 8][int(ch)]]
    return c == 0


def luhn_valid(num: str) -> bool:
    total, alt = 0, False
    for ch in reversed(num):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_valid(g: str) -> bool:
    total = 0
    for i, ch in enumerate(g[:14]):
        v = _GST_CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _GST_CHARS[(36 - total % 36) % 36] == g[14]


def digits(s: str) -> str:
    return re.sub(r"\D", "", s)


# --------------------------------------------------------------------------
# Context helpers
# --------------------------------------------------------------------------

def _ctx(text: str, start: int, end: int, before: int = 40, after: int = 15) -> str:
    return text[max(0, start - before):start].lower() + " " + text[end:end + after].lower()


def _has(words, ctx: str) -> bool:
    return any(w in ctx for w in words)


NEG_CONTEXT = (
    "order", "invoice", "inv no", "ref", "txn", "transaction", "sku", "serial",
    "product", "item", "tracking", "awb", "batch", "lot no", "receipt",
    "challan", "ticket", "isbn", "barcode", "utr", "rrn", "file no", "folio",
)

AADHAAR_CTX = ("aadhaar", "aadhar", "adhar", "uid", "uidai", "आधार", "ādhār")
MOBILE_CTX = ("mobile", "mob", "phone", "ph", "cell", "contact", "whatsapp",
              "tel", "मोबाइल", "मोबाईल", "फोन", "फ़ोन", "संपर्क", "दूरभाष")
ACCOUNT_CTX = ("account", "a/c", "acct", "acc no", "ac no", "khata", "खाता", "बैंक")
VOTER_CTX = ("voter", "epic", "election", "मतदाता", "निर्वाचन")
PASSPORT_CTX = ("passport", "पासपोर्ट")
DL_CTX = ("driving", "licence", "license", "dl no", "dl:", " dl ", "d.l.", "ड्राइविंग", "लाइसेंस")
ABHA_CTX = ("abha", "health id", "healthid", "आभा", "आयुष्मान")
PIN_CTX = ("pin", "pincode", "pin code", "postal", "पिन", "पिनकोड")
CARD_CTX = ("card", "credit", "debit", "visa", "mastercard", "rupay", "कार्ड")

# Indian state / UT codes used in driving licences and vehicle numbers
STATE_CODES = set(
    "AN AP AR AS BR CG CH DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ "
    "NL OD OR PB PY RJ SK TG TN TR TS UK UP WB".split()
)

HEALTH_TERMS = (
    "tb", "tuberculosis", "hiv", "aids", "art centre", "diagnos", "pregnan",
    "anc", "pnc", "diabet", "hypertension", "cancer", "disabilit", "leprosy",
    "malaria", "dengue", "covid", "patient", "disease", "treatment", "mental health",
    "टीबी", "क्षय", "रोग", "बीमारी", "मरीज", "रोगी", "गर्भवती", "प्रसव", "विकलांग",
    "दिव्यांग", "उपचार", "निदान",
)

# --------------------------------------------------------------------------
# Regexes
# --------------------------------------------------------------------------

F = re.IGNORECASE
DEV = r"ऀ-ॿ"

RX = {
    "aadhaar": re.compile(r"(?<![\d\w])([2-9]\d{3})([ \-]?)(\d{4})\2(\d{4})(?![\d\w])"),
    "vid": re.compile(r"(?<![\d\w])(\d{4}[ \-]?\d{4}[ \-]?\d{4}[ \-]?\d{4})(?![\d\w])"),
    "pan": re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPTE][A-Z]\d{4}[A-Z](?![A-Za-z0-9])"),
    "gstin": re.compile(r"(?<![A-Za-z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])"),
    "epic": re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}\d{7}(?![A-Za-z0-9])"),
    "passport": re.compile(r"(?<![A-Za-z0-9])[A-PR-WY][1-9]\d ?\d{4}[1-9](?![A-Za-z0-9])"),
    "dl": re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})[ \-]?(\d{2})[ \-]?((?:19|20)\d{2})[ \-]?(\d{7})(?![A-Za-z0-9])"),
    "abha_num": re.compile(r"(?<![\d\w])(\d{2}[ \-]\d{4}[ \-]\d{4}[ \-]\d{4}|\d{14})(?![\d\w])"),
    "abha_addr": re.compile(r"(?<![\w.])[A-Za-z0-9._]{3,32}@(?:abdm|sbx)(?![\w.])", F),
    "email": re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}(?![\w])"),
    "upi": re.compile(
        r"(?<![\w.])[A-Za-z0-9._-]{2,64}@(?:okaxis|okhdfcbank|oksbi|okicici|ybl|paytm|upi|apl|ibl|"
        r"axl|sbi|icici|hdfcbank|axisbank|kotak|barodampay|aubank|freecharge|jupiteraxis|fbl|yapl|"
        r"rapl|pthdfc|ptyes|ptaxis|ptsbi|waicici|wahdfcbank|wasbi|waaxis|indus|idfcbank|pnb|cnrb|"
        r"boi|unionbank|kbl|federal|rbl|yesbank|airtel|jio|postbank|axisb|dbs|hsbc|citi|scb|"
        r"idbi|ikwik|timecosmos|naviaxis|superyes)(?![\w.])", F),
    "ifsc": re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])"),
    "mobile": re.compile(r"(?<![\d\w+/#])(\+?91[ \-]?|0)?([6-9]\d{4}[ \-]?\d{5})(?![\d\w/]|\.\d)"),
    "card": re.compile(r"(?<![\d\w])([2-6]\d{3}(?:[ \-]?\d{4}){2}[ \-]?\d{4}(?:\d{3})?|3[47]\d{2}[ \-]?\d{6}[ \-]?\d{5})(?![\d\w])"),
    "account_num": re.compile(r"(?<![\d\w])\d{9,18}(?![\d\w])"),
    "vehicle": re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})[ \-]?(\d{1,2})[ \-]?([A-Z]{1,3})[ \-]?(\d{4})(?![A-Za-z0-9])"),
    "pin": re.compile(r"(?<![\d\w])[1-8]\d{2} ?\d{3}(?![\d\w])"),
}

DATE = (
    r"(?:\d{1,2}[/\-. ]\d{1,2}[/\-. ](?:19|20)?\d{2}|(?:19|20)\d{2}[/\-.]\d{1,2}[/\-.]\d{1,2}|"
    r"\d{1,2}(?:st|nd|rd|th)?[ \-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?[ \-](?:19|20)\d{2}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2},? (?:19|20)\d{2})"
)

SEP = r"\s*(?:[:\-–=]|no\.?|number|#)?\s*[:\-–=]?\s*"

LABELLED = [
    # (pii_type, label regex, value regex, confidence)
    ("Date of birth",
     r"(?:d\.?o\.?b\.?|date of birth|birth ?date|born on|जन्म ?तिथि|जन्मतिथि|जन्म दिनांक|जन्म की तारीख)",
     DATE, HIGH),
    ("Age", r"(?<![a-z])(?:age|aged|उम्र|आयु)(?![a-z])", r"\d{1,3}(?:\s*(?:years?|yrs?|y|वर्ष|साल))?", MEDIUM),
    ("Gender", r"(?<![a-z])(?:gender|sex|लिंग)(?![a-z])",
     r"(?:male|female|transgender|other|m|f|पुरुष|महिला|स्त्री|ट्रांसजेंडर)(?![a-z])", LOW),
    ("Religion", r"(?<![a-z])(?:religion|धर्म)(?![a-z])", rf"[A-Za-z{DEV}]{{3,20}}", MEDIUM),
    ("Caste", r"(?:caste|social category|sub-?caste|जाति|उपजाति|वर्ग)",
     rf"[A-Za-z{DEV}/]{{2,20}}", MEDIUM),
    ("Marital status", r"(?:marital status|वैवाहिक स्थिति)",
     rf"[A-Za-z{DEV}]{{3,15}}", LOW),
    ("Address", r"(?<![a-z])(?:address|addr|residence|residential address|permanent address|पता|निवास|स्थायी पता)(?![a-z])",
     rf"[A-Za-z0-9{DEV}][^\n|\t]{{8,120}}", HIGH),
    ("Salary", r"(?<![a-z])(?:salary|ctc|gross pay|net pay|basic pay|take home|वेतन|मानदेय)(?![a-z])",
     r"(?:rs\.?|inr|₹)?\s*\d[\d,]{2,}(?:\.\d+)?(?:\s*(?:lpa|lakhs?|pm|p\.a\.))?", MEDIUM),
    ("Employee ID", r"(?:employee (?:id|code|no)|emp\.? ?(?:id|code|no)|staff id|कर्मचारी (?:क्रमांक|आईडी))",
     r"[A-Z0-9][A-Z0-9/\-]{2,20}", MEDIUM),
    ("UAN / PF", r"(?<![a-z])(?:uan|pf (?:no|number|a/c|account)|epf (?:no|number)|provident fund)",
     r"[A-Z0-9/]{6,26}", HIGH),
    ("ESIC", r"(?:esic?|ip number|insurance number)(?![a-z])", r"\d{10,17}", MEDIUM),
    ("Ration card", r"(?:ration ?card|राशन ?कार्ड|nfsa)", r"[A-Z0-9/\-]{6,20}", HIGH),
    ("Health ID", r"(?:uhid|nikshay(?: id)?|ni-?kshay|rch(?: id)?|mcts(?: id)?|patient (?:id|no)|mrd no|ipd no|opd no|beneficiary (?:id|no)|लाभार्थी (?:आईडी|क्रमांक))",
     r"[A-Z0-9][A-Z0-9/\-]{3,25}", HIGH),
    ("Passport", r"(?:passport)", r"[A-Z][0-9]{7}", HIGH),
]
LABELLED_RX = [
    (t, re.compile(rf"(?<![A-Za-z])(?P<label>{lab})(?![A-Za-z]){SEP}(?P<val>{val})", F), conf)
    for t, lab, val, conf in LABELLED
]

NAME_LABEL = (
    r"(?:full name|candidate'?s? name|patient'?s? name|beneficiary'?s? name|applicant'?s? name|"
    r"employee'?s? name|student'?s? name|member'?s? name|customer'?s? name|"
    r"father'?s? name|mother'?s? name|husband'?s? name|wife'?s? name|guardian'?s? name|spouse'?s? name|"
    r"nominee(?:'s)? name|name of (?:the )?(?:applicant|beneficiary|patient|employee|father|mother|husband|guardian|student)|"
    r"(?<![A-Za-z_\-.&$])name|s/o|d/o|w/o|c/o|पिता का नाम|माता का नाम|पति का नाम|पत्नी का नाम|अभिभावक का नाम|लाभार्थी का नाम|नाम|पुत्र|पुत्री|पत्नी)"
)
NAME_VAL = (
    rf"(?:[A-Z][A-Za-z.']{{1,25}}(?![/A-Za-z])(?:[ ][A-Z][A-Za-z.']{{0,25}}(?![/A-Za-z])){{0,3}}|[{DEV}]{{2,20}}(?:[ ][{DEV}]{{2,20}}){{0,3}})"
)
NAME_LABEL_RX = re.compile(rf"(?P<label>(?i:{NAME_LABEL}))(?![A-Za-z_])(?P<sep>[ \t]*[:\-–=]?[ \t]*)(?P<val>{NAME_VAL})")
# The value part must keep its own case rules, so re-check case after a match.
NAME_NOT_BEFORE = (
    "district", "block", "village", "company", "organisation", "organization", "org",
    "project", "file", "school", "facility", "hospital", "bank", "branch", "state",
    "scheme", "product", "item", "course", "program", "programme", "field", "column",
    "sheet", "table", "team", "host", "server", "domain", "display", "user", "brand",
    "device", "app", "document", "folder", "event", "place", "city", "town", "tehsil",
    "taluka", "gram", "panchayat", "ward", "centre", "center", "phc", "chc", "sc", "awc",
    "anganwadi", "department", "dept", "division", "unit", "vendor", "supplier",
    "जिला", "ब्लॉक", "गांव", "ग्राम", "विद्यालय", "संस्था", "योजना", "केंद्र",
)
NAME_STOP = {
    "the", "of", "and", "is", "not", "na", "n/a", "nil", "none", "unknown", "test",
    "name", "required", "optional", "field", "here", "your", "enter", "please",
    "date", "address", "mobile", "age", "gender", "sex", "dob", "no",
    "a", "an", "at", "as", "be", "by", "if", "in", "is", "it", "on", "or", "to", "for", "from",
    "this", "that", "these", "with", "must", "should", "will", "can", "may", "string", "text",
    "value", "type", "null", "true", "false", "optional", "default", "example", "e.g", "see",
    "use", "used", "list", "new", "all", "any", "each", "one", "same", "first", "last", "full",
    "short", "long", "file", "path", "key", "id", "set", "get", "returns", "return", "specifies",
    "description", "label", "title", "number", "code", "status", "yes", "xxx", "abc",
    "only", "surely", "you", "lanka", "ganesh", "ram", "hari", "om",
}

HONORIFIC_RX = re.compile(
    rf"(?<![A-Za-z])(?:Mr|Mrs|Ms|Miss|Shri|Shree|Sri|Smt|Kumari|Km|Late|Sushri)\.?\s+"
    rf"(?P<val>[A-Z][a-z']{{1,25}}(?:[ ]+[A-Z][a-z.']{{0,25}}){{0,3}})"
)
HONORIFIC_HI_RX = re.compile(
    rf"(?<![{DEV}])(?:श्रीमती|सुश्री|कुमारी|श्री|स्व\.|स्वर्गीय|डॉ\.?)(?:\.|[ ]+)[ ]*(?P<val>[{DEV}]{{2,20}}(?:[ ]+[{DEV}]{{2,20}}){{0,2}})"
)
HI_NOT_NAME = {"मान", "मती", "गणेश"}  # tiny guard; श्री गणेश etc.
HI_STOP = {
    "का", "की", "के", "को", "है", "हैं", "था", "थी", "ने", "से", "में", "पर", "और", "एवं", "व",
    "पिता", "माता", "पति", "पत्नी", "पुत्र", "पुत्री", "पता", "निवासी", "उम्र", "आयु", "जिला",
    "ग्राम", "गांव", "मोबाइल", "फोन", "आधार", "जन्म", "लिंग", "गर्भवती", "मरीज", "रोगी",
    "वर्ष", "साल", "नाम", "दिनांक", "तिथि", "ब्लॉक", "तहसील", "पोस्ट", "थाना", "जाति", "धर्म",
}


def trim_name(val: str) -> str:
    """Cut a captured name at the first non-name word (Hindi) and cap to 4 words."""
    words = val.split()
    kept = []
    for w in words:
        if w in HI_STOP or w.lower() in NAME_STOP:
            break
        kept.append(w)
    return " ".join(kept[:4])

# --------------------------------------------------------------------------
# Script / language detection
# --------------------------------------------------------------------------

SCRIPTS = [
    ("Hindi/Devanagari", 0x0900, 0x097F),
    ("Bengali/Assamese", 0x0980, 0x09FF),
    ("Punjabi (Gurmukhi)", 0x0A00, 0x0A7F),
    ("Gujarati", 0x0A80, 0x0AFF),
    ("Odia", 0x0B00, 0x0B7F),
    ("Tamil", 0x0B80, 0x0BFF),
    ("Telugu", 0x0C00, 0x0C7F),
    ("Kannada", 0x0C80, 0x0CFF),
    ("Malayalam", 0x0D00, 0x0D7F),
    ("Urdu/Arabic", 0x0600, 0x06FF),
]
SUPPORTED_SCRIPTS = {"Hindi/Devanagari"}


def script_counts(text: str) -> dict:
    counts: dict = {}
    latin = 0
    for ch in text:
        o = ord(ch)
        if o < 0x80:
            if ch.isalpha():
                latin += 1
            continue
        for name, lo, hi in SCRIPTS:
            if lo <= o <= hi:
                counts[name] = counts.get(name, 0) + 1
                break
    if latin:
        counts["English/Latin"] = latin
    return counts


# --------------------------------------------------------------------------
# Main detection
# --------------------------------------------------------------------------

def _add(out, t, conf, s, e, val, **extra):
    out.append(Match(t, CATEGORIES.get(t, "Other"), conf, s, e, val, extra=extra))


def detect(text: str) -> list[Match]:
    """Return non-overlapping PII matches in *text*."""
    if not text or len(text) < 3:
        return []
    t = normalise(text)
    low = t.lower()
    out: list[Match] = []

    # --- Aadhaar (Verhoeff) ---
    for m in RX["aadhaar"].finditer(t):
        num = m.group(1) + m.group(3) + m.group(4)
        if not verhoeff_valid(num):
            continue
        ctx = _ctx(low, m.start(), m.end())
        if _has(NEG_CONTEXT, ctx) and not _has(AADHAAR_CTX, ctx):
            continue
        conf = HIGH if (m.group(2) or _has(AADHAAR_CTX, ctx)) else MEDIUM
        _add(out, "Aadhaar", conf, m.start(), m.end(), m.group(0))

    # --- Aadhaar VID (16 digits, context only) ---
    for m in RX["vid"].finditer(t):
        ctx = _ctx(low, m.start(), m.end())
        if "vid" in ctx or "virtual id" in ctx or "वीआईडी" in ctx:
            _add(out, "Aadhaar VID", HIGH, m.start(), m.end(), m.group(0))

    # --- Card numbers (Luhn) ---
    for m in RX["card"].finditer(t):
        num = digits(m.group(0))
        if len(num) in (15, 16, 19) and luhn_valid(num) and len(set(num)) > 1:
            ctx = _ctx(low, m.start(), m.end())
            conf = HIGH if (_has(CARD_CTX, ctx) or re.search(r"[ \-]", m.group(0))) else MEDIUM
            _add(out, "Card number", conf, m.start(), m.end(), m.group(0))

    # --- ABHA number (14 digits, starts 91 or labelled) ---
    for m in RX["abha_num"].finditer(t):
        num = digits(m.group(0))
        ctx = _ctx(low, m.start(), m.end())
        if _has(ABHA_CTX, ctx) or (num.startswith("91") and "-" in m.group(0)):
            _add(out, "ABHA number", HIGH, m.start(), m.end(), m.group(0))
    for m in RX["abha_addr"].finditer(t):
        _add(out, "ABHA address", HIGH, m.start(), m.end(), m.group(0))

    # --- GSTIN / PAN / IFSC / EPIC / passport / DL ---
    for m in RX["gstin"].finditer(t):
        if gstin_valid(m.group(0)):
            _add(out, "GSTIN", MEDIUM, m.start(), m.end(), m.group(0))
    for m in RX["pan"].finditer(t):
        _add(out, "PAN", HIGH, m.start(), m.end(), m.group(0))
    for m in RX["ifsc"].finditer(t):
        _add(out, "IFSC", MEDIUM, m.start(), m.end(), m.group(0))
    for m in RX["epic"].finditer(t):
        ctx = _ctx(low, m.start(), m.end())
        if _has(NEG_CONTEXT, ctx) and not _has(VOTER_CTX, ctx):
            continue
        _add(out, "Voter ID", HIGH if _has(VOTER_CTX, ctx) else MEDIUM, m.start(), m.end(), m.group(0))
    for m in RX["passport"].finditer(t):
        if _has(PASSPORT_CTX, _ctx(low, m.start(), m.end(), 60)):
            _add(out, "Passport", HIGH, m.start(), m.end(), m.group(0))
    for m in RX["dl"].finditer(t):
        if m.group(1) in STATE_CODES:
            ctx = _ctx(low, m.start(), m.end())
            _add(out, "Driving licence", HIGH if _has(DL_CTX, ctx) else MEDIUM, m.start(), m.end(), m.group(0))

    # --- Email / UPI ---
    for m in RX["upi"].finditer(t):
        _add(out, "UPI ID", HIGH, m.start(), m.end(), m.group(0))
    for m in RX["email"].finditer(t):
        _add(out, "Email", HIGH, m.start(), m.end(), m.group(0))

    # --- Mobile ---
    for m in RX["mobile"].finditer(t):
        num = digits(m.group(2))
        if len(set(num)) <= 2:  # 9999999999 etc.
            continue
        ctx = _ctx(low, m.start(), m.end())
        has_ctx = _has(MOBILE_CTX, ctx)
        if _has(NEG_CONTEXT, ctx) and not has_ctx:
            continue
        if _has(ACCOUNT_CTX, ctx) and not has_ctx:
            continue
        conf = HIGH if (m.group(1) or has_ctx) else MEDIUM
        _add(out, "Mobile", conf, m.start(), m.end(), m.group(0))

    # --- Bank account (needs label or IFSC in the same text) ---
    has_ifsc = bool(RX["ifsc"].search(t)) or "ifsc" in low
    for m in RX["account_num"].finditer(t):
        ctx = _ctx(low, m.start(), m.end(), 45, 5)
        if _has(ACCOUNT_CTX, ctx) or (has_ifsc and len(t) < 400):
            _add(out, "Bank account", HIGH if _has(ACCOUNT_CTX, ctx) else MEDIUM, m.start(), m.end(), m.group(0))

    # --- PIN code (label only) ---
    for m in RX["pin"].finditer(t):
        if _has(PIN_CTX, _ctx(low, m.start(), m.end(), 15, 0)):
            _add(out, "PIN code", MEDIUM, m.start(), m.end(), m.group(0))

    # --- Vehicle number (strict state code) ---
    for m in RX["vehicle"].finditer(t):
        if m.group(1) in STATE_CODES and m.group(4) != "0000":
            _add(out, "Vehicle number", LOW, m.start(), m.end(), m.group(0))

    # --- Labelled fields ---
    for ptype, rx, conf in LABELLED_RX:
        for m in rx.finditer(t):
            val = m.group("val").strip()
            if len(val) < 1:
                continue
            if ptype == "Address":
                prev = low[max(0, m.start() - 12):m.start()]
                if re.search(r"(e-?mail|ip|mac|web|url|server|memory|base|return|bit|host|wallet)[ _\-]*$", prev):
                    continue
                if not re.search(rf"[\d,{DEV}]", val):
                    continue
            _add(out, ptype, conf, m.start("val"), m.start("val") + len(val), val)

    # --- Names: labels ---
    for m in NAME_LABEL_RX.finditer(t):
        label = m.group("label").lower()
        before = low[max(0, m.start() - 25):m.start()].strip()
        prev_word = re.split(r"[\s/_:|,;()]+", before)[-1] if before else ""
        if label in ("name", "नाम") and (prev_word in NAME_NOT_BEFORE or any(before.endswith(w) for w in NAME_NOT_BEFORE)):
            continue
        raw_label = m.group("label")
        if raw_label.isascii() and raw_label[:1].islower() and not re.search(r"[:\-–=\t]", m.group("sep")):
            continue  # prose like "the name Vim"
        val = trim_name(m.group("val").strip())
        if label in ("पुत्र", "पुत्री", "पत्नी") and not re.match(rf"[{DEV}]", val):
            continue
        # Latin value must start with a capital letter (case-insensitive regex can't enforce it)
        if val and val[0].isascii() and not val[0].isupper():
            continue
        first = val.split()[0].lower().strip(".") if val.split() else ""
        if not val or first in NAME_STOP or len(val) < 2:
            continue
        _add(out, "Name", HIGH, m.start("val"), m.start("val") + len(val), val)
    for rx in (HONORIFIC_RX, HONORIFIC_HI_RX):
        for m in rx.finditer(t):
            val = trim_name(m.group("val").strip())
            if not val or val in HI_NOT_NAME or val.split()[0] in HI_NOT_NAME:
                continue
            _add(out, "Name", MEDIUM, m.start("val"), m.start("val") + len(val), val)

    out = _resolve_overlaps(out)

    # --- Health linkage: health term near an identifier on the same line ---
    if out and _has(HEALTH_TERMS, low):
        ids = [x for x in out if x.category in ("Government ID", "Contact", "Health", "Personal")]
        if ids:
            for line_m in re.finditer(r"[^\n]+", low):
                line = line_m.group(0)
                if _has(HEALTH_TERMS, f" {line} ") and any(line_m.start() <= x.start < line_m.end() for x in ids):
                    term = next(h for h in HEALTH_TERMS if h in f" {line} ")
                    tm = re.search(rf"(?<![a-z]){re.escape(term)}", line)
                    if tm is None or (len(term) <= 3 and not re.search(rf"(?<![a-z]){re.escape(term)}(?![a-z])", line)):
                        continue
                    pos = line_m.start() + tm.start()
                    _add(out, "Health data", HIGH, pos, pos + len(term), term)
    return out


def _resolve_overlaps(ms: list[Match]) -> list[Match]:
    ms.sort(key=lambda m: (-PRIORITY.get(m.pii_type, 0), m.start))
    kept: list[Match] = []
    for m in ms:
        if any(m.start < k.end and k.start < m.end for k in kept):
            continue
        kept.append(m)
    kept.sort(key=lambda m: m.start)
    return kept


# --------------------------------------------------------------------------
# Column-header inference (spreadsheets, CSV, databases)
# --------------------------------------------------------------------------

HEADER_RULES = [
    ("Aadhaar", r"aadha+r|adhar|\buid\b|uidai|आधार"),
    ("ABHA number", r"\babha\b|health ?id|आभा"),
    ("PAN", r"\bpan\b|pan ?(?:no|number|card)"),
    ("Voter ID", r"voter|\bepic\b|मतदाता"),
    ("Passport", r"passport"),
    ("Driving licence", r"driving|\bdl ?no"),
    ("Ration card", r"ration"),
    ("Health ID", r"uhid|nikshay|\brch\b|mcts|patient ?(?:id|no)|beneficiary ?(?:id|no)"),
    ("Health data", r"diagnos|disease|illness|condition|\bhiv\b|\btb\b|pregnan|disabilit|रोग|बीमारी|निदान"),
    ("Mobile", r"mobile|\bmob\b|phone|contact ?(?:no|number)|whatsapp|मोबाइल|फोन|संपर्क"),
    ("Email", r"e-?mail|ईमेल"),
    ("Date of birth", r"\bdob\b|d\.o\.b|birth|जन्म"),
    ("Address", r"address|\baddr\b|पता|निवास"),
    ("PIN code", r"pin ?code|\bpin\b|postal|पिन"),
    ("Bank account", r"account ?(?:no|number)|\ba/?c\b|acct|bank ?account|खाता"),
    ("IFSC", r"ifsc"),
    ("UPI ID", r"\bupi\b"),
    ("UAN / PF", r"\buan\b|\bpf\b|\bepf\b"),
    ("ESIC", r"esic"),
    ("Salary", r"salary|\bctc\b|gross|net pay|वेतन|मानदेय"),
    ("Employee ID", r"emp(?:loyee)? ?(?:id|code|no)|staff ?id"),
    ("Age", r"\bage\b|उम्र|आयु"),
    ("Gender", r"gender|\bsex\b|लिंग"),
    ("Religion", r"religion|धर्म"),
    ("Caste", r"caste|social category|जाति"),
    ("Marital status", r"marital|वैवाहिक"),
    ("Name", r"name|नाम|\bs/o\b|\bd/o\b|\bw/o\b"),
]
HEADER_RULES_RX = [(t, re.compile(p, F)) for t, p in HEADER_RULES]
HEADER_NOT_NAME = re.compile(
    r"district|block|village|company|organi[sz]ation|\borg\b|project|file|school|facility|hospital|"
    r"bank|branch|state|scheme|product|item|course|program|field|sheet|table|team|host|server|"
    r"domain|user ?name|brand|device|document|folder|event|place|city|town|tehsil|taluka|gram|"
    r"panchayat|ward|cent(?:re|er)|\bphc\b|\bchc\b|\bawc\b|anganwadi|department|dept|division|unit|"
    r"vendor|supplier|month|indicator|activity|जिला|ब्लॉक|गांव|ग्राम|विद्यालय|संस्था|योजना|केंद्र", F)


def classify_header(header: str) -> str | None:
    h = (header or "").strip()
    if not h or len(h) > 60:
        return None
    for ptype, rx in HEADER_RULES_RX:
        if rx.search(h):
            if ptype == "Name" and HEADER_NOT_NAME.search(h):
                return None
            if ptype == "Bank account" and re.search(r"name|branch", h, F):
                return None
            return ptype
    return None


def looks_like_header_row(cells: list) -> bool:
    vals = [str(c).strip() for c in cells if c is not None and str(c).strip()]
    if len(vals) < 2:
        return False
    texty = sum(1 for v in vals if not re.fullmatch(r"[\d\s.,:/\-]+", v) and len(v) <= 60)
    return texty / len(vals) >= 0.7 and any(classify_header(v) for v in vals)
