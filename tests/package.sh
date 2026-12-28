#!/bin/sh
# In a real package: a good update runs, a broken one is undone. GitHub runs this (check.yml); it needs Docker.
set -e
page() { curl -fs localhost:8423/update || true; }          # what Settings says about versions
until_page() { for i in $(seq 60); do page | grep -q "$1" && { echo "ok    $2"; return; }; sleep 2; done; docker logs --tail 40 waraqa; echo "FAIL  $2"; exit 1; }
# A copy of the running version under another number, as Update now would leave it.
add() { docker exec -w /app waraqa sh -ec "
  mkdir -p /data/code/new; cp -r waraqa assets config.example.toml /data/code/new/
  sed -i 's/^__version__ = .*/__version__ = \"$1\"/' /data/code/new/waraqa/__init__.py
  $2
  rm -rf /data/code/$1; mv /data/code/new /data/code/$1"; }
add 90.0.0 ":"
docker restart waraqa >/dev/null
until_page '"now": "90.0.0"' "a good update runs"
add 90.0.1 "echo 'raise SystemExit(\"broken on purpose\")' > /data/code/new/waraqa/server.py"
docker restart waraqa >/dev/null
until_page "Version 90.0.1 didn" "a broken one is undone, and the page says so"
page | grep -q '"now": "90.0.0"' && echo "ok    the last good one is running"
curl -fs localhost:8423/opds | grep -q '\.epub' && echo "ok    the issues are still there"
curl -fs -o /dev/null localhost:8423/settings
docker exec waraqa rm -rf /data/code
docker restart waraqa >/dev/null
until_page '"now": "0' "without them, the package's own version runs"
