from __future__ import annotations

CONTRACT = "gsd-certified-4"
RULE = "a reading exists only where its seeds are certified"
COMPLETED, FROZEN = "completed", "frozen"
PASSES_REQUIRED = 2
NOT_AT_REST, AT_CEILING, BUDGET, DEGREE_CAP, NOT_RECORDED = (
    "NOT_AT_REST", "AT_CEILING", "BUDGET", "DEGREE_CAP", "NOT_RECORDED")
REFUSALS = (NOT_AT_REST, AT_CEILING, BUDGET, DEGREE_CAP, NOT_RECORDED)
WORDS = {NOT_AT_REST: "not at rest", AT_CEILING: "at the ceiling", BUDGET: "stopped by its budget",
         DEGREE_CAP: "at the mean-degree cap", NOT_RECORDED: "no record of how its run ended"}
STILL_MOVING = frozenset({"NOT_AT_REST", "STRUCTURAL_TREND", "STILL_CHANGING"})
FROZEN_CHECKS = 2


def own_run(metrics: dict | None, name: str | None) -> dict | None:
    if name is None:
        return None
    found = ((metrics or {}).get("health") or {}).get("starts")
    return dict((found or {}).get(str(name)) or {}) if isinstance(found, dict) else None


def terminal_of(metrics: dict | None, name: str | None = None) -> dict:
    alone = own_run(metrics, name)
    found = ((metrics or {}).get("health") or {}).get("rung_terminal") if alone is None else alone.get("rung_terminal")
    return found if isinstance(found, dict) else {}


def checks_of(metrics: dict | None, name: str | None = None) -> list[dict]:
    found = ((metrics or {}).get("health") or {}).get("sampling_checkpoints")
    return [row for row in found or [] if isinstance(row, dict) and (name is None or row.get("start") in (None, name))]


def failures_of(terminal: dict) -> list[dict]:
    return [{"code": str(f.get("code")), "detail": f.get("detail"),
             **({"chains": [str(c) for c in f["chains"]]} if isinstance(f.get("chains"), list) else {})}
            for f in terminal.get("failures") or [] if isinstance(f, dict) and f.get("code")]


def failing(failures, name: str) -> list[dict]:
    return [f for f in failures or [] if isinstance(f, dict) and f.get("code")
            and (not isinstance(f.get("chains"), list) or str(name) in {str(c) for c in f["chains"]})]


def cut_alone(metrics: dict | None) -> list[str]:
    found = (metrics or {}).get("ended_at_its_room")
    if isinstance(found, list):
        return [str(name) for name in found]
    recorded = (terminal_of(metrics).get("work") or {}).get("cut_alone")
    return sorted(str(name) for name in recorded) if isinstance(recorded, dict) else []


def at_its_room(metrics: dict | None, name: str) -> dict | None:
    from graph_scale_dynamics.scaleflow.equilibration import chain_words
    if str(name) not in cut_alone(metrics):
        return None
    return {"code": BUDGET, "detail": f"{chain_words(str(name))} ended at its room in the seed's budget",
            "chains": [str(name)]}


def chain_alone(metrics: dict | None, name: str) -> dict:
    if own_run(metrics, name) is not None:
        found = seed(metrics, name)
        return {key: value for key, value in found.items() if key in ("certified", "refused", "why", "out_of_budget")}
    rows, terminal = checks_of(metrics), terminal_of(metrics)
    required = _required(terminal)
    cut = at_its_room(metrics, name)
    if cut is not None:
        return {"certified": False, "refused": BUDGET, "why": [cut]}
    if seed(metrics)["certified"] or chain_frozen(metrics, name):
        return {"certified": True}
    if refusal_of(terminal) == DEGREE_CAP or not rows or not all(isinstance(row.get("failures"), list) for row in rows):
        return {"certified": False, "why": failing(failures_of(terminal), name)[:4]}
    last = rows[-required:]
    if len(last) >= required and not any(failing(row["failures"], name) for row in last):
        return {"certified": True}
    return {"certified": False, "why": failing(rows[-1]["failures"], name)[:4]}


