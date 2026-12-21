#!/usr/bin/env bash
# Prints the nginx file with Cloudflare's address ranges (deploy/nginx-build.conf.example includes it).
#
#   deploy/cloudflare-real-ip.sh > cloudflare-real-ip.conf
#
# It changes nothing by itself. A range that does not look like one stops the script: an empty or broken list would
# make nginx take the visitor's address from anybody or from nobody.
set -euo pipefail
# Printed at the end: a failed download must not leave half a list.
out="# Cloudflare ranges, $(date -u +%Y-%m-%d): https://www.cloudflare.com/ips-v4, https://www.cloudflare.com/ips-v6"
for list in ips-v4 ips-v6; do
    ranges="$(curl -fsS --max-time 20 "https://www.cloudflare.com/${list}")"
    count=0
    while read -r range; do
        [ -n "${range}" ] || continue
        if ! [[ "${range}" =~ ^[0-9a-f.:]+/([0-9]+)$ ]] || [ "${BASH_REMATCH[1]}" -lt 8 ]; then
            echo "неожиданная строка в списке ${list}: ${range}" >&2
            exit 1
        fi
        out+=$'\n'"set_real_ip_from ${range};"
        count=$((count + 1))
    done <<< "${ranges}"
    [ "${count}" -ge 3 ] || { echo "список ${list} слишком короткий: ${count}" >&2; exit 1; }
done
printf '%s\n' "${out}"
