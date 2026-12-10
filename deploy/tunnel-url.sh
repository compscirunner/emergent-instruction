#!/usr/bin/env sh
# Print the public address of the quick tunnel (COMPOSE_PROFILES=quick-tunnel).
cd "$(dirname "$0")/.." || exit 1
url=$(docker compose logs quick-tunnel 2>/dev/null | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1)
if [ -z "$url" ]; then
  echo "No quick-tunnel address yet: is COMPOSE_PROFILES=quick-tunnel set and the stack up?" >&2
  exit 1
fi
echo "$url"
