#!/bin/bash
# ============================================================
# YobalCo — Lancer les tests backend
# Usage : ./scripts/test.sh [unit|integration|all]
# ============================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

SUITE="${1:-all}"

cd "$ROOT_DIR/backend"
source .venv/bin/activate

export APP_ENV=test
export DATABASE_URL="sqlite+aiosqlite:///:memory:"
export REDIS_URL="redis://localhost:6379/0"
export JWT_SECRET_KEY="test-secret-key"
export ENCRYPTION_KEY="test-encryption-key-32-bytes!!!!!"

echo "🧪 Tests YobalCo Backend — suite: $SUITE"
echo ""

case "$SUITE" in
  unit)
    python -m pytest tests/unit/ -v --tb=short
    ;;
  integration)
    python -m pytest tests/integration/ -v --tb=short
    ;;
  all|*)
    python -m pytest tests/ -v --tb=short \
      --cov=app \
      --cov-report=term-missing \
      --cov-report=html:htmlcov \
      -x  # Arrêter au premier échec
    echo ""
    echo "📊 Rapport de couverture : backend/htmlcov/index.html"
    ;;
esac
