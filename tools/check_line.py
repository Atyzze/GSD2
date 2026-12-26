import heapq
import random

from pretend import Pretend, ends

from lab import line

HOURS = 3600 * 50
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


def handed_out(cores: list[float], slots: int, each: float) -> float:
    free = list(cores)
    heapq.heapify(free)
    for _ in range(slots):
        heapq.heapreplace(free, free[0] + each)
    return free[0]


drawn = random.Random(3)
most = 0.0
for _ in range(400):
    cores = [drawn.uniform(0, 60) for _ in range(drawn.randint(1, 40))]
    slots, each = drawn.randint(0, 3000), drawn.choice((0.8, 7.0, 60.0))
    most = max(most, abs(line.seconds_until_free(cores, slots, each) - handed_out(cores, slots, each)))
check(f"400 made-up queues handed out slot by slot: the time told is never more than {most:.2f} s off", most < 0.1)
check("1,500 slots of a minute on 16 cores are an hour and a half and some", 5580 <= line.seconds_until_free([30.0] * 16, 1500, 60.0) <= 5670)
check("without a core there is no time to tell", line.seconds_until_free([], 5, 60.0) is None)


def told_and_true(lab: Pretend, run: int) -> tuple[int, float, float]:
    told = lab.live(run)
    begun, asked = len([slot for slot in lab.slots if slot["run"] == run]), lab.clock.now
    while len([slot for slot in lab.slots if slot["run"] == run]) == begun:
        lab.go(5)
    return told["ahead"], told["slot"]["left"], lab.slots[-1]["from"] - asked


def off(name: str, lab: Pretend, run: int, share: float, least: float) -> None:
    ahead, told, true = told_and_true(lab, run)
    check(f"{name}: behind {ahead} others, told {told / 60:.1f} minutes, it took {true / 60:.1f}", abs(told - true) <= max(least, share * true))


lab = Pretend(4, lambda _job: HOURS)
runs = lab.want(60)
lab.go(20)
off("long runs, before its first slot", lab, runs[-1], 0.05, 60)
lab.go(70)
off("the same run, before its second", lab, runs[-1], 0.05, 60)
lab.close()

lab = Pretend(4, lambda _job: HOURS)
runs = lab.want(30)
lab.go(60 * 9)
lab.clock.now += 1
lab.want(30)
off("thirty newer runs, which go first until they have had as many turns", lab, runs[0], 0.08, 60)
lab.close()

needs = {64: 2.0, 1024: HOURS}
lab = Pretend(4, lambda job: needs[job["n"]] * (0.5 + job["seed"] % 7 / 6))
short = lab.want(200, n=64)
long = lab.want(60, n=1024, law="d5")
lab.store.do("UPDATE runs SET batch=1, place=seed%200 WHERE 1")
lab.go(180)
last = lab.store.ask("SELECT id FROM runs WHERE status='queued' AND turns=0 ORDER BY place DESC, id DESC LIMIT 1")[0]["id"]
off("short runs, which end long before their slot does, among long ones", lab, last, 0.25, 90)
lab.close()

lab = Pretend(2, lambda _job: HOURS)
runs = lab.want(12)
lab.go(5)
first, shares = lab.live(runs[-1]), []
while lab.live(runs[-1])["status"] == "queued":
    slot = lab.live(runs[-1])["slot"]
    shares.append(slot["waited"] / (slot["waited"] + slot["left"]))
    lab.go(10)
check(f"the bar goes from {100 * shares[0]:.0f}% to {100 * shares[-1]:.0f}%, and never back by more than a few", shares[0] < 0.1 and shares[-1] > 0.9 and all(b > a - 0.05 for a, b in zip(shares, shares[1:])))
lab.stop({"what": "pause"})
lab.go(30)
told = lab.live(runs[0])
check("while the queue is paused the number stays and no time is told", told["ahead"] is not None and told["slot"] is None and told["paused"])
lab.clock.now += 7200
lab.stop({"what": "go"})
check("after it, the bar begins again", lab.live(runs[0])["slot"]["waited"] < 5)
lab.go(20)
waits = next(row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE status='queued' ORDER BY id"))
lab.race_wanted = {}
check("during the engine race the page is told what it waits for", lab.live(waits)["held"] == "race" and lab.live(waits)["slot"] is None)
lab.race_wanted = None
lab.study.takes = lambda: 2
check("and while the study has every core", lab.live(waits)["held"] == "study" and lab.live(waits)["slot"] is None)
lab.study.takes = lambda: 0
for run in [row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE status='running'")]:
    lab.first({"id": run})
check("where every core is kept by a run put first, no time is told", lab.live(waits)["slot"] is None and lab.live(waits)["ahead"] is not None)
lab.close()

ends("The place in line and the time to the next slot hold.", wrong)
