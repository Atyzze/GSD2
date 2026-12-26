from pretend import STEP, Pretend, ends

HOURS = 3600 * 50
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


lab = Pretend(2, lambda _job: HOURS)
lab.want(6)
lab.go(3600)
lengths = [slot["to"] - slot["from"] for slot in lab.slots if slot["to"] is not None]
check(f"six long runs on two cores: {len(lengths)} slots in an hour, {min(lengths):g} to {max(lengths):g} s each", len(lengths) > 100 and all(60 <= length <= 60 + 3 * STEP for length in lengths))
spread = max(lab.had.values()) - min(lab.had.values())
check(f"and no run had more than a slot more than another: {spread:g} s", len(lab.had) == 6 and spread <= 60 + 20 * STEP)
lab.close()

lab = Pretend(2, lambda _job: HOURS)
lab.want(3)
lab.go(3600)
check(f"three long runs on two cores: {', '.join(f'{had / 60:.0f}' for had in lab.had.values())} minutes each of the hour", max(lab.had.values()) - min(lab.had.values()) <= 120)
lab.close()

lab = Pretend(2, lambda _job: HOURS)
old = lab.want(2, turns=9)
new = lab.want(2)
lab.go(60 * 9)
check("two runs with nine turns behind them wait for two new ones", not any(run in lab.had for run in old) and all(run in lab.had for run in new))
lab.go(60 * 3)
check("until those have had as many", all(run in lab.had for run in old))
lab.close()

lab = Pretend(2, lambda _job: HOURS)
[alone] = lab.want(1)
lab.go(60 * 10 + 20)
[told] = lab.state()["running"]
check(f"a run that nobody waits behind is never saved, and is {told['elapsed']:g} s into its eleventh slot", lab.slots[0]["to"] is None and 0 <= told["elapsed"] <= 25)
check("which are not counted as turns, for it kept nobody waiting", told["turns"] == 0)
check(f"the page is told that its slot is {told.get('slot')} s", told.get("slot") == 60)
lab.want(1)
others = lab.want(4)
lab.first({"id": others[-1]})
lab.go(600)
put = next(told for told in lab.state()["running"] if told["id"] == others[-1])
check("a run put first comes in at once, has no slot that ends, and stays", put["first"] and "slot" in put and put["slot"] is None and lab.had[others[-1]] >= 598 and not any(slot["run"] == others[-1] and slot["to"] for slot in lab.slots))
lab.close()

ends("Every slot is one minute, and every run gets its share.", wrong)
