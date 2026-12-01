# Where Terraform keeps its state: a blob in Azure Storage, so that a person and the
# CI job see the same state. The blob is locked while a run changes it.
terraform {
  backend "azurerm" {
    # The storage account and its resource group are given at "init" time, because
    # the account name is different in every environment.
    container_name   = "tfstate"
    key              = "storage.tfstate"
    use_azuread_auth = true
  }
}
