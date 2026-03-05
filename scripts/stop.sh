#!/bin/bash
# ============================================================
# YobalCo — Arrêt de l'infrastructure
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "🛑 Arrêt de YobalCo..."
docker compose -f "$ROOT_DIR/infra/docker-compose.yml" down
echo "✅ Infrastructure arrêtée (données conservées)"
echo ""
echo "Pour supprimer aussi les volumes (reset complet) :"
echo "  docker compose -f infra/docker-compose.yml down -v"
