import pytest

from dpdp_scanner.detectors import (classify_header, detect, gstin_valid, luhn_valid,
                                    script_counts, verhoeff_valid)


def types(text):
    return {m.pii_type for m in detect(text)}


def test_checksums():
    assert verhoeff_valid("234567890124")
    assert not verhoeff_valid("234567890123")
    assert luhn_valid("4111111111111111")
    assert gstin_valid("27AAPFU0939F1ZV")
    assert not gstin_valid("27AAPFU0939F1ZX")


@pytest.mark.parametrize("text,expected", [
    ("Aadhaar: 2345 6789 0124", "Aadhaar"),
    ("आधार संख्या २३४५ ६७८९ ०१२४", "Aadhaar"),
    ("PAN ABCPE1234F", "PAN"),
    ("Mobile: 98765 43210", "Mobile"),
    ("+91-9876543210", "Mobile"),
    ("मोबाइल ९८७६५४३२१०", "Mobile"),
    ("mail me at a.b@example.org", "Email"),
    ("pay to ramesh@okaxis", "UPI ID"),
    ("IFSC SBIN0001234 A/c No 12345678901", "Bank account"),
    ("Card 4111 1111 1111 1111", "Card number"),
    ("ABHA 91-1234-5678-9012", "ABHA number"),
    ("ramesh.k@abdm", "ABHA address"),
    ("Voter ID ABC1234567", "Voter ID"),
    ("Passport No: J8369854", "Passport"),
    ("DL No MH14 20110062821", "Driving licence"),
    ("DOB: 12/05/1985", "Date of birth"),
    ("जन्म तिथि: 12-05-1985", "Date of birth"),
    ("Address: 12 MG Road, Indore", "Address"),
    ("पता: ग्राम रामपुर, जिला सीहोर", "Address"),
    ("Name: Ramesh Kumar", "Name"),
    ("नाम: रमेश कुमार", "Name"),
    ("श्रीमती सुनीता देवी", "Name"),
    ("Smt. Sunita Devi", "Name"),
    ("UAN: 100123456789", "UAN / PF"),
    ("Ration card no: MP1234567890", "Ration card"),
    ("Nikshay ID: 12345678", "Health ID"),
    ("Salary: Rs. 45,000", "Salary"),
    ("Caste: OBC", "Caste"),
    ("Age: 12 years", "Child (under 18)"),
    ("उम्र: ८ वर्ष", "Child (under 18)"),
    ("DOB: 05/03/2015", "Child (under 18)"),
])
def test_detects(text, expected):
    assert expected in types(text), (text, types(text))


@pytest.mark.parametrize("text", [
    "District Name: Indore",
    "company name: Acme Ltd",
    "Order no 9876543210",
    "Invoice 234567890124",
    "the meeting is on Monday",
    "total 123456789",
    "Aadhaar 2345 6789 0123",  # bad checksum
])
def test_no_false_alarm(text):
    assert not types(text) - {"Health data"}, (text, types(text))


def test_health_linkage():
    assert "Health data" in types("Smt. Sunita Devi is a TB patient, mobile 9876543210")
    assert "Health data" in types("श्रीमती सुनीता देवी गर्भवती हैं")


def test_hindi_name_trim():
    names = [m.value for m in detect("नाम: रमेश कुमार पिता का नाम: सुरेश कुमार") if m.pii_type == "Name"]
    assert names == ["रमेश कुमार", "सुरेश कुमार"]


def test_headers():
    assert classify_header("Beneficiary Name") == "Name"
    assert classify_header("District Name") is None
    assert classify_header("Mobile No.") == "Mobile"
    assert classify_header("आधार संख्या") == "Aadhaar"
    assert classify_header("Company") is None
    assert classify_header("Village") == "Address"  # location linked to a person
    assert classify_header("Name of\nPregnant_Women") == "Name"
    assert classify_header("LMP Date") == "Health data"
    assert classify_header("ABHA_ID") == "ABHA number"
    assert classify_header("ASHA ID") == "Employee ID"
    assert classify_header("Age") == "Age"


