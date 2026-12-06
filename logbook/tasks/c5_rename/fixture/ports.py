import geo

SHANGHAI = (31.23, 121.47)
LOS_ANGELES = (33.74, -118.27)

def shanghai_to_la():
    return geo.dist(SHANGHAI, LOS_ANGELES)
