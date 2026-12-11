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
