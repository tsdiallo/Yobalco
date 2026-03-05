#!/bin/bash
# ============================================================
# YobalCo — Reset complet de la base de données
# ⚠️  DÉTRUIT toutes les données !
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "⚠️  Cette commande va effacer toutes les données de la DB."
echo -n "Confirmer ? (tapez 'oui' pour continuer) : "
read -r confirm

if [ "$confirm" != "oui" ]; then
  echo "Annulé."
  exit 0
fi

echo "🗑️  Reset de la base de données..."
docker compose -f "$ROOT_DIR/infra/docker-compose.yml" down -v postgres
docker compose -f "$ROOT_DIR/infra/docker-compose.yml" up -d postgres

echo "Attente PostgreSQL..."
until docker exec yobalco_postgres pg_isready -U yobalco -d yobalco_db &>/dev/null; do
  sleep 1
done

echo "🗄️  Ré-application des migrations..."
cd "$ROOT_DIR/backend"
source .venv/bin/activate
export DATABASE_URL="postgresql+asyncpg://yobalco:yobalco_pass@localhost:5432/yobalco_db"
alembic upgrade head

echo "✅ Base de données réinitialisée"
