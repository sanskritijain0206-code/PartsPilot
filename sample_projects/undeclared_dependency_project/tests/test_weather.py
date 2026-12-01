import weather


def test_module_has_fetch():
    assert callable(weather.fetch_weather)
