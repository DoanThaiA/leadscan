#!/usr/bin/env bash
# Chạy trên VPS bởi GitHub Actions (hoặc tay: ./deploy/deploy.sh [commit]).
# Backup DB -> lấy code -> build + migrate + khởi động lại -> kiểm tra sức khoẻ.
set -euo pipefail
cd "$(dirname "$0")/.."

REF="${1:-origin/main}"
BK="${BACKUP_DIR:-$HOME/backups}"
mkdir -p "$BK"

echo "==> Backup DB trước khi cập nhật"
docker compose exec -T db pg_dump -U leadscan leadscan | gzip > "$BK/truoc_deploy_$(date +%F_%H%M).sql.gz"
find "$BK" -name 'truoc_deploy_*.sql.gz' -mtime +14 -delete

echo "==> Lấy code ($REF)"
git fetch --prune origin
git reset --hard "$REF"   # VPS không sửa tay; .env (gitignored) được giữ nguyên

echo "==> Build + migrate + khởi động lại"
docker compose up -d --build --remove-orphans

echo "==> Kiểm tra API"
for i in $(seq 1 30); do
  if docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" 2>/dev/null; then
    echo "API OK"; docker image prune -f >/dev/null; exit 0
  fi
  sleep 5
done
echo "API không lên sau 150s" >&2
docker compose ps; docker compose logs --tail=80 migrate api >&2
exit 1
