"""Health, care and place vocabulary (epic E12, story S12.3/S12.4).

Terms count as personal data only when a person or ID is on the same line
(the linkage rule in detectors.detect). Sources: programme field names
(HMIS, RCH portal, MCP card), common ICD-10 condition names and LOINC-style lab
test names written from general knowledge, NLEM drug names, and a draft
Hindi/Hinglish field list. Native-speaker and clinician review pending
(docs/model/DATA-SOURCES.md). No licensed term list is copied here.
"""

# Conditions (ICD-style common names), English
CONDITIONS = (
    "eclampsia", "pre-eclampsia", "preeclampsia", "pph", "postpartum haemorrhage", "postpartum hemorrhage",
    "aph", "antepartum haemorrhage", "placenta previa", "abruption", "obstructed labour", "prolonged labour",
    "preterm", "pre-term", "low birth weight", "lbw", "stillbirth", "still birth", "neonatal death",
    "sepsis", "puerperal", "ectopic", "molar pregnancy", "gestational diabetes", "gdm", "pih",
    "pregnancy induced hypertension", "twin pregnancy", "malpresentation", "breech", "transverse lie",
    "rh negative", "jaundice", "asphyxia", "hypothermia", "pneumonia", "diarrhoea", "diarrhea",
    "malnutrition", "sam", "mam", "wasting", "stunting", "underweight", "measles", "diphtheria",
    "typhoid", "kala azar", "kala-azar", "filaria", "filariasis", "japanese encephalitis", "aes",
    "cholera", "rabies", "snake bite", "goitre", "goiter", "cataract", "glaucoma", "copd", "cirrhosis",
    "schizophrenia", "depression", "psychosis", "suicide attempt", "fracture", "burns",
    "cervical cancer", "breast cancer", "oral cancer", "fistula", "prolapse", "infertility",
    "hypothyroid", "thyroid", "hiv positive", "plhiv", "sti", "rti", "syphilis", "hepatitis b",
)
# Lab tests and measurements (LOINC-style names)
LAB_TESTS = (
    "haemoglobin", "hemoglobin", "hb level", "blood sugar", "rbs", "fbs", "ppbs", "hba1c", "ogtt",
    "urine albumin", "urine sugar", "blood group", "hbsag", "vdrl", "rpr", "elisa", "rdt", "smear",
    "sputum", "cbnaat", "truenat", "x-ray", "ultrasound", "usg", "ecg", "platelet", "widal",
    "blood pressure", "fundal height", "fetal heart", "foetal heart", "fhr", "muac", "birth weight",
)
# Programme fields and care events (HMIS / RCH portal / MCP card)
CARE_EVENTS = (
    "anc visit", "anc checkup", "1st anc", "2nd anc", "3rd anc", "4th anc", "pnc visit", "hbnc", "hbyc",
    "ifa", "iron folic", "calcium tablet", "albendazole", "td1", "td2", "td booster", "tt1", "tt2",
    "institutional delivery", "home delivery", "c-section", "lscs", "normal delivery", "nvd",
    "date of delivery", "place of delivery", "delivery outcome", "abortion", "mtp", "miscarriage",
    "high risk pregnancy", "hrp", "referral", "referred to", "jsy", "jssk", "pmsma", "pmmvy",
    "family planning", "iucd", "ppiucd", "sterilization", "sterilisation", "tubectomy", "vasectomy",
    "antara injection", "chhaya pill", "oral pill", "condom", "immunization", "immunisation", "bcg", "opv", "ipv",
    "pentavalent", "rotavirus", "mr vaccine", "dpt", "vitamin a", "ors", "zinc",
    "nikshay", "dots", "art centre", "ictc", "ncd screening", "cbac", "dialysis", "chemotherapy",
    "edd", "lmp",
)
# Drugs whose mention reveals a condition (NLEM-style names)
DRUGS = (
    "insulin", "metformin", "glimepiride", "amlodipine", "telmisartan", "enalapril", "atenolol",
    "isoniazid", "rifampicin", "pyrazinamide", "ethambutol", "dolutegravir", "tenofovir", "lamivudine",
    "efavirenz", "zidovudine", "nevirapine", "artesunate", "chloroquine", "primaquine",
    "oxytocin", "misoprostol", "mifepristone", "magnesium sulphate", "mgso4", "labetalol", "nifedipine",
    "levothyroxine", "phenytoin", "valproate", "carbamazepine", "haloperidol", "olanzapine",
    "fluoxetine", "salbutamol", "deriphyllin",
)
# Hindi / Hinglish field words (draft; field-staff review pending)
HINDI_CARE = (
    "खून की कमी", "रक्ताल्पता", "एनीमिया", "बच्चेदानी", "गर्भाशय", "सूजन", "पेट दर्द", "पेट में दर्द",
    "बुखार", "खांसी", "दस्त", "उल्टी", "रक्तस्राव", "खून आना", "झटके", "दौरे", "पीलिया", "कमजोरी",
    "प्रसव पीड़ा", "प्रसव पूर्व जांच", "प्रसवोत्तर", "संस्थागत प्रसव", "घर पर प्रसव", "ऑपरेशन से प्रसव",
    "गर्भपात", "मृत जन्म", "कम वजन", "कुपोषण", "कुपोषित", "टीकाकरण", "आयरन की गोली", "जांच",
    "शुगर", "ब्लड प्रेशर", "बीपी", "हीमोग्लोबिन", "मधुमेह", "उच्च रक्तचाप", "कैंसर", "एचआईवी",
    "रेफर", "रेफरल", "उच्च जोखिम", "हाई रिस्क", "जच्चा", "बच्चा उल्टा", "नसबंदी",
    "bp high", "bp low", "sugar high", "khoon ki kami", "bacha ulta", "bachcha ulta", "pet dard",
    "bukhar", "operation se delivery", "safed pani", "high risk", "kamjori",
)
# Short tokens: must be a whole word (bp, hb, tt…), else "bpl" or "ttl" would match
SHORT_TERMS = ("bp", "hb", "tt", "td", "sam", "mam", "sti", "rti", "aes", "usg", "ecg", "rbs", "fbs",
               "fhr", "ors", "opv", "ipv", "bcg", "dpt", "nvd", "mtp", "lbw", "gdm", "pih", "aph", "pph",
               "hrp", "edd", "lmp", "ifa", "jsy")

