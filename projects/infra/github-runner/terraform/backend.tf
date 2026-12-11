terraform {
  backend "azurerm" {
    # Partial backend — populated by .scripts/deploy-gh-runner.sh from the repository-root .env (runner .env fallback):
    #   storage_account_name, container_name, key, access_key
  }
}
