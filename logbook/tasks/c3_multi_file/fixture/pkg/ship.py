from pkg import units
def deck_area_m2(length_ft, beam_ft):
    """Deck area in square metres for a rectangular deck given in feet."""
    return units.feet_to_m(length_ft) * beam_ft
