# One image definition for both teams.
# Dev builds the target "runtime", Data/ML builds the target "train".

# Both base images are pinned by digest: a tag can be moved to other content, a digest cannot.
# The tag stays in the line for the reader. Dependabot updates tag and digest together.

# uv installs the libraries and writes the lock file. It is needed only while building,
# so it is never copied into the images that run.
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

# Python, pinned once and used by the two stages below.
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS python-base

# --- tools: Python and uv. Only "make lock" builds this stage. It copies no project
# files, so the lock file can be written even when it does not exist. ---
FROM python-base AS tools
COPY --from=uv /uv /usr/local/bin/uv

# --- base: the libraries and a non-root user. Shared by both targets. ---
FROM python-base AS base


WORKDIR /app

# PYTHONUNBUFFERED: print log lines at once, so "docker logs" shows them as they happen
#   and nothing is lost if the container is killed.
# PYTHONDONTWRITEBYTECODE: do not write .pyc cache files. The container runs as a
#   non-root user that cannot write next to the code, and the files would only grow the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1


# Only the lock file first: this layer is rebuilt when a library changes,
# not every time the code changes.
# requirements.lock holds one exact version of every library. "make lock" writes it
# from requirements-local.txt, which gives ranges. The image is built from the lock only.
COPY requirements.lock ./

# uv is mounted for this one command and is not kept in the image.
# That makes each image about 60 MB smaller (measured: 405 MB before, 342 MB after).
# The download cache stays on the build machine between builds and never enters the image.
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    UV_LINK_MODE=copy uv pip install --system -r requirements.lock

# Not root. The two mount points belong to this user, so a new volume gets the right owner.
RUN useradd --uid 10001 --create-home app \
 && mkdir -p /app/data /model-store \
 && chown app:app /app/data /model-store
USER app


# --- runtime: Dev's image. The API, the worker, the analysis steps and the runner. ---
FROM base AS runtime
COPY services/ services/
COPY pipelines/ pipelines/
COPY scripts/ scripts/
COPY tests/ tests/
# Default command: one analysis run. Compose gives the API and the worker their own commands.
CMD ["python", "-m", "scripts.run_local"]

# --- train: Data/ML's image. The training example and the handoff tool, no API code. ---
FROM base AS train
COPY examples/ examples/
# The handoff tool: publish, and later the gate and the promotion.
COPY scripts/__init__.py scripts/handoff.py scripts/
COPY tests/test_model_lifecycle.py tests/
# Default command: train and evaluate as the run "latest".
# "make train RUN=<name>" writes to a folder of its own.
CMD ["python", "-m", "examples.model_lifecycle.train", "--output-dir", "/model-store/_runs/latest"]
