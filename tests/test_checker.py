import gzip
import json
import math
from pathlib import Path

import numpy as np
import pytest

from checker import check, tsp


def write_instance(path: Path, ewt: str, coords) -> Path:
    lines = [f"NAME : tiny", "TYPE : TSP", f"DIMENSION : {len(coords)}", f"EDGE_WEIGHT_TYPE : {ewt}", "NODE_COORD_SECTION"]
    lines += [f"{i + 1} {x} {y}" for i, (x, y) in enumerate(coords)]
    lines.append("EOF")
    path.write_text("\n".join(lines) + "\n")
    return path


def write_gz(path: Path, text: str) -> Path:
    path.write_bytes(gzip.compress(text.encode()))
    return path


# --- distance functions against hand-computed values ---------------------------------------


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ((0, 0), (3, 4), 5),  # exact
        ((0, 0), (1, 1), 1),  # 1.414 -> 1
        ((0, 0), (1, 2), 2),  # 2.236 -> 2
        ((0, 0), (2, 3), 4),  # 3.606 -> 4
        ((10, 10), (10, 10), 0),
        ((0, 0), (5, 5), 7),  # 7.071 -> 7
    ],
)
def test_euc_2d_hand_values(a, b, expected):
    assert tsp.euc_2d(np.array([a], float), np.array([b], float))[0] == expected


def test_euc_2d_rounds_half_up():
    assert tsp.euc_2d(np.array([[0.0, 0.0]]), np.array([[2.5, 0.0]]))[0] == 3


R = 6378388.0


@pytest.mark.parametrize(
    "a,b,expected",
    [
        # One degree of longitude on the equator: R * pi / 180 = 111323.87..., +1 then truncated.
        ((0.0, 0.0), (0.0, 1.0), 111324),
        # Pole to pole: R * pi = 20038296.88..., +1 then truncated.
        ((90.0, 0.0), (-90.0, 0.0), 20038297),
        # Same point: 0 + 1.
        ((45.0, 7.0), (45.0, 7.0), 1),
        # Antipodes on the equator.
        ((0.0, 0.0), (0.0, 180.0), 20038297),
    ],
)
def test_geom_hand_values(a, b, expected):
    assert tsp.geom(np.array([a]), np.array([b]))[0] == expected


def test_geom_matches_haversine_on_random_pairs():
    rng = np.random.default_rng(0)
    a = np.column_stack([rng.uniform(-90, 90, 500), rng.uniform(-180, 180, 500)])
    b = np.column_stack([rng.uniform(-90, 90, 500), rng.uniform(-180, 180, 500)])
    got = tsp.geom(a, b)
    for (la1, lo1), (la2, lo2), g in zip(a, b, got):
        p1, p2, dl = math.radians(la1), math.radians(la2), math.radians(lo2 - lo1)
        h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        d = 2 * R * math.asin(math.sqrt(h))
        assert abs(g - (d + 1)) <= 1.0


# --- whole tours on tiny instances ----------------------------------------------------------


@pytest.fixture
def square(tmp_path):
    # A 3x4 rectangle: perimeter tour 1-2-3-4 has length 14; the crossing tour 1-3-2-4 has 5+4+5+4=18.
    return tsp.read_instance(write_instance(tmp_path / "sq.tsp", "EUC_2D", [(0, 0), (3, 0), (3, 4), (0, 4)]))


def test_tiny_euc_tour_lengths(square, tmp_path):
    assert tsp.tour_length(square, tsp.read_tour(write_gz(tmp_path / "a.tour.gz", "1\n2\n3\n4\n"), 4)) == 14
    assert tsp.tour_length(square, tsp.read_tour(write_gz(tmp_path / "b.tour.gz", "1\n3\n2\n4\n"), 4)) == 18


def test_tiny_geom_tour_length(tmp_path):
    inst = tsp.read_instance(write_instance(tmp_path / "g.tsp", "GEOM", [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]))
    tour = tsp.read_tour(write_gz(tmp_path / "g.tour.gz", "1\n2\n3\n"), 3)
    # 0,0 -> 0,1: 111324. 0,1 -> 1,1: one degree of latitude, also 111324. 1,1 -> 0,0: hand haversine.
    p = math.radians(1.0)
    h = math.sin(p / 2) ** 2 + math.cos(0) * math.cos(p) * math.sin(p / 2) ** 2
    third = int(2 * R * math.asin(math.sqrt(h)) + 1.0)
    assert third == 157432  # 157431.73 + 1, truncated
    assert tsp.tour_length(inst, tour) == 111324 + 111324 + third


def test_plain_text_tour_and_crlf_accepted(square, tmp_path):
    p = tmp_path / "t.tour"
    p.write_bytes(b"4\r\n3\r\n2\r\n1")
    assert tsp.tour_length(square, tsp.read_tour(p, 4)) == 14


