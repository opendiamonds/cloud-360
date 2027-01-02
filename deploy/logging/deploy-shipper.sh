#!/usr/bin/env bash
# 在 staging 主機安裝／更新日誌收集程式，由 deploy.yml 的 ship-logs job 呼叫。
# 設定只經環境變數傳入；密碼不寫檔、不出現在指令參數。
set -euo pipefail

fail() { echo "::warning::日誌沒有送到 ELK：$1（網站部署不受影響）"; exit 1; }

missing=""
for name in LOG_ES_URL LOG_STACK_VERSION LOG_SHIPPER_PASSWORD; do
  [ -n "${!name:-}" ] || missing="${missing} ${name}"
done
[ -z "${missing}" ] || fail "缺少設定${missing}"

case "${LOG_ES_URL}" in
  https://*) ;;
  *) fail "LOG_ES_URL 必須是 https，否則密碼與日誌會以明文傳送" ;;
esac

# 部署紀錄是公開的：整串網址 GitHub 會自動遮蔽，單獨出現的主機位址要另外要求。
host="${LOG_ES_URL#https://}"; echo "::add-mask::${host%%[:/]*}"

compose() { docker compose -f "$(dirname "$0")/shipper/docker-compose.yml" "$@"; }

compose up -d --build || fail "收集程式啟動失敗"
compose exec -T filebeat filebeat test output --strict.perms=false || fail "連不上 Elasticsearch，或帳號被拒"
echo "日誌收集正常"
