#!/usr/bin/env bash
# Puts the TypeSafe key of the assistant question check (Jev) into the macOS keychain, item fpgasim-typesafe,
# and checks it with one Jev call. The key is typed with hidden input; it does not reach the screen, the
# command line or the shell history. The server gets it later from the keychain:
#
#   security find-generic-password -s fpgasim-typesafe -w | ssh <VPS> '/opt/fpgasim/deploy/fpgasim-admin assistant guard-key'
#
# Run on the author's Mac: deploy/typesafe-key.sh
set -euo pipefail

SERVICE=fpgasim-typesafe
JEV_URL=https://api.typesafe.ai/v1/systemone
JEV_MODEL=jev-1.14.0

echo "Вставьте ключ TypeSafe (ввод скрыт) и нажмите Enter; security попросит повторить его."
# -w at the end makes security prompt for the value itself (man security: "Put at end of command to be prompted").
security add-generic-password -U -s "$SERVICE" -a fpgasim -l "FPGA SIM: TypeSafe (Jev)" -w
KEY=$(security find-generic-password -s "$SERVICE" -w)
if [ -z "$KEY" ] || [[ "$KEY" =~ [[:space:]] ]]; then
    echo "В связке ключей пустое значение или значение с пробелами: запустите скрипт ещё раз." >&2
    exit 1
fi
echo "Ключ записан в связку ключей: служба $SERVICE, длина ${#KEY}."

BODY=$(mktemp)
REQUEST=$(mktemp)
trap 'rm -f "$BODY" "$REQUEST"' EXIT
cat >"$REQUEST" <<EOF
{"model": "$JEV_MODEL",
 "state": {"user_request": "Why does my LED blink twice as fast as expected?"},
 "questions": {"about_hardware": {"type": "noul",
   "instructions": "Is \`user_request\` a question about electronics or hardware design?"}}}
EOF
# The header goes through curl's configuration on standard input: printf is a shell builtin, so the key
# does not appear in the process list.
STATUS=$(printf 'header = "Authorization: Bearer %s"\n' "$KEY" | curl -sS --config - -o "$BODY" -w '%{http_code}' \
    -H 'Content-Type: application/json' --max-time 30 --data @"$REQUEST" "$JEV_URL") || STATUS=000
unset KEY
if [ "$STATUS" = 200 ]; then
    echo "Проверка Jev прошла: HTTP 200. Ключ работает."
else
    echo "Проверка Jev не прошла: HTTP $STATUS. Ответ сервиса (первые 300 знаков):" >&2
    head -c 300 "$BODY" >&2
    echo >&2
    exit 1
fi
