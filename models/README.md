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

`make promote` only changes two files here: the pointer, and the place of the version file.
A person then commits them and opens a pull request. That review is the approval.

## The shared model store

The model files are shared through GitHub Releases, under names such as `model-v1`.
A candidate is a pre-release there, a release is a full release.

```bash
make upload VERSION=v1                # send a candidate or a release to the shared store
make download VERSION=v1              # get it on another machine; the gate then checks it
make download VERSION=production      # the same, for the release that production uses
make mark-release                     # after a promotion: the pre-release becomes a release
```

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
| checks | every pull request | the training code still runs, and every candidate and the production release in the shared store still match Git |
| train | a person, by hand | this model passes the checks; it is uploaded as a candidate |
| promote | a person, in a pull request | the file in the store is still that model |
| release | CI, after the merge | the shared store marks the same release as Git |

To see every version that production used, and when: `git log -p models/production.env`.
To go back to an earlier release: `make download VERSION=<that version>` if this machine does
not have it, then `make promote VERSION=<that version>`, and a pull request as for any promotion.
