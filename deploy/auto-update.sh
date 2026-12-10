#!/usr/bin/env bash
# Pull-based continuous deployment: when the tracked branch on GitHub moves (and its CI
# passed), fast-forward this checkout, rebuild, swap the app over, and roll back if the new
# build doesn't come up healthy. Nothing has to reach this machine from outside, so it works
# behind NAT/CGNAT, and a public repo needs no credentials.
#
# Run by the systemd timer that deploy/install-auto-update.sh installs; safe to run by hand.
# Settings (environment, or deploy/auto-update.conf next to this script):
#   BRANCH=main        branch to follow
#   REQUIRE_CI=1       deploy a commit only after all its GitHub checks have passed
#   HEALTH_WAIT=120    seconds the new build has to report healthy before rolling back
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f deploy/auto-update.conf ] && . deploy/auto-update.conf
BRANCH=${BRANCH:-main}
REQUIRE_CI=${REQUIRE_CI:-1}
HEALTH_WAIT=${HEALTH_WAIT:-120}
FAILED_FILE=.auto-update-failed   # last commit that failed; not retried until a newer one

exec 9>/tmp/emergent-auto-update.lock
flock -n 9 || exit 0   # a previous run (e.g. a slow build) is still going

log() { echo "$(date -Is) $*"; }

git fetch -q origin "$BRANCH"
cur=$(git rev-parse HEAD)
new=$(git rev-parse "origin/$BRANCH")
[ "$cur" = "$new" ] && exit 0
if [ -f "$FAILED_FILE" ] && [ "$(cat "$FAILED_FILE")" = "$new" ]; then
  exit 0
fi
short=${new:0:12}

if [ "$REQUIRE_CI" = 1 ]; then
  repo=$(git remote get-url origin | sed -E 's#.*github\.com[:/]([^/]+/[^/]+)$#\1#; s#\.git$##')
  state=$(curl -fsS -H "Accept: application/vnd.github+json" \
      "https://api.github.com/repos/$repo/commits/$new/check-runs?per_page=100" |
    python3 -c '
import json, sys
runs = json.load(sys.stdin)["check_runs"]
if not runs:
    print("pending")  # CI has not started yet
elif any(r["status"] != "completed" for r in runs):
    print("pending")
elif all(r["conclusion"] in ("success", "skipped", "neutral") for r in runs):
    print("success")
else:
    print("failure")
') || state=unknown
  case "$state" in
    success) ;;
    failure)
      log "$short: CI failed, not deploying"
      echo "$new" > "$FAILED_FILE"
      exit 0 ;;
    *)
      log "$short: waiting for CI ($state)"
      exit 0 ;;
  esac
fi

log "$short: deploying (was ${cur:0:12})"
if ! git merge -q --ff-only "origin/$BRANCH"; then
  log "$short: cannot fast-forward (local commits or edits in this checkout?); not deploying"
  exit 1
fi

build_and_start() {
  export GIT_SHA=$1
  docker compose build -q app && docker compose up -d --remove-orphans
}

healthy_as() {
  local i
  for ((i = 0; i < HEALTH_WAIT; i += 3)); do
    if curl -fsS -m 3 http://127.0.0.1:8000/api/health 2>/dev/null | grep -q "\"build\":\"$1\""; then
      return 0
    fi
    sleep 3
  done
  return 1
}

if build_and_start "$short" && healthy_as "$short"; then
  docker image prune -f >/dev/null
  rm -f "$FAILED_FILE"
  log "$short: live"
  exit 0
fi

# The old container keeps running when the build itself fails; if the new one started but
# isn't healthy, go back to the previous commit and rebuild it (cached, so quick).
log "$short: build or health check failed; rolling back to ${cur:0:12}"
echo "$new" > "$FAILED_FILE"
git reset -q --hard "$cur"
if build_and_start "${cur:0:12}" && healthy_as "${cur:0:12}"; then
  log "${cur:0:12}: restored"
else
  log "${cur:0:12}: ROLLBACK ALSO FAILED; check docker compose logs app"
fi
exit 1
