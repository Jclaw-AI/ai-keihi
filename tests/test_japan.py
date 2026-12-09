import pytest

from keihi.japan import is_valid_invoice_number, normalize_invoice_number, to_jpy


@pytest.mark.parametrize("raw,expected", [
    ("T1234567890123", "T1234567890123"),
    ("t1234567890123", "T1234567890123"),
    ("Ｔ１２３４５６７８９０１２３", "T1234567890123"),
    ("T 1234-5678-9012-3", "T1234567890123"),
    ("1234567890123", "T1234567890123"),
    ("", ""),
    (None, ""),
])
def test_normalize_invoice_number(raw, expected):
    assert normalize_invoice_number(raw) == expected


@pytest.mark.parametrize("value,ok", [
    ("T1234567890123", True),
    ("T123456789012", False),
    ("T12345678901234", False),
    ("X1234567890123", False),
    ("", False),
])
def test_invoice_format(value, ok):
    assert is_valid_invoice_number(value) is ok


def test_to_jpy():
    assert to_jpy(1980, "JPY", None) == 1980
    assert to_jpy("1980.5", "JPY", None) == 1981
    assert to_jpy(12.34, "USD", 150.5) == 1857  # 1857.17
    assert to_jpy(0.5, "USD", 1) == 1  # half up, not banker's rounding
    with pytest.raises(ValueError):
        to_jpy(10, "USD", 0)
