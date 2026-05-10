from app.runtime.tools.builtins import _calculator, _sha256_hex


def test_calculator_basic():
    assert _calculator("2 + 3") == "5"
    assert _calculator("(2 + 3) * 4") == "20"
    assert _calculator("2 ** 10") == "1024"


def test_calculator_div_zero():
    assert "division by zero" in _calculator("1/0").lower()


def test_calculator_rejects_call():
    assert _calculator("__import__('os')").startswith("Error:")


def test_sha256_known_vector():
    assert _sha256_hex("hello") == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
