#!/bin/sh
# Relance les jobs d'une exécution CI arrêtés par GitHub lui-même (aucune machine macOS libre, panne réseau pendant un
# téléchargement), au plus 6 fois, 15 minutes après l'arrêt : une pénurie de machines macOS peut durer deux heures
# (1.10.5 : cinq tentatives), et une relance immédiate retombe dedans. Un vrai échec n'est jamais relancé.
#   sh packaging/ci_retry.sh <id de l'exécution> <tentative> [--dry-run]     (GH_TOKEN et GITHUB_REPOSITORY requis)
set -eu
run=$1
attempt=$2
repo=${GITHUB_REPOSITORY:?}
if [ "$attempt" -ge 7 ]; then
  echo "déjà $attempt tentatives : pas de relance"
  exit 0
fi
reason=""
jobs=$(gh api "repos/$repo/actions/runs/$run/attempts/$attempt/jobs" --paginate \
  --jq '.jobs[] | select(.conclusion == "cancelled" or .conclusion == "failure") | .id')
for id in $jobs; do
  if gh api "repos/$repo/check-runs/$id/annotations" --jq '.[].message' |
    grep -qiE 'not acquired by Runner|lost communication with the server'; then
    reason="machine indisponible"
  fi
done
# panne réseau : seulement dans les étapes en échec (téléchargement de FFmpeg, LibreOffice, dépendances…)
if [ -z "$reason" ] && gh run view "$run" --attempt "$attempt" --log-failed -R "$repo" 2>/dev/null |
  grep -qE 'Network is unreachable|nodename nor servname provided|Temporary failure in name resolution|Could not resolve host'; then
  reason="panne réseau"
fi
if [ -z "$reason" ]; then
  echo "échec réel (ni machine indisponible, ni panne réseau) : pas de relance"
  exit 0
fi
echo "tentative $attempt arrêtée par $reason : relance des jobs en échec dans 15 minutes"
if [ "${3:-}" != "--dry-run" ]; then
  sleep 900
  gh run rerun "$run" --failed -R "$repo"
fi
