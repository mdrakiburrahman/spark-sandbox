# Contributing

## Managed Windows devboxes

Run these commands from the Windows checkout with Go Task, WSL2 and an initialized
Ubuntu-24.04 distro. Use the bootstrapper for GitHub sign-in, listener setup and
private file sync. Do not run the legacy machine-reset scripts on a managed box.

```powershell
task --taskfile contrib/bootstrap-dev-env.yaml
task --taskfile contrib/bootstrap-dev-env.yaml up
```

The default (Full) task installs missing WSL tools, clones the selected Windows
branch into `/workspaces/spark-sandbox` or fast-forwards a clean checkout, then
starts the pinned devcontainer. `up` starts that same workspace without fetching,
switching branches or installing host tools. Neither task unregisters a distro,
removes containers, or copies the synced root `.env`.

The runner deployment wrapper reads the synced repository-root `.env` first.
Only when that file is absent does it use `projects/infra/github-runner/.env`.
It prints the selected path, never the values.

## How to use, on a Windows machine by installing WSL

1. Windows pre-reqs

   ```powershell
   winget install -e --id Microsoft.VisualStudioCode
   ```

1. Get a fresh new WSL machine up:

   > ⚠️ Warning: this removes Docker Desktop if you have it installed

   ```powershell
   $GIT_ROOT = git rev-parse --show-toplevel
   & "$GIT_ROOT\contrib\bootstrap-dev-env.ps1"
   ```

1. Clone the repo, and open VSCode in it:

   > ⚠️ Important: We use WSL in `~/` because Linux > Windows drive commits via `/mnt/c` is extremely slow for Spark I/O.
   > You can technically run the Devcontainer using Windows Docker Desktop, but the I/O experience is slow and poor.

   ```bash
   echo "$USER ALL=(ALL) NOPASSWD:ALL" | sudo tee /etc/sudoers.d/$USER >/dev/null && sudo chmod 440 /etc/sudoers.d/$USER
   sudo mkdir -p /workspaces
   sudo chmod 777 /workspaces

   cd /workspaces

   read -p "Enter your name (e.g. 'FirstName LastName'): " user_name
   read -p "Enter your GitHub email (e.g. 'your-email@blah.com'): " user_email
   read -p "Enter the branch to switch to: (e.g. 'main') " branch_name

   git clone https://github.com/mdrakiburrahman/spark-sandbox.git

   git config --global user.name "$user_name"
   git config --global user.email "$user_email"
   cd /workspaces/spark-sandbox/
   git pull origin
   git checkout "$branch_name"
   code .
   ```

1. Run the bootstrapper script, that installs all tools idempotently:

   ```bash
   GIT_ROOT=$(git rev-parse --show-toplevel)
   chmod +x ${GIT_ROOT}/contrib/bootstrap-dev-env.sh && ${GIT_ROOT}/contrib/bootstrap-dev-env.sh
   ```

1. Launch devcontainer:

   ```bash
   cd /workspaces/spark-sandbox
   HEX=$(printf '%s' "$(wslpath -w .)" | xxd -ps -c 256)
   code --folder-uri "vscode-remote://dev-container+${HEX}/workspaces/spark-sandbox"
   ```

1. Install recommended developer tooling (optional):

   ```bash
   curl -fsSL https://gh.io/copilot-install | bash
   $HOME/.local/bin/copilot --yolo
   ```

## Existing Linux runner servicing

The runner VMSS uses Manual model upgrades. The provider does not roll instances
or reimage on a manual upgrade. After `terraform init` in the runner Terraform
root, run `./install-module-overrides.sh` before planning (the deployment wrapper
installs these overrides automatically). The guard rejects a missing or stale
policy override. The pinned module still owns cloud-init; the model keeps the
existing registration settings and does not enable new job-cleanup hooks.

For this existing pool, **do not use the provisioning `apply` target**: it mints
a new registration token. A servicing plan must use the existing state, registration
input and SSH public key, refresh Azure state, and change only VMSS `custom_data`
in place. Never apply a replacement plan to migrate upgrade mode. Azure Policy
owns the monitoring identity/extensions and tags, NRMS rules and subnet association,
and the Bastion exemption tags; independently compare the complete live model before
and after deployment. A model change does not install updates on the existing guest:
service it separately only after confirming that the original runner is idle.
