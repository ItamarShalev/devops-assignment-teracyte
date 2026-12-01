output "blob_endpoint" {
  description = "Base address of the blob service of the storage account."
  value       = azurerm_storage_account.main.primary_blob_endpoint
}

output "container_urls" {
  description = "Address of each container, by its name."
  value       = { for name, container in azurerm_storage_container.this : name => container.url }
}

output "resource_group_name" {
  description = "Name of the resource group that holds the storage account."
  value       = azurerm_resource_group.storage.name
}

output "storage_account_name" {
  description = "Name of the storage account."
  value       = azurerm_storage_account.main.name
}
