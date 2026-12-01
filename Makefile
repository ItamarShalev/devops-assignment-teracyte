# Every command of the project is defined here, once.
# People and CI run the same names. Run "make help" for the list.

# ---- Settings from outside: checked by make itself, before anything else ----

# A setting given on the command line is read by make before any shell sees it, and make
# would run a "$(shell ...)" that is written inside it. So a "$" in one of these settings
# stops make here. "value" gives the text as it was typed, without running it.
GIVEN := VERSION RUN MODEL EXPERIMENT OWNER FROM MAX_MSE API_PORT
$(foreach n,$(GIVEN),$(if $(findstring $$,$(value $n)),$(error $n must not contain "$$")))

# ---- Settings. Each one can be changed from the command line: make smoke API_PORT=9000 ----

RUNTIME_IMAGE ?= teracyte-runtime
TRAIN_IMAGE   ?= teracyte-train
TOOLS_IMAGE   ?= teracyte-tools
# The experiment that "analysis" writes and "smoke" reads.
EXPERIMENT ?= demo-local
# Who runs an experiment: the login name, so nobody types it. People share the databases,
# and an experiment id belongs to who used it first. Exported for the name check.
OWNER ?= $(shell id -un)
export OWNER
# The host port of the API. Compose reads the same variable, so it is exported.
API_PORT ?= 8000
export API_PORT

API_URL := http://127.0.0.1:$(API_PORT)
COMPOSE := docker compose
# One-shot commands run in the analysis service: same image, same data volume.
IN_ANALYSIS := $(COMPOSE) run --rm analysis
PYTEST := python -m pytest -q -p no:cacheprovider
# MODEL=production or MODEL=v1 makes the analysis and the verifier use that version.
# Empty: Dev's fixture.
MODEL_FLAG := $(if $(MODEL),--model $(MODEL))
# ARGS="..." adds flags of the tool itself to the end of its command, for the rare case
# that has no setting here. It is free text typed by a person on the command line.
# ":=" and not "?=": a variable named ARGS in somebody's shell is not picked up.
ARGS :=
# A digest that no real file has. "verify-fail" uses it as the expected value.
WRONG_SHA256 := 0000000000000000000000000000000000000000000000000000000000000000

# ---- Safe names ----

# VERSION, RUN, MODEL and EXPERIMENT become parts of paths and of command lines, so only
# simple names are allowed: the same rule as check_name in scripts/handoff.py.
# The check reads the values from the environment and never pastes them into a command,
# so the shell cannot run a value such as "a;id". Make syntax, a "$", is stopped at the
# top of this file. It is the first step of every target that uses one of these names.
.PHONY: check-names
check-names:
	@for name in VERSION RUN MODEL EXPERIMENT WANTED; do \
		case "$$(printenv "$$name")" in \
			*[!A-Za-z0-9._-]*|[!A-Za-z0-9]*) \
				echo "invalid $$name: use only letters, digits, dot, dash and underscore"; \
				exit 1;; \
		esac; \
	done
	@case "$$MAX_MSE" in \
		*[!0-9.eE+-]*) echo "invalid MAX_MSE: use a number such as 0.001"; exit 1;; \
	esac
	@case "$$API_PORT" in \
		""|*[!0-9]*) echo "invalid API_PORT: use a number such as 8000"; exit 1;; \
	esac

# The owner is a login name, and a login name may start with an underscore, so it has its
# own check. Only the target that passes an owner to the runner uses it.
.PHONY: check-owner
check-owner:
	@case "$$OWNER" in \
		""|*[!A-Za-z0-9._-]*) echo "invalid OWNER: use a simple name, such as dana"; exit 1;; \
	esac

# ---- Help ----

# The list is built from this file, so it cannot go out of date:
#   "# ---- Title ----" starts a group, "## text" after a target is its one-line description,
#   and "#? text" lines right above a target are its settings and an example.
# "help" prints one line per command. "help-all" adds the "#?" lines.
define HELP_PROGRAM
/^# ---- / { gsub(/^# -+ | -+$$/, ""); group = $$0; next }
/^#\? /    { notes[++count] = substr($$0, 4); next }
/^[a-z-]+:.*## / {
	if (group != "") { printf "\n%s\n", group; group = "" }
	printf "  %-16s %s\n", $$1, $$2
	if (all) for (i = 1; i <= count; i++) printf "  %-16s   %s\n", "", notes[i]
}
{ count = 0 }
endef
export HELP_PROGRAM
HELP := awk -F ':.*\#\# '

