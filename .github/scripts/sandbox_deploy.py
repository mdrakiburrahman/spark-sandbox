"""Guard the Actions deployment and verify its live state without running a job."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

WORKSPACE = "3ea60ae5-e979-4d31-a317-66491ab497fb"
WORKSPACE_NAME = "Sandbox - Dev - mdrrahman"
FABRIC = f"https://msitapi.fabric.microsoft.com/v1/workspaces/{WORKSPACE}"
CONFIG = Path("projects/fabric/config/workspace/deployment/dev.json")
TEMPLATE = Path("projects/fabric/template/sandbox")
BUNDLE = Path("projects/spark-dbt/dist/dbt-fabric-bundle.tar.gz")


def az_rest(url, *, method="GET", body=None, audience="https://api.fabric.microsoft.com", out=None):
    args = ["az", "rest", "--only-show-errors", "--method", method, "--resource", audience, "--url", url]
    if body is not None:
        args += ["--body", json.dumps(body)]
    if out is not None:
        args += ["--output-file", str(out)]
    proc = subprocess.run(args, capture_output=True)
    if proc.returncode:
        # Never pass raw CLI errors or payloads into a public workflow log.
        raise SystemExit(f"{method} {url.partition('?')[0]} failed (az exit {proc.returncode})")
    if out is None:
        return json.loads(proc.stdout)


def preflight():
    workspaces = json.loads(CONFIG.read_text())["common"]["fabric"]["workspaces"]
    if len(workspaces) != 1 or workspaces[0]["skipDeploy"] is not False:
        raise SystemExit("Deployment must target exactly one non-skipped workspace")
    name = workspaces[0]["name"].replace("{unique-env-id}", os.environ["UNIQUE_ENV_ID"])
    if name != WORKSPACE_NAME:
        raise SystemExit("Unexpected configured workspace")
    query = urlencode({"$filter": f"name eq '{name}'"})
    matches = az_rest(f"https://api.powerbi.com/v1.0/myorg/groups?{query}",
                      audience="https://analysis.windows.net/powerbi/api")["value"]
    if [group["id"] for group in matches] != [WORKSPACE]:
        raise SystemExit("Configured workspace name did not uniquely resolve to the expected GUID")
    print(f"Deployment destination: {name} ({WORKSPACE})")


def rows(path):
    url = f"{FABRIC}/{path}"
    while True:
        page = az_rest(url)
        yield from page["value"]
        if not page.get("continuationToken"):
            break
        url = f"{FABRIC}/{path}?{urlencode({'continuationToken': page['continuationToken']})}"


def item_id(items, kind, name):
    ids = [item["id"] for item in items if item["type"] == kind and item["displayName"] == name]
    if len(ids) != 1:
        raise SystemExit(f"Expected exactly one {kind} named {name}")
    return UUID(ids[0])


def disable_schedules(items):
    # fabric-cicd 1.1.0 publishes pipeline definitions, not job schedules.
    for name in ("ad_hoc_etl", "demo_etl", "maintenance"):
        desired = json.loads((TEMPLATE / f"{name}.DataPipeline" / ".schedules").read_text())
        if any(s["enabled"] is not False or s["jobType"] != "Execute" for s in desired["schedules"]):
            raise SystemExit(f"Expected a manual-only pipeline: {name}")
        path = f"items/{item_id(items, 'DataPipeline', name)}/jobs/Execute/schedules"
        for schedule in list(rows(path)):
            if schedule["enabled"]:
                body = {k: schedule[k] for k in ("configuration", "executionData") if k in schedule}
                az_rest(f"{FABRIC}/{path}/{UUID(schedule['id'])}", method="PATCH", body={**body, "enabled": False})
        if any(s["enabled"] is not False for s in rows(path)):
            raise SystemExit(f"{name} still has enabled schedules")
        print(f"{name}: 0 enabled schedules")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify():
    items = list(rows("items"))
    disable_schedules(items)
    lakehouse = item_id(items, "Lakehouse", "data_ops_inventory_db")
    url = f"https://msit-onelake.dfs.fabric.microsoft.com/{WORKSPACE}/{lakehouse}/Files/onelake/pkgs/{BUNDLE.name}"
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / BUNDLE.name
        az_rest(url, audience="https://storage.azure.com/", out=copy)
        built, deployed = sha256(BUNDLE), sha256(copy)
    if built != deployed:
        raise SystemExit(f"OneLake checksum mismatch: build={built} live={deployed}")
    print(f"{os.environ['GITHUB_SHA']} workspace={WORKSPACE} bundle SHA-256={deployed} (OneLake matches build)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("preflight", "verify"))
    operation = parser.parse_args().operation
    preflight()
    if operation == "verify":
        verify()
