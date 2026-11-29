# Security model

Pull requests here come from strangers, and the check must comment on them, so the `check`
workflow runs on `pull_request_target`: it runs with this repository's token, from the default
branch. The rule that keeps that safe is that **nothing from a pull request is ever executed**.

- **No PR code.** The workflow file, the checker and the problem files are checked out from the
  default branch. The PR head is never checked out (`actions/checkout` is given the default branch
  explicitly) and nothing from it is installed, imported or run.
- **The submission is data.** The PR's file list comes from the GitHub API. The single submission
  file is downloaded as a git blob by its sha through the API (`git/blobs/<sha>`, raw), capped at
  50 MB. The checker reads it as bytes: gzip is decompressed in a stream that stops at 50 MB
  (a gzip bomb is refused), then only digits and newlines are allowed, then it must be exactly n
  lines forming a permutation of 1..n.
- **Shape first.** `submission-shape` fails any PR that does more than add one
  `submissions/<id>/<login>-<yyyymmdd>.tour.gz` file, so a PR that edits `checker/`,
  `.github/`, `problems/` or `records.json` cannot pass. Even then, those edits are never run:
  if such a PR also contains a submission file, the default-branch checker measures it and the
  result names the checker's commit.
- **Least privilege.** The workflow default is `permissions: {}`. `submission-shape` gets
  `contents: read` and `pull-requests: read`; `tsp-check` gets `contents: read` (to read the
  blob); only the `comment` job, which runs no repository code, gets `pull-requests: write`.
  Checkouts do not persist credentials. No secrets are used anywhere.
- **No PR text in shells.** The PR author, body and file names reach scripts only through
  environment variables or JSON, never by `${{ }}` interpolation into a shell line. The optional
  `Agent:`/`Model:` credit lines are reduced to 80 plain characters before they are recorded.
- **Pinned inputs.** Instance files are verified against the sha256 in `problems/<id>/problem.json`
  after every download and cache restore. The instance cache is written only by `warm-cache.yml`
  on the default branch; GitHub gives `pull_request_target` runs read-only cache access. Actions are pinned to commit shas; Python dependencies are
  pinned in `checker/requirements.txt`.
- **Bounded runs.** One run per PR at a time (`concurrency: pr-<number>`, older runs cancelled),
  20 minutes at most for the check.

Records are not written by CI: a maintainer updates `records.json` by merging a PR.

To report a problem with this model, open a private security advisory on this repository.