.PHONY: help help-all
help: ## List the commands, one line each
	@$(HELP) "$$HELP_PROGRAM" $(MAKEFILE_LIST)
	@printf '\n%s\n' 'The settings and an example of every command: make help-all'

help-all: ## List the commands, each with its settings and an example
	@$(HELP) -v all=1 "$$HELP_PROGRAM" $(MAKEFILE_LIST)
	@printf '\n%s\n' 'Every setting is given as NAME=value after the command.'
	@printf '%s\n' 'To see the plain commands of a target without running them: make -n <target>'

# ---- Images and unit tests ----

# Rule: every target that runs code builds its image first. With the Docker cache that costs
# less than a second when nothing changed, and old code can never run by mistake.

.PHONY: build build-dev build-ml test test-dev test-ml
#? e.g. make build
build: build-dev build-ml ## Build both images

build-dev: ## Build Dev's image: API, worker, analysis
	docker build --target runtime --tag $(RUNTIME_IMAGE) .

build-ml: ## Build Data/ML's image: training
	docker build --target train --tag $(TRAIN_IMAGE) .

#? e.g. make test
test: test-dev test-ml ## Run all tests

test-dev: build-dev ## Run Dev's tests inside the runtime image
	docker run --rm $(RUNTIME_IMAGE) $(PYTEST) \
		tests/test_starter.py tests/test_aggregation.py tests/test_resume.py

test-ml: build-ml ## Run the Data/ML tests inside the train image
	docker run --rm $(TRAIN_IMAGE) $(PYTEST) tests/test_model_lifecycle.py

# ---- Dependencies ----

.PHONY: lock lock-check
#? e.g. make lock      (run it after changing a requirement file)
lock: ## Write requirements.lock: the exact versions that both images install
	# The "tools" stage has only Python and uv, the same ones the images use.
	# It copies no project files, so this works even when the lock is missing.
	docker build --target tools --tag $(TOOLS_IMAGE) .
	# An existing lock is kept: only what the requirement files changed is resolved again.
	docker run --rm --user $$(id -u):$$(id -g) --env HOME=/tmp \
		--volume "$(CURDIR)":/src --workdir /src $(TOOLS_IMAGE) \
		uv pip compile --no-cache --quiet requirements-local.txt \
		--output-file requirements.lock

lock-check: lock ## Fail if requirements.lock no longer matches the requirement files
	git diff --exit-code requirements.lock

# ---- Run the services and one analysis ----

.PHONY: up down fixtures analysis smoke
#? API_PORT=<port>    host port of the API (default: 8000)
#? e.g. make up API_PORT=9000
up: check-names ## Start the databases, the API and the worker, and wait until all are healthy
	$(COMPOSE) up --detach --build --wait

down: ## Stop everything. The data volume is kept
	$(COMPOSE) --profile jobs down

fixtures: build-dev ## Generate the five test images and the mock model, inside a container
	$(IN_ANALYSIS) python -m scripts.generate_mock_data

#? EXPERIMENT=<id>    name of the run (default: demo-local)
#? MODEL=<version>    a published version or "production" (default: Dev's fixture)
#? OWNER=<name>       default: your login name; an id of another owner is refused
#? ARGS="<flags>"     more flags for scripts.run_local, such as --resume
#? e.g. make analysis EXPERIMENT=run-7 MODEL=production
#? e.g. make analysis EXPERIMENT=run-7 ARGS="--resume"
analysis: check-names check-owner build-dev ## Run the analysis once
	$(IN_ANALYSIS) python -m scripts.run_local --experiment-id $(EXPERIMENT) --owner $(OWNER) \
		$(MODEL_FLAG) $(ARGS)

#? EXPERIMENT=<id>    the run to read (default: demo-local)
#? API_PORT=<port>    host port of the API (default: 8000)
#? e.g. make smoke EXPERIMENT=run-7
smoke: check-names ## Check the API results and a Celery export of one run
	curl --fail --silent $(API_URL)/experiments/$(EXPERIMENT)/results
	@echo
	# Remove an old report first, so the file found below was written by this export.
	$(COMPOSE) exec -T worker rm -f data/objects/reports/$(EXPERIMENT).json
	curl --fail --silent -X POST $(API_URL)/experiments/$(EXPERIMENT)/exports
	@echo
	# Poll for the report, up to 30 seconds.
	for attempt in $$(seq 1 30); do \
		$(COMPOSE) exec -T worker test -s data/objects/reports/$(EXPERIMENT).json && break; \
		sleep 1; \
	done
	$(COMPOSE) exec -T worker test -s data/objects/reports/$(EXPERIMENT).json
	$(COMPOSE) logs --tail 3 worker

