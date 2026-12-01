# The tools for the configuration in this folder. Pinned by digest like the other
# images of the project, so Dependabot proposes their updates.
FROM hashicorp/terraform:1.17.2@sha256:6e9c1e647c31a960dc9b59e13272f9111d90010c10b717f77ffb324767660475 AS terraform

# TFLint finds what "validate" does not: unused names, a missing version constraint.
FROM ghcr.io/terraform-linters/tflint:v0.66.0@sha256:65b9944a9274c4989492c1d79998c2801664bf8a55fddb4bd3a9e6d73a006ddc AS tflint
