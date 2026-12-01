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
make publish VERSION=v3 RUN=exp-1     # a candidate, only if it passes the checks
make promote VERSION=v3               # a release, and the one production uses
make verify MODEL=production          # run the analysis with it and check the digest
```

The version name must be new. `v1` and `v2` are releases already, and a version never
changes, so `make publish VERSION=v1` is refused.

`make promote` only changes two files here: the pointer, and the place of the version file.
A person then commits them and opens a pull request. That review is the approval.

The commands above are the flow on one machine. For a version that goes to production, the
model must also be in the shared store, or CI cannot download it and the pull request fails:

1. Start the `train` job of `ci-data-ml` from the Actions tab, with a run name and a version.
   It trains, publishes, and uploads the model as a candidate.
2. Take the candidate file from the artifacts of that run, and open a pull request with it.
3. `make download VERSION=<version>`, then `make promote VERSION=<version>`, and a second
   pull request with the pointer and the moved version file.

## The shared model store

The model files are shared through GitHub Releases, under names such as `model-v1`.
A candidate is a pre-release there, a release is a full release.

Only CI writes to the shared store. The `train` job uploads a candidate, and the `release` job
marks the production release after a promotion is merged. There is no `make` target for
these two, so nobody uploads a model from a laptop by mistake. People only download:

```bash
make download VERSION=v1              # the gate checks it first; only then it enters the store
make download VERSION=production      # the same, for the release that production uses
make download VERSION=v1 FROM=<dir>   # the same, from files that were saved by hand
```

`make download` uses `gh`, the GitHub CLI. If `gh` is missing, not logged in, or has no access,
the command says which one, and how to get the files by hand.

Everything works without the shared store on one machine. It is needed only to move a model
to another machine, such as a CI runner.

## The flow

A solid arrow starts the next step at once. A dashed arrow means a person decides when.
CI checks; a person decides. Nothing reaches production by itself.

```mermaid
flowchart TD
    code["Pull request with training code"]
    checks["ci-data-ml / checks<br>unit tests and a short training run"]
    train["ci-data-ml / train<br>started by hand: train, check, publish"]
    candidate["Candidate<br>models/candidates/v1.json"]
    promote["make promote VERSION=v1<br>then a person opens a pull request"]
    release["Release<br>models/releases/v1.json"]
    production["Production<br>models/production.env names v1"]

    code -->|at once| checks
    checks -.->|a person decides| train
    train -->|only if the checks pass| candidate
    candidate -.->|a person decides| promote
    promote -->|the gate passes| release
    release -.->|a person merges| production
```

| Step | Who starts it | What it proves |
|---|---|---|
| checks | every pull request that touches Data/ML paths | the training code still runs, and every candidate and the production release in the shared store still match Git |
| train | a person, by hand | this model passes the checks; it is uploaded as a candidate |
| promote | a person, in a pull request | the file in the store is still that model |
| release | CI, after the merge | the shared store marks the same release as Git |

To see every version that production used, and when: `git log -p models/production.env`.
To go back to an earlier release: `make download VERSION=<that version>` if this machine does
not have it, then `make promote VERSION=<that version>`, and a pull request as for any promotion.
