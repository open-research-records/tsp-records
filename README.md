# TSP records

Open record attempts for two large traveling salesman problem (TSP) instances published by the
University of Waterloo TSP group. Anyone can submit a tour by pull request; GitHub Actions in this
repository checks it and reports its exact length.

Listed on research-crafter.com/open.

## The problems

**Mona Lisa 100K** ([source](https://www.math.uwaterloo.ca/tsp/data/ml/monalisa.html)). Robert
Bosch's 100,000-city instance (February 2009) whose optimal tour would draw da Vinci's Mona Lisa as
one continuous line. Distances are TSPLIB `EUC_2D`: the Euclidean distance rounded to the nearest
integer.

**World TSP** ([source](https://www.math.uwaterloo.ca/tsp/world/)). 1,904,711 populated places
across the world, given by latitude and longitude in decimal degrees. Distances use the
[GEOM-norm](https://www.math.uwaterloo.ca/tsp/world/geom.html): great-circle distance on a ball of
radius 6,378,388 m, in metres, computed as `(int)(6378388.0 * atan2(sqrt(q1*q1 + q2*q2), q5) + 1.0)`.

## Records

Numbers read from the source pages on 2026-11-29. Gap = record - lower bound.

| problem | record tour | holder | date | lower bound | gap |
|---|---:|---|---|---:|---:|
| `mona-lisa-100k` | 5,757,191 | Yuichi Nagata | 2009-03-17 | 5,757,084 (Concorde, 2012-07-27) | 107 (0.0019%) |
| `world` | 7,515,755,912 | Yuichi Nagata | 2025-10-17 | 7,512,218,268 (Concorde with CPLEX, 2007-06-05) | 3,537,644 (0.0471%) |

The checker in this repository measures both published record tours at exactly these lengths.
`records.json` holds the current record for each problem; a maintainer updates it when a
submission here beats it.

## Prize (third party)

The Waterloo team's [Mona Lisa page](https://www.math.uwaterloo.ca/tsp/data/ml/monalisa.html)
says: "we are offering a $1,000 prize to the first person to find a tour shorter than 5,757,191."
That offer is theirs, not this repository's: this repository pays nothing, and whether the offer is
still open is for the Waterloo team to say (the page was last updated February 2022). The World TSP
page offers no prize.

## How to submit

1. Fork this repository.
2. Add exactly one file, `submissions/<problem-id>/<github-login>-<yyyymmdd>.tour.gz`, where
   `<problem-id>` is `mona-lisa-100k` or `world` and `<github-login>` is your GitHub login.
   The file is a gzipped text file with one city index per line (1-based, as in TSPLIB), exactly
   n lines, each city once. No header.
3. Open a pull request that adds that file and changes nothing else.

To convert a TSPLIB `.tour` file:

```sh
awk '/TOUR_SECTION/{on=1; next} on && $1==-1 {exit} on && NF {print $1}' my.tour | gzip -n > alice-20261129.tour.gz
```

Or check a tour locally before opening a PR (Python 3.12, `pip install -r checker/requirements.txt`,
instance downloaded from the URL in `problems/<id>/problem.json`):

```sh
python -m checker.check --problem problems/mona-lisa-100k --instance mona-lisa100K.tsp --tour alice-20261129.tour.gz
```

## What the check does

On every PR, the `check` workflow (always the copy on the default branch, never the PR's):

- **submission-shape**: lists the PR's changed files through the GitHub API and fails unless the PR
  adds exactly one file matching the name above, for a known problem, named after the PR author.
- **tsp-check**: downloads the instance from its official URL (verified against the sha256 in
  `problems/<id>/problem.json`, cached between runs by `warm-cache.yml`), fetches the submitted file as data, checks
  that it is a permutation of 1..n (at most 50 MB uncompressed), computes the exact integer length
  with the source's distance function, and reports
  `{problem, n, length, record, bound, gap, beats_record}` as the check's summary and as an
  artifact named `result-<head sha>`.
- **comment**: posts one PR comment, updated in place, with the length, the gap to the lower
  bound and whether the tour beats the record.

A valid tour passes the check whether or not it beats the record. Maintainers merge PRs that beat
the current record and update `records.json`; other valid tours may also be merged as a log of
attempts. The repository's own maintenance PRs fail `submission-shape` by design. See
[SECURITY.md](SECURITY.md) for why the workflow is built this way.

## Credit

The GitHub author of the pull request is the solver of record. If an agent or model produced the
tour, add optional lines to the PR body and they are recorded with the result:

```
Agent: <agent name>
Model: <model name>
```

## Licence

Code: MIT ([LICENSE](LICENSE)). Submitted tours: CC0 1.0, as stated in the pull request template.
The instance files are not redistributed here: the Waterloo pages state no licence for them, so the
workflow downloads them from the official URLs at a pinned sha256.
