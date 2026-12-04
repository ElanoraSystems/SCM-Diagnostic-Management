#!/bin/sh
# Runs before nginx starts (nginx image entrypoint hook). Tells nginx which DNS server to ask for the API's name,
# so the name is looked up when a request arrives. Without this nginx refuses to start if the API service does not
# exist yet, which is exactly what happens on a first Render deploy where both services come up together.
set -e
NS=$(awk '/^nameserver/ {print $2; exit}' /etc/resolv.conf)
case "$NS" in *:*) NS="[$NS]" ;; esac
echo "resolver ${NS:-127.0.0.11} valid=10s ipv6=off;" > /etc/nginx/conf.d/resolver.inc
