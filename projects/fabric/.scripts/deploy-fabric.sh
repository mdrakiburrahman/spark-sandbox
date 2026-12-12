#!/bin/bash
#
#
#       Wraps fabric-workspace deployment.
#
# ---------------------------------------------------------------------------------------
#
set -e

args=("$@")
config_file=""

while [[ $# -gt 0 ]]; do
  case $1 in
    --config-file-absolute-path)
      config_file="$2"
      shift 2
      ;;
    --operation)
      shift 2
      ;;
    *)
      shift
      ;;
  esac
done

if [[ ! -f "$config_file" ]]; then
  echo "Deployment config does not exist: $config_file" >&2
  exit 1
fi

source "$(realpath $(dirname $0))/common.sh"

export FAB_PATH="${FAB_PATH:-$(dirname "$(which fab)")}"
export FAB_TENANT_ID="72f988bf-86f1-41af-91ab-2d7cd011db47"
export GIT_ROOT=$(git rev-parse --show-toplevel)

FAB_TOKEN=$(az account get-access-token --resource 'https://analysis.windows.net/powerbi/api' --query accessToken -o tsv)
FAB_TOKEN_AZURE=$(az account get-access-token --resource 'https://management.azure.com' --query accessToken -o tsv)
FAB_TOKEN_CICD=$(az account get-access-token --resource 'https://api.fabric.microsoft.com' --query accessToken -o tsv)
export FAB_TOKEN FAB_TOKEN_AZURE FAB_TOKEN_CICD
export FAB_TOKEN_ONELAKE=${FAB_TOKEN}

# The pinned CLI's main() dumps os.environ to a debug file. Use the same
# parser/validator and operator without its debug handlers or raw CLI output.
echo "Running Fabric deployment ${args[*]}"
python3 - "${args[@]}" <<'PY'
import asyncio
import logging
from fabric_workspace_deployment.main import CentralOperator, parse_config

logging.disable(logging.CRITICAL)

async def deploy():
    await CentralOperator(parse_config()).execute()

try:
    asyncio.run(deploy())
except Exception as exc:
    # Upstream exceptions may include command arguments, response bodies or SAS URLs.
    markers = ("Failed to generate SAS token", "No output from blob upload", "EndOfJob message not found",
               "Blob upload failed at", "AuthorizationPermissionMismatch", "AuthorizationFailure",
               "AuthenticationFailed", "Forbidden", "ResourceNotFound")
    details = ", ".join(marker for marker in markers if marker in str(exc))
    raise SystemExit(f"Fabric deployment failed ({details or type(exc).__name__})") from None
PY
