provider "azurerm" {
  # The provider requires this block, also when it is empty.
  features {}

  # The storage account refuses access keys, so Terraform itself must also use
  # Microsoft Entra ID when it creates the containers.
  storage_use_azuread = true
}
