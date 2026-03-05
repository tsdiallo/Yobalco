#!/bin/bash
# ============================================================
# YobalCo — Afficher les logs des services Docker
# Usage : ./scripts/logs.sh [postgres|redis|minio|backend]
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

SERVICE="${1:-}"  # Optionnel : filtrer un service

if [ -n "$SERVICE" ]; then
  docker compose -f "$ROOT_DIR/infra/docker-compose.yml" logs -f "$SERVICE"
else
  docker compose -f "$ROOT_DIR/infra/docker-compose.yml" logs -f --tail=50
fi
