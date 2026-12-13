"""Rule-based PII detectors for Indian personal data (English + Hindi).

All detection is local: regular expressions, checksums (Verhoeff, Luhn,
GSTIN) and context words. No values leave the machine.
"""
from __future__ import annotations

import re

from . import vocab
from dataclasses import dataclass, field

from .names import FIRST_NAMES, FIRST_NAMES_HI, PLACE_WORDS, SURNAMES, SURNAMES_HI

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
    "Child (under 18)": "Children",
    "Possible Aadhaar": "Government ID",
    "GSTIN": "Business",
    "IP address": "Online identifier",
    "MAC address": "Online identifier",
    "IMEI": "Online identifier",
    "Device ID": "Online identifier",
    "User ID": "Online identifier",
    "Photo (face)": "Photo / biometric",
    "Signature": "Photo / biometric",
    "Biometric": "Photo / biometric",
    "Location (GPS in photo)": "Location",
    "Other language": "Language",
}

PRIORITY = {  # higher wins when two matches overlap
    "Aadhaar": 100, "ABHA number": 95, "Card number": 90, "Aadhaar VID": 88,
    "GSTIN": 85, "PAN": 80, "IFSC": 80, "Driving licence": 75, "Passport": 74,
    "Voter ID": 70, "Email": 70, "ABHA address": 72, "UPI ID": 71,
    "Bank account": 65, "UAN / PF": 64, "ESIC": 63, "Health ID": 62,
    "Ration card": 61, "Employee ID": 60, "Mobile": 55, "Date of birth": 50,
    "Name": 45, "Address": 40, "Child (under 18)": 10, "IMEI": 87, "MAC address": 60,
    "IP address": 58, "Device ID": 57, "User ID": 33, "Vehicle number": 35, "Salary": 34,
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


_HAS_RX: dict = {}


def _has(words, ctx: str) -> bool:
    """True if any context word starts a word in *ctx* ("sku" must not match "Kisku")."""
    rx = _HAS_RX.get(id(words))
    if rx is None or rx[0] is not words:
        pat = "|".join(re.escape(w) if not w[:1].isalnum() else rf"(?<![a-z0-9{DEV}]){re.escape(w)}"
                       for w in words)
        rx = _HAS_RX[id(words)] = (words, re.compile(pat))
    return bool(rx[1].search(ctx))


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
    "malaria", "dengue", "covid", "anaemia", "anemia", "sickle cell", "thalassemia",
    "epilepsy", "stroke", "hepatitis", "kidney disease", "heart disease", "asthma", "patient", "disease", "treatment", "mental health",
    "टीबी", "क्षय", "रोग", "बीमारी", "मरीज", "रोगी", "गर्भवती", "प्रसव", "विकलांग",
    "दिव्यांग", "उपचार", "निदान",
) + vocab.ALL_HEALTH + vocab.SHORT_TERMS
# Whole-word for short Latin terms ("bp" not in "bpl", "tb" not in "tbd"); word-start for the rest
HEALTH_RX = re.compile("|".join(
    rf"(?<![a-z0-9\u0900-\u097F]){re.escape(h)}" + (r"(?![a-z0-9])" if h.isascii() and len(h) <= 4 else "")
    for h in sorted(set(HEALTH_TERMS), key=len, reverse=True)))
_HAMLET = "|".join(re.escape(h) for h in sorted(vocab.HAMLET_TERMS, key=len, reverse=True))
PLACE_WORD = r"(?:[A-Z][a-z]{2,}|[\u0900-\u097F]{2,})"
HAMLET_RX = re.compile(rf"({PLACE_WORD}(?:[ \-]{PLACE_WORD})?)[ \-]?(?<![A-Za-z])(?:{_HAMLET})(?![A-Za-z\u0900-\u097F])", re.I)
PLACE_LABEL_RX = re.compile(
    rf"(?<![A-Za-z\u0900-\u097F])(?:{'|'.join(vocab.PLACE_LABELS)})(?![A-Za-z\u0900-\u097F])[ \t]*[:\-–.]?[ \t]*"
    rf"({PLACE_WORD}(?:[ ]{PLACE_WORD}){{0,2}})", re.I)

# --------------------------------------------------------------------------
# Regexes
# --------------------------------------------------------------------------

F = re.IGNORECASE
DEV = r"ऀ-ॿ"

