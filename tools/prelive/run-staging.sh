#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${QA_NAMESPACE:?Set QA_NAMESPACE to a separate staging namespace with synthetic data}"
: "${QA_CONTEXT:?Set QA_CONTEXT to the staging Kubernetes context}"
[[ "$QA_NAMESPACE" != rag && "$QA_NAMESPACE" != default ]] || { echo 'Use a dedicated QA namespace.' >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d ./buro-prelive.XXXXXXXX)
echo "Private result folder $out"
status=0
kubectl --context "$QA_CONTEXT" -n "$QA_NAMESPACE" exec -i deployment/buro-django -c django -- \
  env BURO_QA=isolated-staging BURO_QA_SHOW=synthetic python manage.py shell -c \
  'import sys; exec(compile(sys.stdin.read(),"prelive.py","exec"),{"__name__":"qa_staging"})' \
  < "$here/prelive.py" > "$out/results.jsonl" || status=$?
python3 "$here/report_prelive.py" "$out/results.jsonl" > "$out/report.html"
tail -n 1 "$out/results.jsonl"
echo "Review $out/report.html"
exit "$status"
