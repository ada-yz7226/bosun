from pkg.ship import deck_area_m2
def test_area():
    assert abs(deck_area_m2(100, 10) - 92.903) < 0.01
