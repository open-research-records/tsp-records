"""Check one tour against one problem and print the result as JSON.

    python -m checker.check --problem problems/mona-lisa-100k --instance mona-lisa100K.tsp --tour t.tour.gz

Exit status 0: the tour is valid (whether or not it beats the record). 1: invalid tour.
2: the instance or problem files are wrong (a maintainer problem, not the submitter's).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import tsp

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_problem(problem_dir: Path) -> dict:
    return json.loads((Path(problem_dir) / "problem.json").read_text())


def current_record(problem_id: str, records_path: Path) -> dict:
    return json.loads(Path(records_path).read_text())[problem_id]


def check(problem_dir: Path, instance_path: Path, tour_path: Path, records_path: Path) -> tuple[int, dict]:
    problem = load_problem(problem_dir)
    pid = problem["id"]
    record = current_record(pid, records_path)
    bound = problem["bound"]["length"]
    result: dict = {"problem": pid, "n": problem["n"], "record": record["length"], "bound": bound}
    t0 = time.perf_counter()
    try:
        instance = tsp.read_instance(instance_path, problem["sha256"])
        if instance.n != problem["n"] or instance.edge_weight_type != problem["edge_weight_type"]:
            raise tsp.InstanceError("instance does not match problem.json")
    except (tsp.InstanceError, KeyError, ValueError) as e:
        result.update(valid=False, error=f"instance: {e}")
        return 2, result
    t1 = time.perf_counter()
    try:
        tour = tsp.read_tour(tour_path, instance.n)
    except tsp.TourError as e:
        result.update(valid=False, error=str(e))
        return 1, result
    t2 = time.perf_counter()
    length = tsp.tour_length(instance, tour)
    t3 = time.perf_counter()
    result.update(
        valid=True,
        length=length,
        gap=length - bound,
        gap_percent=round(100.0 * (length - bound) / bound, 6),
        beats_record=length < record["length"],
        seconds={"instance": round(t1 - t0, 2), "tour": round(t2 - t1, 2), "length": round(t3 - t2, 2)},
    )
    return 0, result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--problem", required=True, type=Path, help="problems/<id> directory")
    p.add_argument("--instance", required=True, type=Path, help="the downloaded instance file")
    p.add_argument("--tour", required=True, type=Path, help="the tour (.tour.gz or plain text)")
    p.add_argument("--records", type=Path, default=REPO_ROOT / "records.json")
    p.add_argument("--out", type=Path, help="also write the JSON here")
    a = p.parse_args(argv)
    code, result = check(a.problem, a.instance, a.tour, a.records)
    text = json.dumps(result, indent=2)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
