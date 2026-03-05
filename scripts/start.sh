#!/bin/bash
# ============================================================
# YobalCo — Démarrage complet (après setup-mac.sh)
# ============================================================

set -e

BOLD="\033[1m"
GREEN="\033[0;32m"
BLUE="\033[0;34m"
YELLOW="\033[1;33m"
RESET="\033[0m"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

echo -e "${BOLD}🚀 Démarrage YobalCo Dev${RESET}"
echo ""

# 1. Vérifier Docker
if ! docker info &>/dev/null; then
  echo "Docker non démarré. Lancement..."
  open -a Docker
  until docker info &>/dev/null; do printf "."; sleep 1; done
  echo ""
fi

# 2. Infrastructure Docker
echo -e "${BOLD}▶ Infrastructure Docker${RESET}"
docker compose -f infra/docker-compose.yml up -d postgres redis minio --remove-orphans

# Attente DB
printf "  Attente PostgreSQL"
until docker exec yobalco_postgres pg_isready -U yobalco -d yobalco_db &>/dev/null; do
  printf "."; sleep 1
done
echo -e " ${GREEN}✓${RESET}"

printf "  Attente Redis"
until docker exec yobalco_redis redis-cli ping 2>/dev/null | grep -q PONG; do
  printf "."; sleep 1
done
echo -e " ${GREEN}✓${RESET}"

# 3. Backend FastAPI en hot-reload (dans un nouveau terminal)
echo ""
echo -e "${BOLD}▶ Backend FastAPI${RESET}"

cd "$ROOT_DIR/backend"

# Activer le venv
if [ ! -f ".venv/bin/activate" ]; then
  echo "  Environnement virtuel absent. Lancez d'abord ./scripts/setup-mac.sh"
  exit 1
fi
source .venv/bin/activate

# Exporter les variables d'env
export DATABASE_URL="postgresql+asyncpg://yobalco:yobalco_pass@localhost:5432/yobalco_db"
export REDIS_URL="redis://localhost:6379/0"
export S3_ENDPOINT_URL="http://localhost:9000"
export OSRM_BASE_URL="http://localhost:5000"
export APP_ENV="development"
export DEBUG="true"

# Charger .env s'il existe
if [ -f ".env" ]; then
  set -a
  source .env
  set +a
fi

# Migrations (silencieuses si déjà à jour)
alembic upgrade head 2>/dev/null || true

echo ""
echo -e "${GREEN}${BOLD}"
echo "  ╔══════════════════════════════════════════════╗"
echo "  ║        YobalCo Backend démarré 🎉            ║"
echo "  ╠══════════════════════════════════════════════╣"
echo "  ║  📡 API      → http://localhost:8000         ║"
echo "  ║  📚 Docs     → http://localhost:8000/docs    ║"
echo "  ║  🔌 WS       → ws://localhost:8000/ws/       ║"
echo "  ║  🪣  MinIO   → http://localhost:9001         ║"
echo "  ║                                              ║"
echo "  ║  Ctrl+C pour arrêter le backend              ║"
echo "  ╚══════════════════════════════════════════════╝"
echo -e "${RESET}"

# Démarrer uvicorn
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --reload \
  --reload-dir app \
  --log-level info \
  --use-colors
