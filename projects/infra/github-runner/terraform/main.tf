module "github_runner" {
  source = "git::https://github.com/KangarooKube/terraform-infrastructure-modules.git//modules/github-runner/azure-vmss?ref=eefd0017623b1126694a573b9ee3cc41654e64c7"

  resource_group_name = var.resource_group_name
  location            = var.location
  name_prefix         = "spark-sandbox"
  github_repo         = var.github_repo
  github_runner_token = var.github_runner_token
  ssh_public_key      = var.ssh_public_key
  runner_labels       = ["spark-sandbox-azure"]
  instance_sku        = var.instance_sku
  instance_count      = var.instance_count
  upgrade_mode        = "Manual"
  runner_version      = "2.331.0"
  job_cleanup_enabled = false
  tags = {
    project = "spark-sandbox"
    purpose = "github-actions-runner"
    managed = module.github_runner.spark_sandbox_managed_tag
  }
}
