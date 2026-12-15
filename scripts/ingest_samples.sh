#!/usr/bin/env bash
set -euo pipefail
API=${API:-http://localhost:8000/api/v1}

upload() {
  curl -s -H "Authorization: Bearer ${TOKEN:?set TOKEN first}" \
    -F "file=@$1" -F "doc_type=$2" "$API/documents/upload" \
    | python3 -c 'import sys, json; print(json.load(sys.stdin)["document"]["id"])'
}
ingest() {
  curl -s -X POST "$API/knowledge/ingest" -H "Authorization: Bearer ${TOKEN:?set TOKEN first}" \
       -H "Content-Type: application/json" \
       -d "{\"document_id\":\"$1\"}" > /dev/null
}

for spec in \
  "data/samples/runbooks/payment-service-runbook.md:runbook" \
  "data/samples/incident_reports/INC-001-payment-db-pool.md:incident_report" \
  "data/samples/logs/payment-service.log:log" \
  "data/samples/configs/payment-deployment.yaml:code"; do
  file=${spec%%:*}; type=${spec##*:}
  id=$(upload "$file" "$type"); echo "$file -> $id"; ingest "$id"
done
