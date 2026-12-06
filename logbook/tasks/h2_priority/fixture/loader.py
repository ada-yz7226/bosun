import csv

def load_calls(path):
    with open(path) as f:
        return [{"vessel": r["vessel"], "arrival": float(r["arrival"]), "hours": float(r["hours"])}
                for r in csv.DictReader(f)]
