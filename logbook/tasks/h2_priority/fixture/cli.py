import sys
from loader import load_calls
from planner import plan

def main(argv):
    calls = load_calls(argv[0])
    for x in plan(calls, int(argv[1])):
        print(x["vessel"], x["berth"], x["start"], x["end"], x["wait"])

if __name__ == "__main__":
    main(sys.argv[1:])
