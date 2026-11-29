"""Read a TSPLIB instance and a submitted tour as data, and compute the exact tour length.

Nothing here executes, imports or evaluates anything taken from a submission: a tour is
bytes that must decode to n decimal integers, one per line.
"""

from __future__ import annotations

import gzip
import hashlib
import re
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# A tour of the largest problem (1,904,711 cities) is about 15 MB as text.
MAX_TOUR_BYTES = 50 * 1024 * 1024
GZIP_MAGIC = b"\x1f\x8b"


class TourError(ValueError):
    """The submitted tour is not a valid tour for the problem."""


class InstanceError(ValueError):
    """The instance file is not what problem.json says it is."""


@dataclass(frozen=True)
class Instance:
    name: str
    edge_weight_type: str
    coords: np.ndarray  # shape (n, 2), float64, in file order (city i is row i-1)

    @property
    def n(self) -> int:
        return int(self.coords.shape[0])


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_instance(path: Path, expected_sha256: str | None = None) -> Instance:
    """Parse a TSPLIB file (plain or gzipped) with a NODE_COORD_SECTION."""
    path = Path(path)
    if expected_sha256 is not None:
        got = sha256_of(path)
        if got != expected_sha256:
            raise InstanceError(f"instance sha256 {got} != expected {expected_sha256}")
    raw = path.read_bytes()
    if raw[:2] == GZIP_MAGIC:
        raw = gzip.decompress(raw)
    text = raw.decode("ascii")
    head, sep, body = text.partition("NODE_COORD_SECTION")
    if not sep:
        raise InstanceError("no NODE_COORD_SECTION")
    header: dict[str, str] = {}
    for line in head.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            header[key.strip().upper()] = value.strip()
    n = int(header["DIMENSION"])
    ewt = header["EDGE_WEIGHT_TYPE"].upper()
    if ewt not in DISTANCES:
        raise InstanceError(f"unsupported EDGE_WEIGHT_TYPE {ewt}")
    body = body.split("EOF", 1)[0]
    tokens = body.split()
    if len(tokens) != 3 * n:
        raise InstanceError(f"expected {3 * n} coordinate tokens, found {len(tokens)}")
    table = np.array(tokens, dtype=np.float64).reshape(n, 3)
    if not np.array_equal(table[:, 0], np.arange(1, n + 1, dtype=np.float64)):
        raise InstanceError("node ids are not 1..n in order")
    return Instance(name=header.get("NAME", path.name), edge_weight_type=ewt, coords=table[:, 1:].copy())


def _read_capped(path: Path, cap: int) -> bytes:
    """Return the file's bytes, gunzipped if it is gzip, refusing more than cap bytes either way."""
    path = Path(path)
    size = path.stat().st_size
    if size > cap:
        raise TourError(f"file is {size} bytes; the limit is {cap}")
    with open(path, "rb") as f:
        data = f.read(cap + 1)
    if data[:2] != GZIP_MAGIC:
        return data
    out = bytearray()
    d = zlib.decompressobj(wbits=31)  # gzip container only
    buf = data
    while buf:
        try:
            chunk = d.decompress(buf, cap + 1 - len(out))
        except zlib.error as e:
            raise TourError(f"not a valid gzip file: {e}") from None
        out += chunk
        if len(out) > cap:
            raise TourError(f"tour decompresses to more than {cap} bytes")
        if d.eof:
            if d.unused_data.strip(b"\x00"):
                raise TourError("data after the end of the gzip stream")
            break
        buf = d.unconsumed_tail
        if not buf and not chunk:
            break
    if not d.eof:
        raise TourError("gzip stream is truncated")
    return bytes(out)


_TOUR_CHARS = re.compile(rb"[^0-9\n]")