RX = {
    "aadhaar": re.compile(r"(?<![\d\w])(?<!\d\.)([2-9]\d{3})([ \-]?)(\d{4})\2(\d{4})(?![\d\w])(?!\.\d)"),
    "vid": re.compile(r"(?<![\d\w])(?<!\d\.)(\d{4}[ \-]?\d{4}[ \-]?\d{4}[ \-]?\d{4})(?![\d\w])(?!\.\d)"),
    "pan": re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHLJPTE][A-Z]\d{4}[A-Z](?![A-Za-z0-9])"),
    "gstin": re.compile(r"(?<![A-Za-z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Za-z0-9])"),
    "epic": re.compile(r"(?<![A-Za-z0-9])[A-Z]{3}\d{7}(?![A-Za-z0-9])"),
    "passport": re.compile(r"(?<![A-Za-z0-9])[A-PR-WY][1-9]\d ?\d{4}[1-9](?![A-Za-z0-9])"),
    "dl": re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})[ \-]?(\d{2})[ \-]?((?:19|20)\d{2})[ \-]?(\d{7})(?![A-Za-z0-9])"),
    "abha_num": re.compile(r"(?<![\d\w])(?<!\d\.)(\d{2}[ \-]\d{4}[ \-]\d{4}[ \-]\d{4}|\d{14})(?![\d\w])(?!\.\d)"),
    "abha_addr": re.compile(r"(?<![\w.])[A-Za-z0-9._]{3,32}@(?:abdm|sbx)(?![\w.])", F),
    "email": re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}(?![\w])"),
    "upi": re.compile(
        r"(?<![\w.])[A-Za-z0-9._-]{2,64}@(?:okaxis|okhdfcbank|oksbi|okicici|ybl|paytm|upi|apl|ibl|"
        r"axl|sbi|icici|hdfcbank|axisbank|kotak|barodampay|aubank|freecharge|jupiteraxis|fbl|yapl|"
        r"rapl|pthdfc|ptyes|ptaxis|ptsbi|waicici|wahdfcbank|wasbi|waaxis|indus|idfcbank|pnb|cnrb|"
        r"boi|unionbank|kbl|federal|rbl|yesbank|airtel|jio|postbank|axisb|dbs|hsbc|citi|scb|"
        r"idbi|ikwik|timecosmos|naviaxis|superyes)(?!\w|\.\w)", F),
    "ifsc": re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])"),
    "mobile": re.compile(r"(?<![\d\w+/#])(\+?91[ \-]?|0)?([6-9]\d{4}[ \-]?\d{5})(?![\d\w/]|\.\d)"),
    "card": re.compile(r"(?<![\d\w])(?<!\d\.)([2-6]\d{3}(?:[ \-]?\d{4}){2}[ \-]?\d{4}(?:\d{3})?|3[47]\d{2}[ \-]?\d{6}[ \-]?\d{5})(?![\d\w])(?!\.\d)"),
    "account_num": re.compile(r"(?<![\d\w])(?<!\d\.)\d{9,18}(?![\d\w])(?!\.\d)"),
    "vehicle": re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})[ \-]?(\d{1,2})[ \-]?([A-Z]{1,3})[ \-]?(\d{4})(?![A-Za-z0-9])"),
    "ipv4": re.compile(r"(?<![\d.\w])((?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3})(?![\d.]|\w)"),
    "ipv6": re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(?![\w:])|(?<![\w:])(?:[0-9a-fA-F]{1,4}:){1,6}:(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}(?![\w:])"),
    "mac": re.compile(r"(?<![\w:-])(?:[0-9A-Fa-f]{2}([:-]))(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}(?![\w:-])"),
    "imei": re.compile(r"(?<![\d\w])(?<!\d\.)\d{15}(?![\d\w])(?!\.\d)"),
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
    ("Ration card", r"(?:ration ?card|राशन ?कार्ड|nfsa)", r"(?=[A-Z0-9/\-]*\d[A-Z0-9/\-]*\d)[A-Z0-9/\-]{6,20}", HIGH),
    ("Health ID", r"(?:uhid|nikshay(?: id)?|ni-?kshay|rch(?: id)?|mcts(?: id)?|patient (?:id|no)|mrd no|ipd no|opd no|beneficiary (?:id|no)|लाभार्थी (?:आईडी|क्रमांक))",
     r"[A-Z0-9][A-Z0-9/\-]{3,25}", HIGH),
    ("Passport", r"(?:passport)", r"[A-Z][0-9]{7}", HIGH),
    ("Device ID", r"(?:device ?id|android ?id|udid|advertising ?id|gaid|idfa|serial ?(?:no|number) of (?:the )?(?:device|phone|laptop))",
     r"[A-Za-z0-9][A-Za-z0-9\-:]{7,63}", MEDIUM),
    ("User ID", r"(?:user ?id|user ?name|username|login ?id|login ?name)", r"[A-Za-z0-9._@\-]{3,64}", LOW),
]
LABELLED_RX = [
    (t, re.compile(rf"(?<![A-Za-z{DEV}])(?P<label>{lab})(?![A-Za-z{DEV}]){SEP}(?P<val>{val})", F), conf)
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
NAME_LABEL_RX = re.compile(rf"(?<![{DEV}])(?P<label>(?i:{NAME_LABEL}))(?![A-Za-z_{DEV}])(?P<sep>[ \t]*[:\-–=]?[ \t]*)(?P<val>{NAME_VAL})")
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
NAME_OK_BEFORE = {
    "your", "my", "his", "her", "their", "full", "first", "last", "middle", "given", "family", "sur",
    "candidate", "patient", "beneficiary", "applicant", "employee", "emp", "staff", "student", "member",
    "customer", "client", "father", "mother", "husband", "wife", "spouse", "guardian", "parent", "child",
    "nominee", "person", "contact", "participant", "respondent", "owner", "asha", "anm", "aww", "worker",
    "volunteer", "fellow", "trainee", "teacher", "doctor", "nurse", "farmer", "woman", "girl", "boy",
    "baby", "recipient", "borrower", "donor", "sender", "receiver", "caller", "visitor", "resident",
    "tenant", "guest", "hof", "s", "and", "with", "the", "a", "no", "sr", "sl",
}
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


ASHWIN_RX = re.compile(r"(?<![A-Za-z0-9])[AF]1\d{7}(?![A-Za-z0-9])")  # Bihar ASHWIN / facilitator IDs
ROLE_NAME_RX = re.compile(r"\b(?:CHO|ANM|ASHA|AWW|MPW|CHW|Sahiya|Didi)\s*(?:ji\s+)?[-:,]?\s*([A-Z][a-z]{2,})(?:\s+([A-Z][a-z]{2,}))?")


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
# Unlabelled names (name lists)
# --------------------------------------------------------------------------

_CAP_SEQ = re.compile(r"(?<![A-Za-z])(?:[A-Z][a-z]+|[A-Z]{2,})(?:[ ]+(?:[A-Z][a-z]+|[A-Z]{2,})){1,3}(?![A-Za-z])")
_DEV_SEQ = re.compile(rf"(?<![{DEV}])[{DEV}]{{2,}}(?:[ ]+[{DEV}]{{2,}}){{1,3}}(?![{DEV}])")
_NEXT_WORD = re.compile(r"\s*([^\s,.;:()]+)")


def _name_span(tokens: list, first: set, sur: set, lower: bool) -> int:
    """Length of the longest name starting at tokens[0] (0 if none)."""
    key = (lambda w: w.lower()) if lower else (lambda w: w)
    if key(tokens[0]) not in first:
        return 0
    best = 0
    for n in range(2, min(4, len(tokens)) + 1):
        mid = tokens[1:n - 1]
        if key(tokens[n - 1]) in sur and all(key(w) in first or key(w) in sur for w in mid):
            best = n
    return best


def find_unlabelled_names(t: str):
    """Yield (start, end, value) for First + Surname pairs from the name lists."""
    for rx, first, sur, lower in ((_CAP_SEQ, FIRST_NAMES, SURNAMES, True),
                                   (_DEV_SEQ, FIRST_NAMES_HI, SURNAMES_HI, False)):
        for m in rx.finditer(t):
            words = [(w.start(), w.group()) for w in re.finditer(r"\S+", m.group())]
            i = 0
            while i < len(words) - 1:
                n = _name_span([w for _, w in words[i:]], first, sur, lower)
                if not n:
                    i += 1
                    continue
                start = m.start() + words[i][0]
                end = m.start() + words[i + n - 1][0] + len(words[i + n - 1][1])
                nxt = _NEXT_WORD.match(t, end)
                if not (nxt and nxt.group(1).lower() in PLACE_WORDS):
                    yield start, end, t[start:end]
                i += n


def is_minor(ptype: str, value: str) -> bool:
    """True when an age or a date of birth means the person is under 18 today."""
    import datetime as _dt
    v = normalise(str(value))
    if ptype == "Age" and _DATEISH.search(v):
        ptype = "Date of birth"
    if ptype == "Age":
        m = re.match(r"\s*(\d{1,3})(?:\.\d+)?\s*(month|mon|m\b|महीने|माह)?", v, F)
        if not m:
            return False
        n = int(m.group(1))
        return 0 <= (n / 12 if m.group(2) else n) < 18
    if ptype == "Date of birth":
        years = re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", v)
        if not years:
            m = re.search(r"\d{1,2}[/\-. ]\d{1,2}[/\-. ](\d{2})$", v.strip())
            if not m:
                return False
            yy = int(m.group(1))
            years = [str(2000 + yy if yy <= _dt.date.today().year % 100 else 1900 + yy)]
        y = int(years[0])
        return _dt.date.today().year - y < 18 and y <= _dt.date.today().year
    return False


def mobile_ok(value: str) -> bool:
    """A cell in a mobile column that really is an Indian mobile number (10 digits, optional 0/91)."""
    d = re.sub(r"\D", "", normalise(str(value)))
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return len(d) == 10 and d[0] in "6789" and len(set(d)) > 2


def implausible_age_date(value: str) -> bool:
    """A date in an Age column giving an age under 10 (e.g. an LMP or registration date)."""
    import datetime as _dt
    v = normalise(str(value))
    if not _DATEISH.search(v):
        return False
    years = re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", v)
    return bool(years) and _dt.date.today().year - int(years[0]) < 10


def possible_aadhaar(value: str) -> bool:
    d = re.sub(r"\D", "", str(value))
    return len(d) == 12 and d[0] in "23456789" and verhoeff_valid(d) and len(str(value).strip()) <= 14


def known_name_token(value: str) -> bool:
    return any(w.lower() in FIRST_NAMES or w.lower() in SURNAMES or w in FIRST_NAMES_HI or w in SURNAMES_HI
               for w in str(value).split())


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
    gst_spans = []
    for m in RX["gstin"].finditer(t):
        if gstin_valid(m.group(0)):
            gst_spans.append((m.start(), m.end()))
            _add(out, "GSTIN", MEDIUM, m.start(), m.end(), m.group(0))
    for m in RX["pan"].finditer(t):
        if any(a <= m.start() < b for a, b in gst_spans):
            continue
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
        pre = m.group(1) or ""
        if pre.strip() in ("91", "0") and pre == pre.strip() and not has_ctx:
            continue  # bare 91/0 glued to 10 digits: likely a reference number
        conf = HIGH if (pre or has_ctx) else MEDIUM
        _add(out, "Mobile", conf, m.start(), m.end(), m.group(0))

    # --- Bank account (needs label or IFSC in the same text) ---
    has_ifsc = bool(RX["ifsc"].search(t)) or "ifsc" in low
    for m in RX["account_num"].finditer(t):
        ctx = _ctx(low, m.start(), m.end(), 45, 5)
        if _has(ACCOUNT_CTX, ctx) or (has_ifsc and len(t) < 400):
            _add(out, "Bank account", HIGH if _has(ACCOUNT_CTX, ctx) else MEDIUM, m.start(), m.end(), m.group(0))

    # --- Online identifiers ---
    for m in RX["ipv4"].finditer(t):
        ip = m.group(1)
        first = int(ip.split(".")[0])
        if ip.startswith(("0.", "127.", "255.")) or first >= 224 or ip.endswith(".0") or ip.endswith(".255"):
            continue
        ctx = _ctx(low, m.start(), m.end(), 25, 5)
        if re.search(r"version|\bver\b|\bv$|v\.?\s*$|release|build|oid|snmp|python|java|node|chrome|firefox|windows|android|ios", ctx):
            continue
        private = ip.startswith(("10.", "192.168.")) or re.match(r"172\.(1[6-9]|2\d|3[01])\.", ip)
        _add(out, "IP address", LOW if private else MEDIUM, m.start(), m.end(), ip)
    for m in RX["ipv6"].finditer(t):
        v = m.group(0)
        if v.count(":") >= 3 and not re.fullmatch(r"[\d:]+", v) and not v.lower().startswith(("fe80", "::1")):
            _add(out, "IP address", LOW, m.start(), m.end(), v)
    for m in RX["mac"].finditer(t):
        if m.group(0).replace(m.group(1), "").strip("0").lower() not in ("", "ffffffffffff"):
            _add(out, "MAC address", MEDIUM, m.start(), m.end(), m.group(0))
    for m in RX["imei"].finditer(t):
        ctx = _ctx(low, m.start(), m.end(), 30, 5)
        if luhn_valid(m.group(0)) and ("imei" in ctx or "आईएमईआई" in ctx):
            _add(out, "IMEI", HIGH, m.start(), m.end(), m.group(0))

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
            if ptype == "Age" and re.match(r"\s*(?:years?|yrs?)?\s*(?:-|–|to|and)\s*\d", t[m.end("val"):m.end("val") + 12], F):
                continue  # "age 15-19 years": an age band in an indicator, not a person's age
            if ptype in ("User ID", "Device ID"):
                between = t[m.end("label"):m.start("val")]
                if not re.search(r"[:=]", between) or not re.search(r"[\d._@\-]", val):
                    continue
            if ptype == "Address":
                cut = re.search(rf"[\s,;]+(?:name|mobile|phone|ph|dob|age|aadhaar|email|pin|gender|"
                                rf"नाम|मोबाइल|फोन|आधार|उम्र|आयु|लिंग|पिन)\s*[:\-–=]", val, F)
                if cut:
                    val = val[:cut.start()].strip()
                prev = low[max(0, m.start() - 12):m.start()]
                if re.search(r"(e-?mail|ip|mac|web|url|server|memory|base|return|bit|host|wallet)[ _\-]*$", prev):
                    continue
                if not re.search(rf"[\d,{DEV}]", val):
                    continue
                if re.match(r"[\w(.\[]", t[m.end("label"):m.end("label") + 1] or " "):
                    continue  # "Address4", "address(" , "address.x": code, not a postal address
                if re.search(r"[(){}\[\]=;<>`'\"\\]|//|::|->", val):
                    continue
                if len(re.findall(rf"[A-Za-z{DEV}]{{2,}}", val)) < 2:
                    continue
            _add(out, ptype, conf, m.start("val"), m.start("val") + len(val), val)

    # --- Names: labels ---
    for m in NAME_LABEL_RX.finditer(t):
        label = m.group("label").lower()
        before = low[max(0, m.start() - 25):m.start()].strip()
        prev_word = re.split(r"[\s/_:|,;()]+", before)[-1] if before else ""
        if label in ("name", "नाम") and (prev_word in NAME_NOT_BEFORE or any(before.endswith(w) for w in NAME_NOT_BEFORE)):
            continue
        if label == "name" and prev_word.isalpha() and prev_word.isascii() and prev_word not in NAME_OK_BEFORE \
                and not before.endswith(("\n", "\t")) and "\n" not in low[max(0, m.start() - len(prev_word) - 1):m.start()]:
            continue  # "Dashboard Name:", "Project name:" -> not a person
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

    for s_, e_, v_ in find_unlabelled_names(t):
        _add(out, "Name", MEDIUM, s_, e_, v_)
    for m in ASHWIN_RX.finditer(t):
        _add(out, "Employee ID", MEDIUM, m.start(), m.end(), m.group(0))
    # "CHO Priya", "ASHA Sunita Devi": a worker's role followed by a known first name
    for m in ROLE_NAME_RX.finditer(t):
        if m.group(1).lower() in FIRST_NAMES:
            end = m.end(2) if m.group(2) and (m.group(2).lower() in SURNAMES or m.group(2) in ("Devi", "Kumari")) \
                else m.end(1)
            _add(out, "Name", MEDIUM, m.start(1), end, t[m.start(1):end], role=True)

    out = _resolve_overlaps(out)

    # --- Children (DPDP s.9, Rule 10): age or date of birth under 18 ---
    for x in list(out):
        if x.pii_type in ("Age", "Date of birth") and is_minor(x.pii_type, x.value):
            _add(out, "Child (under 18)", HIGH, x.start, x.end, x.value)

    # --- Health linkage and places: a health term, village label or "<place> tola" on a line that names a person ---
    if out:
        # a worker named in a programme story ("CHO Priya") does not make the story someone's health record
        ids = [x for x in out if x.category in ("Government ID", "Contact", "Health", "Personal")
               and not x.extra.get("role")]
        if ids:
            for line_m in re.finditer(r"[^\n]+", low):
                ls, le = line_m.start(), line_m.end()
                if not any(ls <= x.start < le for x in ids):
                    continue
                tm = HEALTH_RX.search(line_m.group(0))
                if tm:
                    _add(out, "Health data", HIGH, ls + tm.start(), ls + tm.end(), tm.group(0))
                orig = t[ls:le]
                for m in list(PLACE_LABEL_RX.finditer(orig)) + list(HAMLET_RX.finditer(orig)):
                    s_, e_ = ls + m.start(1), ls + m.end()
                    val = t[s_:e_]
                    words = val.lower().split()
                    if not words or words[0] in vocab.PLACE_NOT or any(w in vocab.PLACE_NOT for w in words):
                        continue
                    if any(not (e_ <= x.start or s_ >= x.end) for x in out):
                        continue
                    _add(out, "Address", MEDIUM, s_, e_, val)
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
    ("Aadhaar", r"aadha+r|adhar|\buid\b|uidai|(?<![\u0900-\u097F])आधार(?![\u0900-\u097F])"),
    ("ABHA number", r"\babha ?(?:id|no|number)?\b|health ?id|(?<![\u0900-\u097F])आभा(?![\u0900-\u097F])"),
    ("PAN", r"\bpan\b|pan ?(?:no|number|card)"),
    ("Voter ID", r"voter|\bepic\b|(?<![\u0900-\u097F])मतदाता(?![\u0900-\u097F])"),
    ("Passport", r"passport"),
    ("Driving licence", r"driving|\bdl ?no"),
    ("Ration card", r"\bration"),
    ("Employee ID", r"(?:asha|ashwin|anm|aww|cho|worker|facilitator|volunteer|staff|emp(?:loyee)?) ?(?:id|code|no)\b"),
    ("Health ID", r"uhid|nikshay|\brch\b|mcts|patient ?(?:id|no)|beneficiary ?(?:id|no)|mother ?id|\bpw ?id|mcp ?card|ecr ?(?:id|no)"),
    ("Health data", r"diagnos|disease|illness|condition|\bhiv\b|\btb\b|pregnan|disabilit|\blmp\b|\bedd\b|"
                    r"blood ?pressure|\bbp\b|\bhb\b|ha?emoglobin|\bhrp\b|high ?risk|\banc\b|\bpnc\b|delivery|"
                    r"gestation|trimester|\btt ?\d?\b|\bifa\b|still ?birth|abortion|miscarriage|caesarean|"
                    r"\bc-?section|birth ?weight|immuni[sz]|vaccin|syphilis|hbsag|\bvdrl\b|treatment|complication|"
                    r"referr|ref+er+al|ref+er+ed|systolic|diastolic|categori[sz]ation ?\( ?mild|follow-? ?up date|counsell?ing|"
                    r"ambulance|admission|\bkit given|jacha|janani|\bjsy\b|\bjssk\b|place of anc|"
                    r"(?<![\u0900-\u097F])प्रसव|(?<![\u0900-\u097F])गर्भ|(?<![\u0900-\u097F])रोग(?![\u0900-\u097F])|(?<![\u0900-\u097F])बीमारी(?![\u0900-\u097F])|(?<![\u0900-\u097F])निदान(?![\u0900-\u097F])"),
    ("Mobile", r"mobile|\bmob\b|phone|contact ?(?:no|number)|whatsapp|(?<![\u0900-\u097F])मोबाइल(?![\u0900-\u097F])|(?<![\u0900-\u097F])फोन(?![\u0900-\u097F])|(?<![\u0900-\u097F])संपर्क(?![\u0900-\u097F])"),
    ("Email", r"e-?mail|(?<![\u0900-\u097F])ईमेल(?![\u0900-\u097F])"),
    ("Date of birth", r"\bdob\b|d\.o\.b|birth|जन्म"),
    ("Address", r"address|\baddr\b|village|\bgram\b|\btola\b|mohall?a|\bward\b|(?<![\u0900-\u097F])गांव|(?<![\u0900-\u097F])गाँव|(?<![\u0900-\u097F])ग्राम(?![\u0900-\u097F])|(?<![\u0900-\u097F])पता(?![\u0900-\u097F])|(?<![\u0900-\u097F])निवास(?![\u0900-\u097F])"),
    ("PIN code", r"pin ?code|\bpin\b|postal|(?<![\u0900-\u097F])पिन(?![\u0900-\u097F])"),
    ("Bank account", r"account ?(?:no|number)|\ba/?c\b|acct|bank ?account|(?<![\u0900-\u097F])खाता(?![\u0900-\u097F])"),
    ("IFSC", r"ifsc"),
    ("UPI ID", r"\bupi\b"),
    ("IP address", r"\bip ?(?:address|addr)?\b"),
    ("MAC address", r"\bmac ?(?:address|id)?\b"),
    ("IMEI", r"\bimei"),
    ("Device ID", r"device ?id|android ?id|\budid\b|advertising ?id|\bgaid\b|\bidfa\b"),
    ("User ID", r"user ?(?:id|name)|login ?(?:id|name)|username"),
    ("UAN / PF", r"\buan\b|\bpf\b|\bepf\b"),
    ("ESIC", r"esic"),
    ("Salary", r"salary|\bctc\b|gross|net pay|(?<![\u0900-\u097F])वेतन(?![\u0900-\u097F])|(?<![\u0900-\u097F])मानदेय(?![\u0900-\u097F])"),
    ("Employee ID", r"emp(?:loyee)? ?(?:id|code|no)|staff ?id"),
    ("Age", r"\bage\b|(?<![\u0900-\u097F])उम्र(?![\u0900-\u097F])|(?<![\u0900-\u097F])आयु(?![\u0900-\u097F])"),
    ("Gender", r"gender|\bsex\b|(?<![\u0900-\u097F])लिंग(?![\u0900-\u097F])"),
    ("Religion", r"religion|(?<![\u0900-\u097F])धर्म(?![\u0900-\u097F])"),
    ("Caste", r"caste|social category|(?<![\u0900-\u097F])जाति(?![\u0900-\u097F])"),
    ("Marital status", r"marital|वैवाहिक"),
    ("Name", r"name|(?<![\u0900-\u097F])नाम(?![\u0900-\u097F])|\bs/o\b|\bd/o\b|\bw/o\b"),
]
HEADER_RULES_RX = [(t, re.compile(p, F)) for t, p in HEADER_RULES]
HEADER_NOT_NAME = re.compile(
    r"district|block|village|company|organi[sz]ation|\borg\b|project|file|school|facility|hospital|"
    r"bank|branch|state|scheme|product|item|course|program|field|sheet|table|team|host|server|"
    r"domain|user ?name|brand|device|document|folder|event|place|city|town|tehsil|taluka|gram|"
    r"panchayat|ward|cent(?:re|er)|\bphc\b|\bchc\b|\bawc\b|anganwadi|department|dept|division|unit|"
    r"vendor|supplier|month|indicator|activity|\bhwc\b|\bhfr\b|facility|data item|जिला|ब्लॉक|गांव|ग्राम|विद्यालय|संस्था|योजना|केंद्र", F)


