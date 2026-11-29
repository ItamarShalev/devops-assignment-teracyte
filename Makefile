# Every command of the project is defined here, once.
# People and CI run the same names. Run "make help" for the list.

RUNTIME_IMAGE ?= teracyte-runtime
TRAIN_IMAGE   ?= teracyte-train

# These names are commands, not files that make should look for.
.PHONY: help build build-dev build-train test test-dev test-ml

help: ## List the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "%-12s %s\n", $$1, $$2}'

build-dev: ## Build Dev's image: API, worker, analysis
	docker build --target runtime --tag $(RUNTIME_IMAGE) .

build-ml: ## Build Data/ML's image: training
	docker build --target train --tag $(TRAIN_IMAGE) .

test-dev: build-dev ## Run Dev's tests inside the runtime image
	docker run --rm $(RUNTIME_IMAGE) python -m pytest -q -p no:cacheprovider tests/test_starter.py tests/test_aggregation.py

test-ml: build-ml ## Run the Data/ML tests inside the train image
	docker run --rm $(TRAIN_IMAGE) python -m pytest -q -p no:cacheprovider tests/test_model_lifecycle.py

build: build-dev build-ml ## Build both images

test: test-dev test-ml ## Run all tests
