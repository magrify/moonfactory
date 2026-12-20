#!/bin/bash
label=$1; url=$2; n=$3; shift 3
for i in $(seq 1 $n); do
  curl -s -o /dev/null -A "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15" \
    -H "Accept-Encoding: gzip" \
    -w "$label run$i TTFB=%{time_starttransfer}s TOTAL=%{time_total}s SIZE=%{size_download}B CODE=%{http_code}\n" \
    "$@" "$url"
done