# A "... Name" column is personal only when the qualifier is a person.
PERSON_NAME_HEADER = re.compile(
    r"^\s*(?:(?:full|first|last|middle|given|family|sur)[ _-]?name|surname|name|naam|"
    r"(?:candidate|patient|beneficiary|applicant|employee|emp|staff|student|member|customer|client|"
    r"pw|pregnant ?wom[ae]n|lady|ladies|mother|father|husband|wife|spouse|guardian|parent|child|nominee|person|contact ?person|participant|"
    r"respondent|owner|head of (?:the )?household|hof|asha|anm|aww|worker|volunteer|fellow|trainee|"
    r"teacher|doctor|nurse|farmer|woman|women|girl|boy|baby|infant|mother's|father's|husband's|"
    r"recipient|borrower|donor|user's|sender|receiver|caller|visitor|resident|tenant|guest|"
    r"interviewee|enumerator|surveyor|signatory|authorised person|authorized person)'?s?[ _-]?(?:full ?)?name|"
    r"name of (?:the )?(?:pregnant ?wom[ae]n|pw|lady|ladies|wom[ae]n|girl|boy|cho|aww|facilitator|mentor|"
    r"supervisor|block coordinator|husband's|father's|applicant|beneficiary|patient|employee|father|mother|husband|wife|guardian|"
    r"student|candidate|person|member|head|child|nominee|respondent|owner|asha|anm|worker)\w*)"
    r"\s*(?:\(.*\))?[:.]?\s*$", F)