# ---- Failure recovery (optional task) ----

.PHONY: recover
#? e.g. make recover
recover: build-dev ## Kill an analysis before it marks completion, then retry and verify
	$(IN_ANALYSIS) python -m tests.recovery_demo

# ---- Verify an experiment ----

.PHONY: verify verify-fail verify-timeout
#? MODEL=<version>    a published version or "production" (default: Dev's fixture)
#? ARGS="<flags>"     more flags for tests.e2e_verify, such as --timeout <seconds>
#? e.g. make verify MODEL=production
#? e.g. make verify ARGS="--timeout 60"
verify: check-names build-dev ## Run one analysis and verify its results in PostgreSQL and MongoDB
	$(IN_ANALYSIS) python -m tests.e2e_verify $(MODEL_FLAG) $(ARGS)

verify-fail: check-names build-dev ## Prove the check can fail: a wrong digest must exit with 1
	$(IN_ANALYSIS) python -m tests.e2e_verify $(MODEL_FLAG) --expected-sha256 $(WRONG_SHA256); \
	code=$$?; echo "exit code: $$code"; test $$code -eq 1

verify-timeout: check-names build-dev ## Prove the time limit works: one second must exit with 3
	$(IN_ANALYSIS) python -m tests.e2e_verify $(MODEL_FLAG) --timeout 1; \
	code=$$?; echo "exit code: $$code"; test $$code -eq 3

# ---- Model handoff ----

# Runs the handoff tool in the train image. Only that image can write to the model store.
# The image is built by "build-ml", as a separate command. If the same command built and ran,
# the build log would go to standard output and into the saved JSON.
HANDOFF := $(COMPOSE) run --rm train python -m scripts.handoff
# A version has one file in Git. Its folder says what it is:
# candidates = passed the checks, releases = was selected for production.
CANDIDATE := models/candidates/$(VERSION).json
RELEASE := models/releases/$(VERSION).json
# The file that says which release production uses now.
POINTER := models/production.env
# MAX_MSE=<n> changes the highest score that the checks accept.
LIMIT_FLAG := $(if $(MAX_MSE),--max-mse $(MAX_MSE))

.PHONY: train publish gate promote
# RUN names one training run. It has no default, so two runs never overwrite each other
# by accident, and "publish" always says which run it takes.
#? RUN=<name>         required: the name of this training run
#? e.g. make train RUN=exp-1
train: check-names build-ml ## Train and evaluate the toy model as RUN, into the model store
	@test -n "$(RUN)" || { echo "usage: make train RUN=exp-1"; exit 1; }
	$(COMPOSE) run --rm train \
		python -m examples.model_lifecycle.train --output-dir /model-store/_runs/$(RUN)

#? VERSION=<name>     required: the name the candidate gets
#? RUN=<name>         required: the training run to take the model from
#? MAX_MSE=<number>   highest test MSE that passes (default: 0.001)
#? e.g. make publish VERSION=v3 RUN=exp-1
publish: check-names build-ml ## Make the model of RUN the candidate VERSION, if it passes
	@test -n "$(VERSION)" && test -n "$(RUN)" \
		|| { echo "usage: make publish VERSION=v1 RUN=exp-1"; exit 1; }
	mkdir -p models/candidates
	# Write to a temporary file first: a failed publish leaves no half-written file.
	$(HANDOFF) publish --version $(VERSION) --run $(RUN) $(LIMIT_FLAG) > $(CANDIDATE).tmp \
		|| { rm -f $(CANDIDATE).tmp; exit 1; }
	mv $(CANDIDATE).tmp $(CANDIDATE)
	cat $(CANDIDATE)

#? VERSION=<name>     required
#? MAX_MSE=<number>   highest test MSE that passes (default: 0.001)
#? e.g. make gate VERSION=v3
gate: check-names build-ml ## Check that VERSION in the model store is still what was published
	@test -n "$(VERSION)" || { echo "usage: make gate VERSION=v1"; exit 1; }
	$(HANDOFF) gate --version $(VERSION) $(LIMIT_FLAG)

