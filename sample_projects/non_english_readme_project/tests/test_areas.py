from areas import area_circulo


def test_area():
    assert round(area_circulo(1), 4) == 3.1416
