# The versions this configuration works with. The exact Terraform version that runs is
# the one pinned in the Dockerfile of this folder, and the exact provider version is in
# .terraform.lock.hcl.
terraform {
  required_version = "~> 1.17"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.15"
    }
  }
}
