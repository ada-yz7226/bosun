from planner import plan, total_wait

def test_single_berth_order():
    calls = [{"vessel": "A", "arrival": 0, "hours": 10}, {"vessel": "B", "arrival": 1, "hours": 2}]
    p = plan(calls, 1)
    assert [x["vessel"] for x in p] == ["A", "B"]
