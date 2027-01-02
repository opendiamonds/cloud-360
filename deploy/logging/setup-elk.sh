#!/usr/bin/env bash
# 在既有的 ELK 上加入 Cloud-360 的日誌空間。在日誌主機上執行，可重跑。
#   ./setup-elk.sh <Elasticsearch 網址> <Kibana 網址> [保留天數，預設 14]
# 只新增或更新 cloud360 開頭的項目，不動其他系統的索引、帳號與 Kibana 設定。
# 密碼以輸入方式取得，經 stdin 傳給 curl，不出現在行程列表。
set -euo pipefail

[ $# -ge 2 ] || { sed -n '2,5p' "$0"; exit 1; }
ES="${1%/}"; KIBANA="${2%/}"; DAYS="${3:-14}"
case "${ES}" in https://*) ;; *) echo "Elasticsearch 必須使用 https，請先開啟 TLS 與登入功能。" >&2; exit 1 ;; esac
[[ "${DAYS}" =~ ^[1-9][0-9]*$ ]] || { echo "保留天數必須是正整數" >&2; exit 1; }

tmp="$(mktemp -d)"; trap 'rm -rf "${tmp}"' EXIT
tls=(); fingerprint=""
code="$(curl -sS -o /dev/null -w '%{http_code}' "${ES}" 2>/dev/null || true)"
if [ "${code}" = 000 ]; then
  # 自簽憑證：取出憑證鏈最後一張（CA），算出收集程式要用的指紋。
  hostport="${ES#https://}"; hostport="${hostport%%/*}"
  [[ "${hostport}" == *:* ]] || hostport="${hostport}:443"
  openssl s_client -connect "${hostport}" -showcerts </dev/null 2>/dev/null |
    awk '/BEGIN CERT/{c="";f=1} f{c=c $0 "\n"} /END CERT/{f=0;last=c} END{printf "%s",last}' > "${tmp}/ca.crt"
  [ -s "${tmp}/ca.crt" ] || { echo "連不到 ${ES}" >&2; exit 1; }
  tls=(--cacert "${tmp}/ca.crt")
  curl -sS "${tls[@]}" -o /dev/null "${ES}" || {
    echo "憑證驗證失敗：網址須與憑證內的名稱或 IP 相符，且伺服器須送出含 CA 的憑證鏈。" >&2; exit 1; }
  fingerprint="$(openssl x509 -in "${tmp}/ca.crt" -noout -fingerprint -sha256 | sed 's/.*=//; s/://g' | tr 'A-F' 'a-f')"
fi

read -rsp "elastic 帳號的密碼（不會顯示）：" ADMIN_PASSWORD; echo
auth() { local p="${ADMIN_PASSWORD//\\/\\\\}"; printf 'user = "elastic:%s"\n' "${p//\"/\\\"}"; }
send() { # 代碼不是 2xx 就印出伺服器的說明並中止（不用 --fail-with-body，舊版 curl 沒有）
  local c; c="$(curl -sS -K <(auth) -H 'Content-Type: application/json' -o "${tmp}/out" -w '%{http_code}' "$@")"
  case "${c}" in 2??) ;; *) echo "失敗（${c}）：" >&2; cat "${tmp}/out" >&2; exit 1 ;; esac
}
es() { send ${tls[@]+"${tls[@]}"} -X "$1" "${ES}$2" --data-binary @-; } # METHOD PATH < body
kb() { send -k -H 'kbn-xsrf: setup' -X "$1" "${KIBANA}$2" --data-binary @-; }
exists() { # ES 路徑是否存在
  local c; c="$(curl -sS ${tls[@]+"${tls[@]}"} -K <(auth) -o /dev/null -w '%{http_code}' "${ES}$1")"
  case "${c}" in 200) return 0 ;; 404) return 1 ;; *) echo "查詢 $1 失敗（${c}）" >&2; exit 1 ;; esac
}

send ${tls[@]+"${tls[@]}"} "${ES}/"
version="$(sed -n 's/.*"number" *: *"\([0-9.]*\)".*/\1/p' "${tmp}/out")"
# 資料流的保留天數（lifecycle）從 8.14 起正式支援。
if [ "$(printf '8.14.0\n%s\n' "${version}" | sort -V | head -1)" != 8.14.0 ]; then
  echo "Elasticsearch ${version} 太舊，需要 8.14 以上。" >&2; exit 1
fi

