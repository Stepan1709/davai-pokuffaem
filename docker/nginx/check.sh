#!/usr/bin/env bash
# Checks the rules of nginx.conf with stand-ins for the site and the storage: they answer with
# what they were asked. Needs Docker only: bash docker/nginx/check.sh
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1
IMAGE="$(sed -n 's/^ *image: \(nginxinc.*\)$/\1/p' ../../compose.prod.yaml)"
NET="nginx-check-$$"
here="$(pwd -W 2>/dev/null || pwd)"
failed=0

cleanup() {
  docker rm -f "$NET-proxy" "$NET-echo" "$NET-other" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker network create "$NET" >/dev/null
echo_up() {
  docker run -d --name "$NET-echo" --network "$NET" --network-alias web --network-alias s3 \
    -v "$here/echo.conf:/etc/nginx/conf.d/default.conf:ro" "$IMAGE" >/dev/null
}
echo_up
docker run -d --name "$NET-proxy" --network "$NET" --network-alias proxy \
  -v "$here/nginx.conf:/etc/nginx/nginx.conf:ro" "$IMAGE" >/dev/null

ask() { docker exec "$NET-echo" curl -s -i -m 5 "$@" | tr -d '\r'; }
expect() { # what is checked, a pattern, the answer; "!pattern" must not be there
  local ok=1
  if [[ "$2" == !* ]]; then grep -qiE -- "${2#!}" <<<"$3" && ok=0; else grep -qiE -- "$2" <<<"$3" || ok=0; fi
  if [[ $ok == 1 ]]; then echo "ok    $1"; else echo "FAIL  $1"; sed 's/^/      /' <<<"$3" | head -15; failed=1; fi
}

for _ in $(seq 1 30); do ask http://proxy:8080/nginx-health | grep -q "200 OK" && break; sleep 0.3; done
own="$(docker inspect -f "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}" "$NET-echo")"

page="$(ask -H 'X-Forwarded-For: 6.6.6.6' -H 'Host: localhost:8000' 'http://proxy:8080/catalog?q=1')"
expect "a page comes from the site"              '^seen-by: web'                 "$page"
expect "the site learns the real address"        "^seen-for: ${own//./\\.}\$"    "$page"
expect "an address made up by the visitor goes"  '!6\.6\.6\.6'                   "$page"
expect "the site sees the host that was asked"   '^seen-host: localhost:8000$'   "$page"
expect "the path and the query are kept"         '^seen-uri: /catalog\?q=1$'     "$page"
expect "the version of nginx is not told"        '!^server: nginx/'              "$page"
expect "pages are compressed"                    '^content-encoding: gzip'       "$(ask -o /dev/null -D - -H 'Accept-Encoding: gzip' http://proxy:8080/)"

photo="$(ask -H 'Authorization: AWS x' -H 'Cookie: session=secret' 'http://proxy:8080/media/photos/ab-1_m.webp?acl')"
expect "a photo comes from the storage"          '^seen-uri: /davai-photos/photos/ab-1_m\.webp$'     "$photo"
expect "the storage gets no cookie"              '^seen-cookie: none$'           "$photo"
expect "the storage gets no signature"           '^seen-auth: none$'             "$photo"
expect "a photo is not run as a page"            "^content-security-policy: default-src 'none'" "$photo"
expect "an avatar has its own bucket"            '^seen-uri: /davai-avatars/avatars/x\.webp$' "$(ask http://proxy:8080/media/avatars/x.webp)"
expect "photos are only read"                    '!seen-by|^HTTP/1.1 2'          "$(ask -X PUT http://proxy:8080/media/photos/x.webp)"
expect "the bucket is not listed"                '^HTTP/1.1 404'                 "$(ask http://proxy:8080/media/photos/)"
expect "other buckets are out of reach"          '!seen-by: s3'                  "$(ask --path-as-is http://proxy:8080/media/photos/../../secret/x)"
expect "a missing photo is a plain 404"          '!seen-by'                      "$(ask http://proxy:8080/media/photos/missing.webp)"

ask http://proxy:8080/boards/join/zq7zq1 >/dev/null; ask http://proxy:8080/year/zq7zq2/__data.json >/dev/null
many="$(docker exec "$NET-echo" sh -c 'for i in $(seq 1 150); do echo "url = http://proxy:8080/"; echo "output = /dev/null"; done > /tmp/many; curl -s -Z --parallel-max 50 -w "%{http_code}\n" -K /tmp/many' | sort | uniq -c)"
expect "a normal burst goes through"             '[0-9]+ 200'                    "$many"
expect "a flood is refused with 429"             '[0-9]+ 429'                    "$many"
log="$(docker logs "$NET-proxy" 2>/dev/null)"
expect "the log keeps no tokens from links"      '!q=1|acl|zq7zq'               "$log"
expect "but tells that such a link was opened"   'GET /boards/join/\*\*\*"'      "$log"

# The site made anew gets another address, as its former one is taken by now.
docker rm -f "$NET-echo" >/dev/null
docker run -d --name "$NET-other" --network "$NET" --entrypoint sleep "$IMAGE" 60 >/dev/null
echo_up
for _ in $(seq 1 15); do
  moved="$(ask http://proxy:8080/ || true)"
  grep -q "200 OK" <<<"$moved" && break
  sleep 1
done
expect "the site is found at its new address"    '^HTTP/1.1 200'                 "$moved"

docker rm -f "$NET-echo" >/dev/null
down="$(docker run --rm --network "$NET" --entrypoint curl "$IMAGE" -s -i -m 15 http://proxy:8080/)"
expect "while the site restarts, it says so"     '^HTTP/1.1 503'                 "$down"
expect "and asks to come back"                   '^retry-after:'                 "$down"
exit $failed