def test_scripts():
    c = script_counts("Hello नमस्ते வணக்கம்")
    assert c["Hindi/Devanagari"] and c["Tamil"] and c["English/Latin"]


@pytest.mark.parametrize("text,expected", [
    ("Call me on 9876543210.", "Mobile"),
    ("Ph.9876543210", "Mobile"),
    ("mobile=9876543210", "Mobile"),
])
def test_mobile_edges(text, expected):
    assert expected in types(text)


@pytest.mark.parametrize("text", [
    "see https://example.org/9699919799/util",
    "the name Vim is",
    "Name: Only letters allowed",
    "Tamil (Sri Lanka)",
    "माइक्रोसॉफ़्ट वर्ड डॉक्यूमेंट",
    "nameType, namespace",
    "Search text and architecture",
    "email address: see below",
])
def test_no_false_alarm_corpus(text):
    assert not types(text), (text, types(text))


@pytest.mark.parametrize("text,name", [
    ("Yesterday Sunita Devi visited the PHC", "Sunita Devi"),
    ("with Ramesh Kumar Yadav.", "Ramesh Kumar Yadav"),
    ("SUNITA DEVI, KAMLA BAI", "SUNITA DEVI"),
    ("कल सुनीता देवी आई थीं", "सुनीता देवी"),
    ("Contact Rahul Sharma for details", "Rahul Sharma"),
])
def test_unlabelled_names(text, name):
    assert name in [m.value for m in detect(text) if m.pii_type == "Name"]


@pytest.mark.parametrize("text", [
    "Indira Gandhi Hospital, Mahatma Gandhi Road",
    "Durga Puja holiday",
    "Dashboard Name: Sales Overview",
    "Project name: Swasth Bharat",
])
def test_unlabelled_name_guards(text):
    assert "Name" not in types(text)


@pytest.mark.parametrize("h", ["Dashboard Name", "Project Name", "Indicator Name", "Sheet Name", "जिला का नाम"])
def test_non_person_name_headers(h):
    assert classify_header(h) is None


def test_hindi_label_inside_word():
    # "पता" inside "अस्पताल" (hospital) is not an address label
    t = "भवनप्रिेशके सभीअस्पतालों कामलयाजायजा\nमलयाजजलोंके अस्पतालोंके सीएमएससेली"
    assert not types(t)
    assert classify_header("अस्पताल का नाम") is None
    assert classify_header("आयुष्मान कार्ड") is None
    assert classify_header("नामांकन") is None


def test_address_stops_at_next_label():
    ms = {m.pii_type: m.value for m in detect("पता: ग्राम रामपुर, जिला सीहोर नाम: रमेश कुमार")}
    assert ms["Address"] == "ग्राम रामपुर, जिला सीहोर" and ms["Name"] == "रमेश कुमार"


def test_child_flag_only_under_18():
    assert "Child (under 18)" not in types("Age: 34")
    assert "Child (under 18)" not in types("DOB: 12/05/1985")


@pytest.mark.parametrize("text,expected", [
    ("GSTIN 27AAPFU0939F1ZV", "GSTIN"),
    ("IFSC SBIN0001234", "IFSC"),
    ("login from 49.36.12.8", "IP address"),
    ("MAC 3C:22:FB:1A:2B:3C", "MAC address"),
    ("IMEI: 490154203237518", "IMEI"),
    ("Device ID: a1b2c3d4e5f6a7b8", "Device ID"),
    ("username: rkumar88", "User ID"),
])
def test_online_and_business_ids(text, expected):
    assert expected in types(text)


@pytest.mark.parametrize("text", ["version 1.2.3.4", "Python 3.11.9.1 build", "time 12:30:45", "127.0.0.1"])
def test_ip_false_alarms(text):
    assert "IP address" not in types(text)
