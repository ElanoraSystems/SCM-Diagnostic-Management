#!/bin/sh
# Runs before nginx starts (nginx image entrypoint hook). Tells nginx which DNS server to ask for the API's name,
# so the name is looked up when a request arrives. Without this nginx refuses to start if the API service does not
# exist yet, which is exactly what happens on a first Render deploy where both services come up together.
set -e
NS=$(awk '/^nameserver/ {print $2; exit}' /etc/resolv.conf)
case "$NS" in *:*) NS="[$NS]" ;; esac
SUFFIX=""
# nginx's resolver ignores the DNS search domain, but Render's private names (e.g. scm-api-0wwh) only resolve through it.
# On Render, append the first search domain to a bare BACKEND_HOST. Elsewhere (docker compose) the name is used as is.
if [ -n "$RENDER" ] && [ -n "$BACKEND_HOST" ] && [ "${BACKEND_HOST#*.}" = "$BACKEND_HOST" ]; then
  SEARCH=$(awk '/^search/ {print $2; exit}' /etc/resolv.conf)
  [ -n "$SEARCH" ] && SUFFIX=".$SEARCH"
fi
{
  echo "resolver ${NS:-127.0.0.11} valid=10s ipv6=off;"
  echo "set \$backend_suffix \"$SUFFIX\";"
} > /etc/nginx/conf.d/resolver.inc
