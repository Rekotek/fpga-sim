#!/usr/bin/env bash
# Deployment of the demo site "Verilog tutor" to its own Cloudflare Pages project (make deploy-caller, decision 245).
#
# It calls the lab at FPGASIM_WEB_URL. The project is FPGASIM_CALLER_PROJECT of the site settings; the lab lets the
# site check designs only when its address is in FPGASIM_LAB_CALLERS (then make deploy-web) and guests are on.
# It needs wrangler login.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=deploy/site.sh
. deploy/site.sh
PROJECT="${FPGASIM_CALLER_PROJECT:?нет FPGASIM_CALLER_PROJECT: заполните настройки сайта (deploy/site.env.example)}"
LAB="${FPGASIM_WEB_URL:?нет FPGASIM_WEB_URL: заполните настройки сайта}"
[ "${PROJECT}" != "${FPGASIM_PAGES_PROJECT:-fpga-sim}" ] || { echo "FPGASIM_CALLER_PROJECT совпадает с проектом интерфейса" >&2; exit 1; }
command -v wrangler > /dev/null || { echo "нет wrangler: установите его (brew install cloudflare-wrangler)" >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "${STAGE}"' EXIT
tools/agentic/build-caller.sh "${LAB}" "${STAGE}/site"

PROJECTS="$(wrangler pages project list 2> /dev/null)"
if ! grep -q "│ ${PROJECT} " <<< "${PROJECTS}"; then
    wrangler pages project create "${PROJECT}" --production-branch main
fi
wrangler pages deploy "${STAGE}/site" --project-name "${PROJECT}" --branch main --commit-dirty=true \
    --commit-message "$(date -u +%Y%m%d-%H%M)-$(git rev-parse --short HEAD)"
