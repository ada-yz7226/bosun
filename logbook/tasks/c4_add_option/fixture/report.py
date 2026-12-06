import csv
import sys

def load(path):
    with open(path) as f:
        return list(csv.DictReader(f))

def total_empty_exports(rows):
    return sum(int(r["empty_exp"]) for r in rows)

def main(argv):
    rows = load(argv[0])
    print(total_empty_exports(rows))

if __name__ == "__main__":
    main(sys.argv[1:])
