def moving_average(xs, k):
    """Average of every window of k consecutive values."""
    if k <= 0:
        raise ValueError("k must be positive")
    return [sum(xs[i:i + k]) / k for i in range(len(xs) - k)]