# --- invalid tours --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,message",
    [
        ("1\n2\n2\n4\n", "repeated"),  # duplicate (and so a missing city)
        ("1\n2\n3\n", "exactly 4 lines"),  # missing city / wrong count
        ("1\n2\n3\n4\n5\n", "exactly 4 lines"),  # n+1 lines
        ("1\n2\n3\n5\n", "outside 1..4"),
        ("0\n1\n2\n3\n", "outside 1..4"),
        ("1\n2\n3.0\n4\n", "only digits"),  # non-integer
        ("1\n2\n-3\n4\n", "only digits"),
        ("1\n2\nx\n4\n", "only digits"),
        ("1\n2\n 3\n4\n", "only digits"),
        ("1\n2\n\n3\n4\n", "exactly 4 lines"),
        ("1\n2\n3\n\n", "empty line"),
        ("1\n2\n3\n00004\n", "not a city index"),
        ("", "exactly 4 lines"),
    ],
)
def test_invalid_tours_refused(text, message, tmp_path):
    with pytest.raises(tsp.TourError, match=message):
        tsp.read_tour(write_gz(tmp_path / "bad.tour.gz", text), 4)


def test_huge_plain_file_refused_before_parsing(tmp_path):
    p = tmp_path / "huge.tour"
    with open(p, "wb") as f:
        f.truncate(tsp.MAX_TOUR_BYTES + 1)  # sparse; never read
    with pytest.raises(tsp.TourError, match="limit"):
        tsp.read_tour(p, 4)


def test_gzip_bomb_refused(tmp_path):
    p = tmp_path / "bomb.tour.gz"
    with open(p, "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb") as gz:
            block = b"1\n" * (1 << 20)
            for _ in range(40):  # 80 MiB uncompressed, ~80 KB compressed
                gz.write(block)
    assert p.stat().st_size < 1_000_000
    with pytest.raises(tsp.TourError, match="decompresses to more than"):
        tsp.read_tour(p, 4)


def test_corrupt_and_truncated_gzip_refused(tmp_path):
    good = gzip.compress(b"1\n2\n3\n4\n")
    (tmp_path / "trunc.gz").write_bytes(good[:-6])
    with pytest.raises(tsp.TourError):
        tsp.read_tour(tmp_path / "trunc.gz", 4)
    (tmp_path / "junk.gz").write_bytes(b"\x1f\x8b" + b"junk" * 10)
    with pytest.raises(tsp.TourError):
        tsp.read_tour(tmp_path / "junk.gz", 4)


def test_instance_hash_checked(tmp_path):
    p = write_instance(tmp_path / "sq.tsp", "EUC_2D", [(0, 0), (3, 0), (3, 4), (0, 4)])
    with pytest.raises(tsp.InstanceError, match="sha256"):
        tsp.read_instance(p, "0" * 64)


# --- the CLI end to end ---------------------------------------------------------------------


def test_check_cli_json(tmp_path, capsys):
    inst = write_instance(tmp_path / "sq.tsp", "EUC_2D", [(0, 0), (3, 0), (3, 4), (0, 4)])
    pdir = tmp_path / "problems" / "sq"
    pdir.mkdir(parents=True)
    (pdir / "problem.json").write_text(
        json.dumps({"id": "sq", "n": 4, "edge_weight_type": "EUC_2D", "sha256": tsp.sha256_of(inst), "bound": {"length": 14}})
    )
    records = tmp_path / "records.json"
    records.write_text(json.dumps({"sq": {"length": 18}}))
    tour = write_gz(tmp_path / "t.tour.gz", "1\n2\n3\n4\n")
    assert check.main(["--problem", str(pdir), "--instance", str(inst), "--tour", str(tour), "--records", str(records)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert {k: out[k] for k in ("problem", "n", "length", "record", "bound", "gap", "beats_record")} == {
        "problem": "sq", "n": 4, "length": 14, "record": 18, "bound": 14, "gap": 0, "beats_record": True,
    }
    bad = write_gz(tmp_path / "bad.tour.gz", "1\n1\n3\n4\n")
    assert check.main(["--problem", str(pdir), "--instance", str(inst), "--tour", str(bad), "--records", str(records)]) == 1
    assert json.loads(capsys.readouterr().out)["valid"] is False


def test_repo_problem_files_are_consistent():
    root = Path(__file__).resolve().parent.parent
    records = json.loads((root / "records.json").read_text())
    for pj in (root / "problems").glob("*/problem.json"):
        p = json.loads(pj.read_text())
        assert p["id"] == pj.parent.name
        assert p["edge_weight_type"] in tsp.DISTANCES
        assert len(p["sha256"]) == 64
        assert records[p["id"]]["length"] >= p["bound"]["length"]