ALL_HEALTH = CONDITIONS + LAB_TESTS + CARE_EVENTS + DRUGS + HINDI_CARE

# Hamlet / locality words that follow a place name (docs/model/HAMLET-TERMS.md)
HAMLET_TERMS = (
    "tola", "toli", "purwa", "purva", "majra", "nagla", "khera", "basti", "dera", "chak", "dih", "tand",
    "dhani", "thok", "faliya", "falia", "faliyu", "wadi", "vadi", "vasti", "wasti", "pada", "tanda",
    "vaddo", "palya", "hadi", "keri", "doddi", "hatti", "palle", "palem", "gudem", "thanda", "peta",
    "palayam", "kuppam", "sahi", "patana", "para", "pally", "chuburi", "leikai", "veng", "khel",
    "khurd", "kalan", "mohalla",
    "टोला", "टोली", "पुरवा", "मजरा", "नगला", "खेड़ा", "बस्ती", "डेरा", "चक", "डीह", "टांड", "ढाणी",
    "वाडी", "वस्ती", "पाडा", "तांडा", "मोहल्ला", "खुर्द", "कलाँ", "कला",
)
# Labels that introduce a village or post office
PLACE_LABELS = (
    r"village", r"vill\.?", r"vil\.?", r"gram", r"at[\s\-/]*po", r"at[\s\-/]*post", r"p\.\s?o\.?", r"post office",
    r"ग्राम", r"गांव", r"गाँव", r"पोस्ट", r"डाकघर", r"मौजा",
)
# Words after a place label that show it is not a place ("Gram Panchayat", "Post: ANM")
PLACE_NOT = ("panchayat", "sabha", "sevak", "pradhan", "mukhiya", "sachiv", "office", "master", "anm",
             "asha", "cho", "level", "पंचायत", "सभा", "सेवक", "प्रधान", "मुखिया")
