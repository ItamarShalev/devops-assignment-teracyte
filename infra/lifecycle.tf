# The retention policy of the worksheet. Only images and masks have rules:
# no rule matches the "work" and "models" containers, so nothing there is ever
# moved or deleted automatically.
resource "azurerm_storage_management_policy" "retention" {
  storage_account_id = azurerm_storage_account.main.id

  rule {
    name    = "raw-images-cool-then-delete"
    enabled = true

    filters {
      blob_types   = ["blockBlob"]
      prefix_match = ["raw-images/"]
    }

    actions {
      base_blob {
        tier_to_cool_after_days_since_creation_greater_than = var.raw_cool_after_days
        delete_after_days_since_creation_greater_than       = var.raw_delete_after_days
      }
    }
  }

  rule {
    name    = "masks-delete"
    enabled = true

    filters {
      blob_types   = ["blockBlob"]
      prefix_match = ["masks/"]
    }

    actions {
      base_blob {
        delete_after_days_since_creation_greater_than = var.mask_delete_after_days
      }
    }
  }
}
