def to_teu(count, size_ft):
    return count * {20: 1, 40: 2, 45: 2.25}[size_ft]
