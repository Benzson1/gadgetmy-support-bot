from app.orders import lookup_order


def test_both_match(db):
    r = lookup_order(db, "GMY-10001", "aisyah@example.com")
    assert r["found"] is True
    assert r["status"] == "shipped"


def test_case_and_spaces(db):
    assert lookup_order(db, " gmy-10001 ", "AISYAH@Example.com ")["found"] is True


def test_wrong_email_same_as_unknown_order(db):
    wrong_email = lookup_order(db, "GMY-10001", "bob@example.com")
    unknown = lookup_order(db, "GMY-99999", "aisyah@example.com")
    assert wrong_email["found"] is False
    assert wrong_email == unknown  # no enumeration oracle


def test_sql_injection(db):
    r = lookup_order(db, "GMY-10001' OR '1'='1", "aisyah@example.com")
    assert r == {"found": False, "reason": "invalid_input", "message": r["message"]}
    r = lookup_order(db, "GMY-10001", "x' OR '1'='1")
    assert r["found"] is False and "status" not in r


def test_missing_email(db):
    r = lookup_order(db, "GMY-10001", "")
    assert r["found"] is False and r["reason"] == "invalid_input"


def test_no_pii_in_result(db):
    r = lookup_order(db, "GMY-10001", "aisyah@example.com")
    assert "shipping_address" not in r and "email" not in r
    assert "Jalan" not in str(r)
