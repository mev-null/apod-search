#!/usr/bin/env bash
# Checks the page's delivery behaviour on nginx or CloudFront.
# Usage: scripts/check-delivery.sh <base URL>
set -uo pipefail

base="${1:?usage: $0 <base URL>}"
base="${base%/}"
failures=0

pass() { printf 'ok    %s\n' "$1"; }
fail() { printf 'FAIL  %s: %s\n' "$1" "$2"; failures=$((failures + 1)); }

fetch_headers() {
    local url="$1"
    shift
    curl -sS -o /dev/null -D - "$@" "$url" | tr -d '\r' | awk '
        NR == 1 { print "status: " $2; next }
        /:/ { i = index($0, ":"); print tolower(substr($0, 1, i - 1)) substr($0, i) }'
}

header() { printf '%s\n' "$1" | sed -n "s/^$2: //p" | head -n 1; }

expect() {
    local actual
    actual="$(header "$2" "$3")"
    if [[ "$actual" == "$4" ]]; then
        pass "$1: $3 is $4"
    else
        fail "$1" "$3 is '${actual}', expected '$4'"
    fi
}

index="$(curl -sS "$base/")"
if [[ "$index" != *'<div id="root">'* ]]; then
    fail "/" "the body is not the page's index.html"
fi

# Asset names carry a build hash, so they are taken from index.html.
script="$(grep -o '/assets/[^"]*\.js' <<<"$index" | head -n 1)"
stylesheet="$(grep -o '/assets/[^"]*\.css' <<<"$index" | head -n 1)"
if [[ -z "$script" || -z "$stylesheet" ]]; then
    fail "/" "index.html names no script or stylesheet under /assets/"
fi

for path in / /search; do
    h="$(fetch_headers "$base$path")"
    expect "$path" "$h" status 200
    expect "$path" "$h" cache-control "no-cache"
    body="$(curl -sS "$base$path")"
    if [[ "$body" == "$index" ]]; then
        pass "$path: the body is index.html"
    else
        fail "$path" "the body is not index.html"
    fi
done

for path in "$script" "$stylesheet"; do
    [[ -n "$path" ]] || continue
    h="$(fetch_headers "$base$path")"
    expect "$path" "$h" status 200
    expect "$path" "$h" cache-control "public, max-age=31536000, immutable"
    h="$(fetch_headers "$base$path" -H 'Accept-Encoding: gzip')"
    expect "$path (Accept-Encoding: gzip)" "$h" content-encoding gzip
done

h="$(fetch_headers "$base/assets/does-not-exist.js")"
expect "/assets/does-not-exist.js" "$h" status 404

for path in "/v1/pictures?pageSize=1" "/v1/pictures/00000000-0000-0000-0000-000000000000"; do
    h="$(fetch_headers "$base$path")"
    case "$path" in
        */00000000-*) expect "$path" "$h" status 404 ;;
        *) expect "$path" "$h" status 200 ;;
    esac
    type="$(header "$h" content-type)"
    if [[ "$type" == application/json* || "$type" == application/problem+json* ]]; then
        pass "$path: content-type is $type"
    else
        fail "$path" "content-type is '${type}', expected the API's JSON"
    fi
    cache="$(header "$(fetch_headers "$base$path")" x-cache)"
    if [[ "$cache" == Hit* ]]; then
        fail "$path" "served from a cache (x-cache: $cache)"
    fi
done

if ((failures > 0)); then
    printf '%d check(s) failed\n' "$failures"
    exit 1
fi
echo "all checks passed"
