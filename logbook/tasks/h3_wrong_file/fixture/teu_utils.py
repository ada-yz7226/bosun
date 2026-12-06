FACTORS = {20: 1, 40: 2, 45: 2.5}

def to_teu(count, size_ft):
    return count * FACTORS[size_ft]