#? VERSION=<name>     required
#? MAX_MSE=<number>   highest test MSE that passes (default: 0.001)
#? e.g. make promote VERSION=v3
promote: check-names build-ml ## Select VERSION for production, only if it passes the gate
	@test -n "$(VERSION)" || { echo "usage: make promote VERSION=v1"; exit 1; }
	# Write to a temporary file first: a version that fails the gate leaves the pointer untouched.
	$(HANDOFF) promote --version $(VERSION) $(LIMIT_FLAG) > $(POINTER).tmp \
		|| { rm -f $(POINTER).tmp; exit 1; }
	mv $(POINTER).tmp $(POINTER)
	# The candidate becomes a release: its file moves, so a version is never in both folders.
	# A version that is already a release (a rollback) has no file to move.
	mkdir -p models/releases
	if [ -f $(CANDIDATE) ]; then mv $(CANDIDATE) $(RELEASE); fi
	cat $(POINTER)

# ---- Shared model store: GitHub Releases ----

# Any machine, also a CI runner that starts empty, gets a model from here by name.
# The names start with "model-", so they do not mix with the tags of the code.
# The store shows the state too: a candidate is a pre-release, a release is a full release.
# Only CI writes to the store: the upload and the release mark are steps of ci-data-ml.yml,
# and there is no target for them here. People only download.
# In the cloud this is object storage; only "fetch" and those CI steps change.

# VERSION=production means the release named in the pointer file.
PRODUCTION := $(shell sed -n 's/^MODEL_VERSION=//p' $(POINTER) 2>/dev/null)
WANTED := $(if $(filter production,$(VERSION)),$(PRODUCTION),$(VERSION))
# Exported so that "check-names" also checks a name that was read from the pointer file.
export WANTED
# Where "fetch" saves the files. data/ is ignored by Git and by the image build.
FETCHED := data/downloads/$(WANTED)

# Shown with a download error, so a person is never stuck without the GitHub CLI.
define BY_HAND
To get the files by hand: open the repository on GitHub, go to Releases, open model-$(WANTED)
and save model.json and evaluation.json into one folder. Then run:
  make download VERSION=$(WANTED) FROM=<that folder>
endef
export BY_HAND

.PHONY: fetch download
# A helper of "download". Each check has its own message: the tool, the login, the access,
# and the version itself.
fetch: check-names
	@command -v gh > /dev/null \
		|| { echo "gh, the GitHub CLI, is not installed."; echo "$$BY_HAND"; exit 1; }
	@gh auth token > /dev/null 2>&1 \
		|| { echo "gh is not logged in. Run: gh auth login"; echo "$$BY_HAND"; exit 1; }
	# The error of gh itself stays on the screen: it tells access and network problems apart.
	@gh repo view > /dev/null \
		|| { echo "gh cannot read the repository. Ask for access."; echo "$$BY_HAND"; exit 1; }
	@gh release view model-$(WANTED) > /dev/null \
		|| { echo "gh did not find model-$(WANTED) in the shared model store."; exit 1; }
	mkdir -p $(FETCHED)
	gh release download model-$(WANTED) --dir $(FETCHED) --clobber

#? VERSION=<name>     required: a version, or "production"
#? FROM=<folder>      use files saved by hand, and skip GitHub
#? e.g. make download VERSION=production
#? e.g. make download VERSION=v2 FROM=/home/me/model-v2
download: check-names build-ml ## Get VERSION, or VERSION=production, into the model store
	@test "$$VERSION" != production || test -f $(POINTER) \
		|| { echo "no production release yet: $(POINTER) is missing"; exit 1; }
	@test -n "$(WANTED)" \
		|| { echo "usage: make download VERSION=v1 or VERSION=production"; exit 1; }
	# FROM=<folder> uses files that were saved by hand, and skips GitHub.
	@test -z "$$FROM" || { test -f "$$FROM/model.json" && test -f "$$FROM/evaluation.json"; } \
		|| { echo "FROM must be a folder with model.json and evaluation.json"; exit 1; }
	@test -n "$$FROM" || $(MAKE) --no-print-directory fetch
	# The gate runs on the downloaded file first. Only a file that matches the digest in Git
	# goes into the store, so a bad download never replaces a good version.
	folder=$$(realpath "$${FROM:-$(FETCHED)}"); \
	$(COMPOSE) run --rm --volume "$$folder":/download:ro train \
		python -m scripts.handoff install --version $(WANTED) --source /download $(LIMIT_FLAG)

