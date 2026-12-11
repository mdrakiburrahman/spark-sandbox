terraform {
  required_version = ">= 1.7"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "azurerm" {
  subscription_id = var.subscription_id

  features {
    virtual_machine_scale_set {
      roll_instances_when_required = false
      reimage_on_manual_upgrade    = false
    }

    resource_group {
      prevent_deletion_if_contains_resources = false
    }
  }
}

provider "random" {}
