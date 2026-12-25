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
# The model for a visitor's OpenRouter key, pasted or connected (decision 258), and the three texts that call it free.
local_change runtime/openrouter-connect.js 'static MODEL = "google/gemma-4-31b-it:free";' 'static MODEL = "openai/gpt-oss-120b";'
local_change runtime/openrouter-connect.js 'It uses the free model ' 'It uses the model '
local_change runtime/openrouter-connect.js ', which allows a limited number of ' ', which your OpenRouter account pays for. '
local_change runtime/openrouter-connect.js '"requests a day. To see or revoke' '"To see or revoke'
local_change runtime/ui.js 'It uses a free model, which has a daily limit.' 'It uses a low-cost model, which your OpenRouter account pays for.'

cat > "${DEST}/UPSTREAM.md" << EOF
# Upstream

Copied by \`tools/agentic/update.sh\`; do not edit these files by hand (decision 215).

- Repository: ${REPO}
- Commit: ${FULL}
- Folder: \`skills/agentify-website\` (runtime, scripts, templates, references, SKILL.md)
- Licenses: \`LICENSE\` (the repository, Apache-2.0), \`runtime/LICENSE.txt\` (the runtime, Apache-2.0)

## Local changes

Made by the script after the copy (decisions 251, 258); each replaces one line.

- \`runtime/ui.js\`: the model for a visitor's own Anthropic key is \`claude-sonnet-5-6\` (upstream:
  \`claude-sonnet-4-6\`).
- \`runtime/openrouter-connect.js\`: the model for a visitor's OpenRouter key, pasted or connected, is
  \`openai/gpt-oss-120b\` (upstream: \`google/gemma-4-31b-it:free\`); the message after a connection says that the
  visitor's OpenRouter account pays for it. The comment above \`MODEL\` still describes upstream's free model.
- \`runtime/ui.js\`: the hint under "Connect with OpenRouter" says the same.
EOF
echo "скопирован ${FULL} в ${DEST}"
if [ "${COMMIT}" != "${PIN}" ]; then
    echo "поменяйте PIN в tools/agentic/update.sh на ${COMMIT}" >&2
fi
