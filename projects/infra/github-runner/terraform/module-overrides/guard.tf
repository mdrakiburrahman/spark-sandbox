output "spark_sandbox_managed_tag" {
  value = "terraform"

  precondition {
    condition = (
      filesha256("${path.module}/spark_sandbox_policy_override.tf") == filesha256("${path.root}/module-overrides/policy.tf") &&
      filesha256("${path.module}/spark_sandbox_guard.tf") == filesha256("${path.root}/module-overrides/guard.tf") &&
      filesha256("${path.module}/bootstrap-github-runner.sh") == "98faeb2233517a7ac66212640e9ae96ff68e31d4180466fe67e7bf9cc8e48c5f"
    )
    error_message = "Runner policy or pinned bootstrap mismatch. Reinitialize and install the committed module overrides before planning."
  }
}