# 解析等級與登入稽核欄位，讓 Kibana 可以直接用欄位篩選。
es PUT /_ingest/pipeline/cloud360-logs <<'JSON'
{"processors":[
  {"grok":{"field":"message","ignore_failure":true,
    "patterns":["^(?<log.level>DEBUG|INFO|WARNING|ERROR|CRITICAL):(?:(?<log.logger>[A-Za-z_][A-Za-z0-9_.]*):)?"]}},
  {"grok":{"field":"message","ignore_failure":true,
    "patterns":["auth_audit action=%{WORD:auth.action} user_id=%{NOTSPACE:auth.user_id}"]}},
  {"grok":{"field":"message","ignore_failure":true,
    "patterns":["\"%{WORD:http.method} (?<url.path>[^ ?\"]+)[^\"]*\" %{INT:http.status:int}"]}}
]}
JSON

# 標點一律斷開：預設斷詞會把「模組:訊息」黏成一個字，只搜訊息會找不到。
es PUT /_index_template/cloud360-logs <<JSON
{"index_patterns":["cloud360-logs"],"data_stream":{},"priority":500,
 "template":{
  "lifecycle":{"data_retention":"${DAYS}d"},
  "settings":{"index.auto_expand_replicas":"0-1","index.default_pipeline":"cloud360-logs",
   "analysis":{
    "tokenizer":{"log_split":{"type":"char_group","tokenize_on_chars":["whitespace","punctuation","symbol"]}},
    "analyzer":{"log_text":{"type":"custom","tokenizer":"log_split","filter":["lowercase"]}}}},
  "mappings":{
   "dynamic_templates":[{"strings":{"match_mapping_type":"string","mapping":{"type":"keyword","ignore_above":1024}}}],
   "properties":{"@timestamp":{"type":"date"},"message":{"type":"text","analyzer":"log_text"}}}}}
JSON
# 資料流已存在時，範本只影響新索引，保留天數要另外套用。
if exists /_data_stream/cloud360-logs; then
  printf '{"data_retention":"%sd"}' "${DAYS}" | es PUT /_data_stream/cloud360-logs/_lifecycle
fi

# 獨立的 Kibana 空間：開發人員登入後只看得到 Cloud-360。
if [ "$(curl -sSk -K <(auth) -o /dev/null -w '%{http_code}' "${KIBANA}/api/spaces/space/cloud360")" = 404 ]; then
  kb POST /api/spaces/space <<<'{"id":"cloud360","name":"Cloud-360"}'
fi
kb POST /s/cloud360/api/data_views/data_view <<<'{"override":true,"data_view":{"id":"cloud360-logs","name":"Cloud-360 staging","title":"cloud360-logs","timeFieldName":"@timestamp"}}'
kb POST /s/cloud360/api/data_views/default <<<'{"data_view_id":"cloud360-logs","force":true}'

# 收集端只能新增日誌，不能讀、改、刪。
es PUT /_security/role/cloud360_shipper <<'JSON'
{"cluster":["monitor"],"indices":[{"names":["cloud360-logs"],"privileges":["auto_configure","create_doc"]}]}
JSON
# 開發人員唯讀，且只限 Cloud-360 的日誌。
kb PUT /api/security/role/cloud360_reader <<'JSON'
{"elasticsearch":{"indices":[{"names":["cloud360-logs"],"privileges":["read","view_index_metadata"]}]},
 "kibana":[{"spaces":["cloud360"],"base":["read"]}]}
JSON

# 已存在的帳號不改密碼，重跑才不會讓收集程式與開發人員突然登不進去。
shipper_note="（沿用原本的密碼，不必更新）"; reader_note="${shipper_note}"
if ! exists /_security/user/cloud360_shipper; then
  shipper_note="$(openssl rand -hex 32)"
  printf '{"password":"%s","roles":["cloud360_shipper"]}' "${shipper_note}" | es PUT /_security/user/cloud360_shipper
fi
if ! exists /_security/user/cloud360_reader; then
  reader_note="$(openssl rand -hex 16)"
  printf '{"password":"%s","roles":["cloud360_reader"]}' "${reader_note}" | es PUT /_security/user/cloud360_reader
fi

cat <<OUT

完成。到 GitHub repo 的 Settings → Environments → staging-logs 設定
（不要放在 repo 層級的 Secrets，那裡任何分支都讀得到）：

[Environment secrets]
LOG_ES_URL            ${ES}
LOG_ES_CA_FINGERPRINT ${fingerprint:-（不必設定，憑證由公開機構簽發）}
LOG_SHIPPER_PASSWORD  ${shipper_note}

[Environment variables]
LOG_STACK_VERSION     ${version}

開發人員登入 Kibana：${KIBANA}/s/cloud360/app/discover
帳號 cloud360_reader   密碼 ${reader_note}
密碼只顯示這一次，請存進密碼管理工具。
OUT