PERSON_NAME_HEADER_HI = re.compile(r"(?<![\u0900-\u097F])नाम(?![\u0900-\u097F])")
HEADER_NOT_NAME_HI = re.compile(r"जिला|जिले|ब्लॉक|गांव|गाँव|ग्राम|विद्यालय|स्कूल|संस्था|योजना|केंद्र|कंपनी|फ़ाइल|फाइल|अस्पताल|कार्यालय|विभाग|पंचायत|तहसील|शहर|राज्य|उत्पाद|परियोजना|संगठन|बैंक|शाखा|सड़क|मार्ग|पद|बीमारी|रोग|दवा")


def norm_header(header) -> str:
    """Excel headers often hold line breaks, underscores or dots: 'Name of\nPregnant_Women'."""
    return re.sub(r"\s+", " ", re.sub(r"[_.]+", " ", str(header or ""))).strip()


AGGREGATE_HEADER = re.compile(r"\bcount\b|\btotal\b|number of|\bno\. of|%|percent|\brate\b|ratio|coverage|"
                              r"achiev|\bach\b|target|increment|change|\bsum of|\bavg|average|with age \d", F)
ROLE_HEADER = re.compile(r"^(?:cho|anm|asha|aww|aa|mpw|chw|ashwin|cho name|asha / u-asha name)$", F)


