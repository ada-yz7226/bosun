def plan(calls, n_berths):
    free = [0.0] * n_berths
    out = []
    for c in sorted(calls, key=lambda c: (c["arrival"], c["vessel"])):
        b = min(range(n_berths), key=lambda i: (free[i], i))
        start = max(c["arrival"], free[b])
        end = start + c["hours"]
        free[b] = end
        out.append({"vessel": c["vessel"], "berth": b + 1, "start": start, "end": end,
                    "wait": start - c["arrival"]})
    return out
