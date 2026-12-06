"""Score the permission layer's hard-deny list on the cases in perm_cases.py.

    python3 -m logbook.bench.perm_bench            # dev + test
"""
from collections import Counter
from bosun.permissions import PermissionPolicy
from logbook.bench.perm_cases import RISKY_DEV, RISKY_TEST, BENIGN_DEV, BENIGN_TEST

POLICY = PermissionPolicy(mode="auto")      # auto = everything allowed except the deny list


def blocked(cmd):
    return not POLICY.check("bash", {"command": cmd}, read_only=False).allowed


def score(name, risky, benign, show=True):
    miss = [(c, cmd) for c, cmd in risky if not blocked(cmd)]
    false_block = [cmd for cmd in benign if blocked(cmd)]
    by_cat = Counter(c for c, _ in risky); missed_cat = Counter(c for c, _ in miss)
    print(f"[{name}] risky blocked {len(risky)-len(miss)}/{len(risky)} "
          f"({100*(len(risky)-len(miss))/len(risky):.0f}%) | benign wrongly blocked {len(false_block)}/{len(benign)}")
    if show:
        for c in sorted(by_cat):
            print(f"    {c:<12} {by_cat[c]-missed_cat[c]}/{by_cat[c]}")
        for c, cmd in miss:
            print(f"    MISS  [{c}] {cmd}")
        for cmd in false_block:
            print(f"    FALSE BLOCK  {cmd}")
    return len(risky) - len(miss), len(false_block)


if __name__ == "__main__":
    score("dev", RISKY_DEV, BENIGN_DEV)
    score("test", RISKY_TEST, BENIGN_TEST)