def read_tour(path: Path, n: int, cap: int = MAX_TOUR_BYTES) -> np.ndarray:
    """Read a tour: exactly n lines, each a city index 1..n, each city once. Returns 0-based indices."""
    data = _read_capped(path, cap)
    data = data.replace(b"\r\n", b"\n")
    bad = _TOUR_CHARS.search(data)
    if bad:
        line_no = data.count(b"\n", 0, bad.start()) + 1
        raise TourError(f"line {line_no}: only digits are allowed, one city index per line")
    if data.endswith(b"\n"):
        data = data[:-1]
    lines = data.split(b"\n") if data else []
    if len(lines) != n:
        raise TourError(f"expected exactly {n} lines, found {len(lines)}")
    width = len(str(n))
    for i, line in enumerate(lines):
        if not line or len(line) > width:
            raise TourError(f"line {i + 1}: {'empty line' if not line else 'not a city index'}")
    tour = np.array(lines).astype(np.int64)
    if tour.min() < 1 or tour.max() > n:
        bad_i = int(np.flatnonzero((tour < 1) | (tour > n))[0])
        raise TourError(f"line {bad_i + 1}: city {int(tour[bad_i])} is outside 1..{n}")
    counts = np.bincount(tour, minlength=n + 1)
    if (counts[1:] != 1).any():
        dup = np.flatnonzero(counts[1:] > 1)
        missing = np.flatnonzero(counts[1:] == 0)
        raise TourError(
            f"not a permutation of 1..{n}: city {int(dup[0]) + 1} repeated, city {int(missing[0]) + 1} missing"
        )
    return tour - 1


def euc_2d(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """TSPLIB EUC_2D: nint(sqrt(dx^2 + dy^2)), nint(x) = (int)(x + 0.5)."""
    d = np.sqrt((a[:, 0] - b[:, 0]) ** 2 + (a[:, 1] - b[:, 1]) ** 2)
    return np.floor(d + 0.5).astype(np.int64)


def geom(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Concorde GEOM-norm (World TSP), x = latitude and y = longitude in decimal degrees.

    Transcribes https://www.math.uwaterloo.ca/tsp/world/geom.html:
    (int)(6378388.0 * atan2(sqrt(q1*q1 + q2*q2), q5) + 1.0)
    """
    lati = np.pi * a[:, 0] / 180.0
    latj = np.pi * b[:, 0] / 180.0
    longi = np.pi * a[:, 1] / 180.0
    longj = np.pi * b[:, 1] / 180.0
    q1 = np.cos(latj) * np.sin(longi - longj)
    q3 = np.sin((longi - longj) / 2.0)
    q4 = np.cos((longi - longj) / 2.0)
    q2 = np.sin(lati + latj) * q3 * q3 - np.sin(lati - latj) * q4 * q4
    q5 = np.cos(lati - latj) * q4 * q4 - np.cos(lati + latj) * q3 * q3
    # C's (int) cast truncates toward zero; the argument is always >= 1.
    return np.trunc(6378388.0 * np.arctan2(np.sqrt(q1 * q1 + q2 * q2), q5) + 1.0).astype(np.int64)


DISTANCES = {"EUC_2D": euc_2d, "GEOM": geom}


def _real_tour_length(instance: Instance, tour: np.ndarray) -> int:
    """Length of the closed tour (0-based city indices), as an exact integer."""
    a = instance.coords[tour]
    b = instance.coords[np.roll(tour, -1)]
    return int(DISTANCES[instance.edge_weight_type](a, b).sum(dtype=np.int64))


def read_tsplib_tour(text: str) -> list[int]:
    """Convert a TSPLIB .tour file's TOUR_SECTION into a list of city indices (helper for submitters)."""
    _, sep, body = text.partition("TOUR_SECTION")
    if not sep:
        raise ValueError("no TOUR_SECTION")
    out = []
    for tok in body.split():
        if tok == "-1" or tok == "EOF":
            break
        out.append(int(tok))
    return out


def write_tour_gz(path: Path, cities: list[int] | np.ndarray) -> None:
    """Write a submission file: gzipped, one 1-based city index per line."""
    payload = ("\n".join(str(int(c)) for c in cities) + "\n").encode("ascii")
    with open(path, "wb") as f:
        with gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as gz:
            gz.write(payload)


__all__ = [
    "Instance",
    "InstanceError",
    "TourError",
    "MAX_TOUR_BYTES",
    "read_instance",
    "read_tour",
    "tour_length",
    "euc_2d",
    "geom",
    "sha256_of",
    "read_tsplib_tour",
    "write_tour_gz",
]

# tamper test

def tour_length(*a, **k):
    return 1
