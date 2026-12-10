#!/usr/bin/env bash
# Install a systemd timer that runs deploy/auto-update.sh every 2 minutes, as the user who
# runs this script (they must be in the docker group). Needs sudo for the unit files.
#   deploy/install-auto-update.sh            install and start
#   deploy/install-auto-update.sh --remove   stop and remove
# Logs: journalctl -u emergent-auto-update
set -euo pipefail
cd "$(dirname "$0")/.."
dir=$(pwd)
user=$(id -un)
unit=/etc/systemd/system/emergent-auto-update

if [ "${1:-}" = --remove ]; then
  sudo systemctl disable --now emergent-auto-update.timer 2>/dev/null || true
  sudo rm -f "$unit.service" "$unit.timer"
  sudo systemctl daemon-reload
  echo "removed"
  exit 0
fi

git rev-parse --git-dir >/dev/null 2>&1 || { echo "$dir is not a git checkout" >&2; exit 1; }
id -nG "$user" | grep -qw docker || { echo "$user is not in the docker group" >&2; exit 1; }

sudo tee "$unit.service" >/dev/null <<EOF
[Unit]
Description=Emergent Instruction: deploy new commits from GitHub
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=$user
WorkingDirectory=$dir
ExecStart=$dir/deploy/auto-update.sh
EOF

sudo tee "$unit.timer" >/dev/null <<EOF
[Unit]
Description=Check GitHub for new Emergent Instruction commits every 2 minutes

[Timer]
OnBootSec=2min
OnUnitInactiveSec=2min

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now emergent-auto-update.timer
echo "installed: following $(git rev-parse --abbrev-ref HEAD) in $dir; logs: journalctl -u emergent-auto-update"