# ---- Terraform: the storage ----

TERRAFORM_IMAGE ?= teracyte-terraform
TFLINT_IMAGE    ?= teracyte-tflint
# Runs Terraform in infra/ as the current user, so the files it writes are not owned by root.
# The checks keep their working files in their own folder. Without it, a folder that was
# once connected to the real state makes "init -backend=false" try to sign in to Azure.
TERRAFORM := docker run --rm --user $$(id -u):$$(id -g) --env HOME=/tmp \
	--env TF_DATA_DIR=.terraform/check \
	--volume "$(CURDIR)/infra":/infra --workdir /infra $(TERRAFORM_IMAGE)

.PHONY: build-terraform build-tflint tf-lock tf-check tf-lint
# "-" builds from the file alone. The folder, with the downloaded providers, is not sent.
build-terraform: ## Build the Terraform image: the version pinned in infra/Dockerfile
	docker build --target terraform --tag $(TERRAFORM_IMAGE) - < infra/Dockerfile

build-tflint: ## Build the TFLint image: the version pinned in infra/Dockerfile
	docker build --target tflint --tag $(TFLINT_IMAGE) - < infra/Dockerfile

tf-lock: build-terraform ## Write infra/.terraform.lock.hcl: the exact provider version
	$(TERRAFORM) init -backend=false -input=false -upgrade
	# Record the provider for every machine the team uses, not only for this one.
	# Without it the checks, which only read the lock file, can fail on a Mac.
	$(TERRAFORM) providers lock -platform=linux_amd64 -platform=linux_arm64 \
		-platform=darwin_amd64 -platform=darwin_arm64

#? e.g. make tf-check
tf-check: build-terraform ## Check the Terraform code: format, providers, syntax. No cloud access
	$(TERRAFORM) fmt -check -recursive
	# The lock file is only read: a provider that it does not name fails the check.
	$(TERRAFORM) init -backend=false -input=false -lockfile=readonly
	$(TERRAFORM) validate

#? e.g. make tf-lint
tf-lint: build-tflint ## Lint the Terraform code: unused names, missing version constraints
	# The folder is mounted read-only: the linter only reads the files.
	docker run --rm --volume "$(CURDIR)/infra":/data:ro $(TFLINT_IMAGE)

# ---- Terraform: the deployment (run by the ci-infra workflow) ----

# Where the shared state lives. The two values come from the caller: in CI from the
# repository variables.
TF_BACKEND := -backend-config=resource_group_name=$(TFSTATE_RESOURCE_GROUP)
TF_BACKEND += -backend-config=storage_account_name=$(TFSTATE_STORAGE_ACCOUNT)

# The sign-in values pass from the CI job into the container by name only,
# so no value is written here or shown in the command.
TF_SIGN_IN := --env ARM_USE_OIDC --env ARM_CLIENT_ID --env ARM_TENANT_ID
TF_SIGN_IN += --env ARM_SUBSCRIPTION_ID
TF_SIGN_IN += --env ACTIONS_ID_TOKEN_REQUEST_URL --env ACTIONS_ID_TOKEN_REQUEST_TOKEN

TERRAFORM_CLOUD := docker run --rm --user $$(id -u):$$(id -g) --env HOME=/tmp $(TF_SIGN_IN) \
	--volume "$(CURDIR)/infra":/infra --workdir /infra $(TERRAFORM_IMAGE)

.PHONY: tf-init tf-plan tf-apply
tf-init: build-terraform ## Connect Terraform to the shared state
	$(TERRAFORM_CLOUD) init -input=false -lockfile=readonly $(TF_BACKEND)

#? Runs in the ci-infra workflow. On a laptop use terraform itself.
tf-plan: tf-init ## Show what would change in Azure, without changing anything
	# No lock: a plan changes nothing, and its identity may only read the state.
	$(TERRAFORM_CLOUD) plan -input=false -lock=false

#? Runs in the ci-infra workflow. On a laptop use terraform itself.
tf-apply: tf-init ## Create or change the storage in Azure
	$(TERRAFORM_CLOUD) apply -input=false -auto-approve -lock-timeout=5m
