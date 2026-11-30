# Model versions

The model files themselves are not in Git. They live in the model store.
This folder holds only small text files that describe them.

A model goes through four states. Where its file is says which state it is in.

| State | Meaning | Where |
|---|---|---|
| run | trained, not checked | the model store only, under `_runs/<run>` |
| candidate | passed the checks, fit for use | `candidates/<version>.json` |
| release | was selected for production | `releases/<version>.json` |
| production | the release that runs now | `production.env` names it |

A version has one file. When it is promoted, the file moves from `candidates/` to `releases/`,
so the two folders can never disagree about a version.

```bash
make train RUN=exp-1                  # a run
make publish VERSION=v1 RUN=exp-1     # a candidate, only if it passes the checks
make promote VERSION=v1               # a release, and the one production uses
make verify MODEL=production          # run the analysis with it and check the digest
```

To see every version that production used, and when: `git log -p models/production.env`.
To go back to an earlier release: `make promote VERSION=<that version>`.