def read_alone(metrics: dict | None, name: str) -> dict:
    alone = own_run(metrics, name)
    if alone is not None:
        health = dict(metrics["health"], rung_terminal=alone.get("rung_terminal"), sampling_checkpoints=checks_of(metrics, name))
        return dict(metrics, health=health)
    if not isinstance(metrics, dict) or (seed(metrics)["certified"] and at_its_room(metrics, name) is None):
        return metrics if isinstance(metrics, dict) else {}
    from graph_scale_dynamics.scaleflow.equilibration import activity_label
    health = dict(metrics.get("health") or {})
    terminal = dict(terminal_of(metrics))
    verdict = chain_alone(metrics, name)
    if verdict["certified"]:
        frozen = chain_frozen(metrics, name)
        terminal.update(reason=FROZEN if frozen else COMPLETED, failures=[],
                        classification=activity_label(health), read_alone=str(name))
    else:
        terminal.update(failures=list(verdict.get("why") or failing(terminal.get("failures"), name)),
                        read_alone=str(name))
        if verdict.get("refused"):
            terminal["reason"] = "budget"
    health["rung_terminal"] = terminal
    health["sampling_checkpoints"] = [dict(row, failures=failing(row.get("failures"), name))
                                      if isinstance(row, dict) and isinstance(row.get("failures"), list) else row
                                      for row in health.get("sampling_checkpoints") or []]
    return dict(metrics, health=health)


def _required(terminal: dict) -> int:
    given = terminal.get("passes_required")
    return max(1, int(given)) if isinstance(given, int) and not isinstance(given, bool) else PASSES_REQUIRED


def refusal_of(terminal: dict) -> str | None:
    reason = terminal.get("reason")
    if reason == FROZEN:
        return None
    if reason == COMPLETED:
        return None
    if reason == "mean_degree_cap":
        return DEGREE_CAP
    if not reason:
        return NOT_RECORDED
    if {f["code"] for f in failures_of(terminal)} & STILL_MOVING:
        return NOT_AT_REST
    if reason == "ceiling":
        return AT_CEILING
    return BUDGET if reason == "budget" else NOT_AT_REST


def out_of_budget(terminal: dict | None) -> bool:
    terminal = terminal or {}
    return terminal.get("reason") == "budget" and int(terminal.get("passes_in_a_row") or 0) < _required(terminal)


def seed(metrics: dict | None, name: str | None = None) -> dict:
    terminal = terminal_of(metrics, name)
    refused = refusal_of(terminal)
    out = {"certified": refused is None, "reason": terminal.get("reason"),
           "passes_in_a_row": terminal.get("passes_in_a_row"), "passes_required": _required(terminal)}
    if refused is not None:
        out["refused"] = refused
        out["why"] = failures_of(terminal)[:4]
        if out_of_budget(terminal):
            out["out_of_budget"] = True
    return out


def chain_frozen(metrics: dict | None, stored: str) -> bool:
    rows = checks_of(metrics, stored)
    if len(rows) < FROZEN_CHECKS:
        return False
    for row in rows[-FROZEN_CHECKS:]:
        own = (((row.get("certificate") or {}).get("chains") or {}).get(str(stored))) or {}
        if ((own.get("activity") or {}).get("frozen")) is not True:
            return False
    return True


def chain(metrics: dict | None, stored: str) -> bool:
    if own_run(metrics, stored) is not None:
        return seed(metrics, stored)["certified"]
    if at_its_room(metrics, stored) is not None:
        return False
    if seed(metrics)["certified"]:
        return True
    return refusal_of(terminal_of(metrics)) != DEGREE_CAP and chain_frozen(metrics, stored)


def refused_block(found: list[dict], certified: int, total: int) -> dict:
    counts: dict[str, int] = {}
    for one in found:
        if one.get("refused"):
            counts[one["refused"]] = counts.get(one["refused"], 0) + 1
    first = max(counts, key=lambda code: (counts[code], -REFUSALS.index(code))) if counts else NOT_RECORDED
    ran_out = sum(1 for one in found if one.get("out_of_budget"))
    why = []
    for one in found:
        for failure in one.get("why") or []:
            if failure not in why and len(why) < 4:
                why.append(failure)
    return {"refused": first, "seeds": f"{certified} of {total}", "certified": certified, "of": total,
            "words": f"refused: {WORDS[first]} ({certified} of {total} seeds certified)",
            "ends": dict(sorted(counts.items())), "why": why, **({"out_of_budget": ran_out} if ran_out else {})}


def refused(block) -> bool:
    return isinstance(block, dict) and bool(block.get("refused"))


__all__ = ["AT_CEILING", "BUDGET", "COMPLETED", "CONTRACT", "DEGREE_CAP", "FROZEN", "NOT_AT_REST", "NOT_RECORDED",
           "PASSES_REQUIRED", "REFUSALS", "RULE", "WORDS", "at_its_room", "chain", "chain_alone", "chain_frozen", "checks_of", "own_run",
           "cut_alone", "failures_of", "read_alone", "refusal_of", "refused", "refused_block", "seed", "terminal_of"]
