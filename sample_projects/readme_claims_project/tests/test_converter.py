from converter import celsius_to_fahrenheit, fahrenheit_to_celsius


def test_celsius_to_fahrenheit():
    assert celsius_to_fahrenheit(100) == 212


def test_round_trip():
    assert round(fahrenheit_to_celsius(celsius_to_fahrenheit(37.5)), 6) == 37.5
