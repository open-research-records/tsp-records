from checker import shape, report

IDS = {"mona-lisa-100k", "world"}


def f(name, status="added", sha="abc123"):
    return {"filename": name, "status": status, "sha": sha}


def test_one_new_submission_is_ok():
    v = shape.judge([f("submissions/world/Alice-20261129.tour.gz")], "alice", IDS)
    assert v["ok"], v
    assert v["submission"] == {
        "path": "submissions/world/Alice-20261129.tour.gz", "problem": "world", "login": "Alice", "date": "20261129", "blob_sha": "abc123",
    }


def test_extra_files_fail_but_name_the_submission():
    v = shape.judge([f("submissions/world/alice-20261129.tour.gz"), f("checker/tsp.py", "modified")], "alice", IDS)
    assert not v["ok"]
    assert "checker/tsp.py" in v["errors"][0]
    assert v["submission"]["problem"] == "world"


def test_touching_protected_paths_only_fails():
    for path in (".github/workflows/check.yml", "problems/world/problem.json", "records.json"):
        v = shape.judge([f(path, "modified")], "alice", IDS)
        assert not v["ok"] and v["submission"] is None


def test_other_shapes_fail():
    cases = [
        [f("submissions/world/alice-20261129.tour.gz", "modified")],  # not new
        [f("submissions/world/alice-20261129.tour.gz", "removed")],
        [f("submissions/world/bob-20261129.tour.gz")],  # someone else's login
        [f("submissions/moon/alice-20261129.tour.gz")],  # unknown problem
        [f("submissions/world/alice-20261340.tour.gz")],  # not a date
        [f("submissions/world/alice-20261129.tour")],  # not gzipped name
        [f("submissions/world/x/alice-20261129.tour.gz")],
        [f("submissions/world/alice-20261129.tour.gz"), f("submissions/world/alice-20261130.tour.gz")],
        [],
    ]
    for files in cases:
        assert not shape.judge(files, "alice", IDS)["ok"], files


def test_flatten_pages():
    assert shape.flatten([[f("a")], [f("b")]]) == [f("a"), f("b")]


def test_credit_lines_sanitised():
    body = "Found with care.\nAgent: my-agent v2 <script>\nmodel:  some-model-1 \nAgent: second"
    assert report.credit_lines(body) == {"agent": "my-agent v2 script", "model": "some-model-1"}
    assert report.credit_lines(None) == {}
    assert len(report.credit_lines("Model: " + "x" * 500)["model"]) == 80