def weak_name_header(header: str) -> bool:
    """'X Name' / 'Name of X' with an unknown qualifier: a person only if the values are names."""
    h = norm_header(header)
    if ROLE_HEADER.match(h):
        return True  # a column headed just "CHO" or "ASHA" usually lists the workers' names
    return bool((re.match(r"^name of\b", h, F) or re.search(r"\bname$", h, F)) and len(h.split()) <= 6
                and not HEADER_NOT_NAME.search(h) and not AGGREGATE_HEADER.search(h))


def classify_header(header: str) -> str | None:
    h = norm_header(header)
    if not h or len(h) > 110:
        return None
    if PERSON_NAME_HEADER.match(h):
        return "Name"  # before other rules: "Name of Pregnant women" is a name, not health data
    aggregate = AGGREGATE_HEADER.search(h)
    for ptype, rx in HEADER_RULES_RX:
        if rx.search(h):
            if ptype == "Name":
                if PERSON_NAME_HEADER.match(h):
                    return "Name"
                if PERSON_NAME_HEADER_HI.search(h) and not HEADER_NOT_NAME_HI.search(h):
                    return "Name"
                if re.search(r"\b[sdwc]/o\b", h, F):
                    return "Name"
                continue  # "Dashboard Name", "Project Name" ... not a person
            if ptype == "Bank account" and re.search(r"name|branch", h, F):
                return None
            if aggregate and ptype in ("Health data", "Age", "Child (under 18)", "Gender", "Religion", "Caste",
                                       "Marital status", "Address", "Mobile", "Name"):
                return None  # "Pregnant Women Count", "PW with age 15-19 %", "Ach%": totals, not people
            return ptype
    return None


