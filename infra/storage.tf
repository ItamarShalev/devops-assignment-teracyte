locals {
  # The containers are part of the design, so their names are fixed here.
  containers = toset(["raw-images", "masks", "work", "models"])
}

resource "azurerm_resource_group" "storage" {
  name     = "rg-${var.storage_account_name}"
  location = var.location
}

resource "azurerm_storage_account" "main" {
  name                = var.storage_account_name
  resource_group_name = azurerm_resource_group.storage.name
  location            = azurerm_resource_group.storage.location

  # General-purpose v2: the kind that has access tiers and lifecycle rules.
  account_kind             = "StorageV2"
  account_tier             = "Standard"
  account_replication_type = "LRS"
  access_tier              = "Hot"

  # Private: no anonymous access, no access keys, HTTPS only.
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = false
  default_to_oauth_authentication = true
  https_traffic_only_enabled      = true
  min_tls_version                 = "TLS1_2"

  blob_properties {
    # A container that was deleted by mistake can be restored for 7 days.
    # A single deleted file is not kept: images and masks are gone at once.
    container_delete_retention_policy {
      days = 7
    }
  }

  # Not added here: a "lifecycle { prevent_destroy = true }" block. With it Terraform refuses
  # any plan that would delete this account, for example after a change of its name, which
  # would delete all the data. It is left out for one reason only: this exercise must show
  # a cleanup command, and with the block "terraform destroy" would need a code change
  # first. A real environment must have it, here and on the containers.
}

resource "azurerm_storage_container" "this" {
  for_each = local.containers

  name                  = each.key
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type = "private"
}

# While this policy exists, promoted models and their datasets cannot be changed or
# deleted for the lock period. The policy is not locked for good, because that cannot be
# undone, so a person with the right role can still remove it, and "terraform destroy"
# does remove it. Locking it is a deliberate change of this file, through a pull request.
resource "azurerm_storage_container_immutability_policy" "models" {
  storage_container_resource_manager_id = azurerm_storage_container.this["models"].id
  immutability_period_in_days           = var.model_lock_days
  locked                                = false
}
