variable "location" {
  type        = string
  description = "Azure region of the storage. Use the region of the cluster: transfer inside one region is free."
  default     = "swedencentral"
}

variable "mask_delete_after_days" {
  type        = number
  description = "Days after which a mask is deleted."
  default     = 30
}

variable "model_lock_days" {
  type        = number
  description = "Days during which a promoted model cannot be changed or deleted."
  default     = 180
}

variable "raw_cool_after_days" {
  type        = number
  description = "Days after which a raw image moves from the hot tier to the cool tier."
  default     = 7
}

variable "raw_delete_after_days" {
  type        = number
  description = "Days after which a raw image is deleted."
  default     = 30

  validation {
    condition     = var.raw_delete_after_days > var.raw_cool_after_days
    error_message = "A raw image must move to cool before it is deleted."
  }
}

variable "storage_account_name" {
  type        = string
  description = "Name of the storage account. It must be unique in all of Azure."

  validation {
    condition     = can(regex("^[a-z0-9]{3,24}$", var.storage_account_name))
    error_message = "Use 3 to 24 lowercase letters and digits."
  }
}
