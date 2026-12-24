#!/usr/bin/env bash
# Vendoring of the agentify-website skill of cognizant-ai-labs/agentic-web into third_party/agentic-web
# (decision 215). The copy is never edited by hand: change the commit here and run the script again.
# The local changes of decision 251 are made here after the copy and listed in UPSTREAM.md.
#
#   tools/agentic/update.sh [<commit>]
#
# Without an argument it copies the pinned commit again. The skill folder keeps its layout (runtime/,
# scripts/, templates/, references/): the scripts import ../runtime and read ../templates.
set -euo pipefail
cd "$(dirname "$0")/../.."

REPO="https://github.com/cognizant-ai-labs/agentic-web.git"
PIN="90d561d"
COMMIT="${1:-${PIN}}"
DEST="third_party/agentic-web"

TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT
git clone --quiet "${REPO}" "${TMP}/repo"
git -C "${TMP}/repo" checkout --quiet "${COMMIT}"
FULL="$(git -C "${TMP}/repo" rev-parse HEAD)"
SKILL="${TMP}/repo/skills/agentify-website"
test -f "${SKILL}/SKILL.md" || { echo "нет skills/agentify-website в ${COMMIT}" >&2; exit 1; }

rm -rf "${DEST}"
mkdir -p "${DEST}"
cp -R "${SKILL}/runtime" "${SKILL}/scripts" "${SKILL}/templates" "${SKILL}/references" "${SKILL}/SKILL.md" "${DEST}/"
cp "${TMP}/repo/LICENSE" "${DEST}/LICENSE"

# A local change (decision 251): one line of a copied file gets another text. The line must be there exactly
# once: when upstream changes it, the script stops and the change is looked at anew.
local_change() {  # local_change <file in DEST> <old text> <new text>
    local file="${DEST}/$1" old="$2" new="$3"
    [ "$(grep -cF -- "${old}" "${file}")" = 1 ] || { echo "локальная правка: в $1 нет ровно одной строки с «${old}»" >&2; exit 1; }
    sed "s#${old}#${new}#" "${file}" > "${file}.new"
    mv "${file}.new" "${file}"
}
# The model the settings panel fills in for a visitor's own Anthropic key.
local_change runtime/ui.js 'model: "claude-sonnet-4-6",' 'model: "claude-sonnet-5-6",'

cat > "${DEST}/UPSTREAM.md" << EOF
# Upstream

Copied by \`tools/agentic/update.sh\`; do not edit these files by hand (decision 215).

- Repository: ${REPO}
- Commit: ${FULL}
- Folder: \`skills/agentify-website\` (runtime, scripts, templates, references, SKILL.md)
- Licenses: \`LICENSE\` (the repository, Apache-2.0), \`runtime/LICENSE.txt\` (the runtime, Apache-2.0)

## Local changes

Made by the script after the copy (decision 251); each replaces one line.

- \`runtime/ui.js\`: the model for a visitor's own Anthropic key is \`claude-sonnet-5-6\` (upstream:
  \`claude-sonnet-4-6\`).
EOF
echo "скопирован ${FULL} в ${DEST}"
if [ "${COMMIT}" != "${PIN}" ]; then
    echo "поменяйте PIN в tools/agentic/update.sh на ${COMMIT}" >&2
fi
