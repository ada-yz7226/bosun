def plan(calls, n_berths):
    """Assign vessel calls to berths. See SPEC.md."""
    free = [0.0] * n_berths
    out = []
    for c in sorted(calls, key=lambda c: (c["hours"], c["vessel"])):
        b = max(range(n_berths), key=lambda i: (-free[i], i))
        start = max(c["arrival"], free[b])
        end = start + c["hours"]
        free[b] = end
        out.append({"vessel": c["vessel"], "berth": b + 1, "start": start, "end": end,
                    "wait": end - c["arrival"]})
    return out


def total_wait(p):
    return sum(x["wait"] for x in p)
