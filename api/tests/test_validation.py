from opendpp.validation import validate_dpp_data


def test_minimal_valid_textile_dpp(textile_dpp_data):
    assert validate_dpp_data("textile-dpp.v1", textile_dpp_data) == []


def test_bad_gtin_rejected(textile_dpp_data):
    bad = dict(textile_dpp_data)
    bad["identification"] = dict(textile_dpp_data["identification"])
    bad["identification"]["gtin"] = "abc"
    errors = validate_dpp_data("textile-dpp.v1", bad)
    assert len(errors) >= 1


def test_missing_required_field_rejected(textile_dpp_data):
    bad = dict(textile_dpp_data)
    bad.pop("authority")
    errors = validate_dpp_data("textile-dpp.v1", bad)
    assert any("authority" in str(e.path) or "authority" in e.message for e in errors)


def test_invalid_calendar_date_and_material_total(textile_dpp_data):
    textile_dpp_data["manufacturing"]["manufacturingDate"] = "2026-02-30"
    assert validate_dpp_data("textile-dpp.v1", textile_dpp_data)
    textile_dpp_data["manufacturing"]["manufacturingDate"] = "2026-02-28"
    textile_dpp_data["composition"]["materials"][0]["percentage"] = 90
    assert any(
        "sum to 100" in error.message
        for error in validate_dpp_data("textile-dpp.v1", textile_dpp_data)
    )


def test_unsupported_schema_returns_validation_issue(textile_dpp_data):
    assert validate_dpp_data("unknown-schema", textile_dpp_data)


def test_certificate_dates_are_ordered(textile_dpp_data):
    textile_dpp_data["compliance"]["certifications"] = [
        {
            "scheme": "Test",
            "identifier": "1",
            "issuedOn": "2026-05-02",
            "validUntil": "2026-05-01",
        }
    ]
    assert validate_dpp_data("textile-dpp.v1", textile_dpp_data)
