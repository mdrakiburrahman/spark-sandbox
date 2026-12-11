#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
module_dir=$(python3 - "${TF_DATA_DIR:-.terraform}/modules/modules.json" <<'PY'
import json
from pathlib import Path
import sys

manifest = Path(sys.argv[1]).resolve()
[module] = [entry for entry in json.loads(manifest.read_text())["Modules"] if entry["Key"] == "github_runner"]
source = "git::https://github.com/KangarooKube/terraform-infrastructure-modules.git//modules/github-runner/azure-vmss?ref=eefd0017623b1126694a573b9ee3cc41654e64c7"
path = Path(module["Dir"]).resolve()
if module["Source"] != source or manifest.parent not in path.parents or not (path / "main.tf").is_file():
    sys.exit("Unexpected installed runner module; refusing to write overrides")
print(path)
PY
)
install -m 0644 module-overrides/policy.tf "$module_dir/spark_sandbox_policy_override.tf"
install -m 0644 module-overrides/guard.tf "$module_dir/spark_sandbox_guard.tf"
