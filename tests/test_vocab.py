from dpdp_scanner.detectors import detect


def types(t):
    return [m.pii_type for m in detect(t)]


def test_care_term_next_to_person():
    assert "Health data" in types("Sunita Devi 9876543210, Hb 7.2, referred to Sadar Hospital")
    assert "Health data" in types("सुनीता देवी 9876543210 खून की कमी")
    assert "Health data" in types("Rani Kumari 9876543210 bp high, bacha ulta")


def test_care_term_without_person():
    assert "Health data" not in types("Anaemia: causes and IFA dose for adolescents")


def test_short_terms_whole_word_only():
    assert "Health data" not in types("BPL card holder Ramesh Kumar 9876543210")
    assert "Health data" not in types("Chhaya Kewat 9876543210 attended the meeting")


def test_hamlet_and_village_with_person():
    assert "Address" in types("Rani Devi, Ahir tola, mobile 9876543210")
    assert "Address" in types("Sunita Devi 9876543210 Vill. Pakdi")
    assert "Address" in types("सुनीता देवी 9876543210 ग्राम बड़हरिया")


def test_no_place_without_person_or_for_panchayat():
    assert "Address" not in types("Ahir tola has a new hand pump")
    assert "Address" not in types("Gram Panchayat meeting with Mukhiya Ramesh Kumar 9876543210")
