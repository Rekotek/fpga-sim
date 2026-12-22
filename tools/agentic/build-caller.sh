#!/usr/bin/env bash
# Builds the demo site that calls the lab from another origin (agentic/caller-demo/, decision 245).
#
#   tools/agentic/build-caller.sh <lab origin> <new output folder>
#
# The repository holds no host names (decision 173): the lab's address is written into the copy, and the network
# file, the discovery files and the bridge are made there by the vendored skill.
set -euo pipefail
cd "$(dirname "$0")/../.."
LAB="${1:?адрес лаборатории, например https://sim.example.org}"
OUT="${2:?новая папка для сайта}"
LAB="${LAB%/}"
[[ "${LAB}" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]+)?$ ]] || { echo "не адрес сайта: ${LAB}" >&2; exit 1; }
[ ! -e "${OUT}" ] || { echo "папка уже есть: ${OUT}" >&2; exit 1; }
mkdir -p "$(dirname "${OUT}")"
cp -R agentic/caller-demo "${OUT}"
cp -R third_party/agentic-web/runtime "${OUT}/runtime"
# A new file instead of sed -i: its option differs between macOS and Linux.
for file in _headers agent-manifest.json index.html tutor.js verilog_tutor.hocon; do
    sed "s#__LAB_ORIGIN__#${LAB}#g" "agentic/caller-demo/${file}" > "${OUT}/${file}"
done
node third_party/agentic-web/scripts/build_network.mjs "${OUT}/verilog_tutor.hocon" --manifest "${OUT}/agent-manifest.json"
# Without it Cloudflare Pages serves index.html for a missing /bridge/ path, under a policy that lets any site frame it.
cp web/public/bridge/404.html "${OUT}/bridge/404.html"
