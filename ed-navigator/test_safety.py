from safety import classify_visit, message_is_safe, EMERGENCY_LINE

def test_emergencies_are_vetoed():
    for code in ["786.50", "431", "038.9", "810.00", "965.0", "V62.84", "250.10", "410.9"]:
        assert classify_visit(code) == "RED_FLAG", code

def test_minor_conditions_pass():
    for code in ["462", "599.0", "692.9"]:
        assert classify_visit(code) == "LOW_ACUITY", code

def test_unknown_abstains():
    assert classify_visit("789.00") == "UNCLASSIFIED"   # abdominal pain: ambiguous

def test_chronic_is_not_labelled_avoidable():
    assert classify_visit("493.90") == "ACSC"

def test_message_safety():
    assert message_is_safe("Hello. " + EMERGENCY_LINE)
    assert not message_is_safe("Please avoid the ER.")
    assert not message_is_safe("Try telehealth.")   # missing emergency line