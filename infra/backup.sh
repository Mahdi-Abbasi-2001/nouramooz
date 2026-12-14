#!/bin/sh
# A compressed database dump every day; the last 14 are kept. Copy them off the server too.
set -eu
(set -o pipefail) 2>/dev/null && set -o pipefail   # a failed dump must not count as a backup
while true; do
  file="/backups/nouramooz-$(date +%Y%m%d-%H%M).sql.gz"
  if pg_dump --clean --if-exists | gzip > "$file.part" && [ -s "$file.part" ]; then
    mv "$file.part" "$file"
    ls -1t /backups/*.sql.gz | tail -n +15 | xargs -r rm --
  else
    echo "backup failed" >&2
    rm -f "$file.part"
  fi
  sleep 86400
done
