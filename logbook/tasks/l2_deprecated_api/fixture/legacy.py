def legacy_teu(size_ft, count):
    """DEPRECATED: use teu.to_teu(count, size_ft). Note the argument order."""
    return count * {20: 1, 40: 2, 45: 2.25}[size_ft]