def looks_like_header_row(cells: list) -> bool:
    vals = [str(c).strip() for c in cells if c is not None and str(c).strip()]
    if len(vals) < 2:
        return False
    texty = sum(1 for v in vals if not re.fullmatch(r"[\d\s.,:/\-]+", v) and len(v) <= 60)
    return texty / len(vals) >= 0.7 and any(classify_header(v) for v in vals)


_DATEISH = re.compile(DATE + r"|\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}.*)?", F)
_NAME_WORD = re.compile(rf"^[A-Za-z.'{DEV}\u0900-\u097F]+$")


def value_fits(ptype: str, value: str) -> bool:
    """Loose check that a cell under a PII-looking header holds that kind of value."""
    v = str(value).strip()
    if not v or v.lower() in ("na", "n/a", "nil", "none", "null", "-", "--", "0", "nan", "not available"):
        return False
    if ptype == "Name":
        v = re.sub(r"\s*[(\[]?\s*[A-Za-z]{0,6}[\s:#-]*\d[\d\s/-]*[)\]]?\s*$", "", v)  # "Sunita Devi (12345)"
        words = v.replace(",", " ").split()
        return 1 <= len(words) <= 5 and all(_NAME_WORD.match(w) for w in words) and len(v) <= 60
    if ptype == "Age":
        if _DATEISH.search(v):
            return True  # a date of birth typed into the Age column
        m = re.match(r"^(\d{1,3})(?:\.\d+)?(?:\s*\w+)?$", v)
        return bool(m) and 0 < int(m.group(1)) <= 120
    if ptype == "Mobile":
        return mobile_ok(v)
    if ptype == "Date of birth":
        return bool(_DATEISH.search(v)) or bool(re.match(r"^\d{5}(?:\.\d+)?$", v))  # Excel serial
    if ptype == "Gender":
        return v.lower() in ("m", "f", "male", "female", "other", "transgender", "t", "o",
                             "पुरुष", "महिला", "स्त्री", "ट्रांसजेंडर", "boy", "girl", "man", "woman")
    if ptype in ("Address",):  # full address or village/ward linked to a person
        return len(v) >= 3 and bool(re.search(r"[A-Za-z\u0900-\u097F]{3}", v))
    if ptype == "Health data":
        return len(v) <= 80  # clinical values may be numbers (Hb 10.5), dates (LMP) or BP 110/70
    if ptype in ("Religion", "Caste", "Marital status"):
        return 2 <= len(v) <= 60 and not v.replace(".", "").isdigit()
    if ptype == "Email":
        return "@" in v
    if ptype in ("Salary",):
        return bool(re.search(r"\d", v))
    # identifiers: must contain enough digits / be ID-like
    return len(re.sub(r"\D", "", v)) >= 4 and len(v) <= 40
