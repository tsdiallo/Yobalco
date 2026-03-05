#!/bin/bash
# ============================================================
# Script de démarrage rapide — environnement de développement
# ============================================================

set -e

echo "🚀 Démarrage de l'environnement YobalCo Dev"

# Vérifier les prérequis
command -v docker >/dev/null 2>&1 || { echo "❌ Docker requis"; exit 1; }
command -v docker-compose >/dev/null 2>&1 || docker compose version >/dev/null 2>&1 || { echo "❌ Docker Compose requis"; exit 1; }

# Copier .env si absent
if [ ! -f "backend/.env" ]; then
  echo "📋 Copie de .env.example → .env"
  cp backend/.env.example backend/.env
  echo "⚠️  Mettez à jour backend/.env avec vos clés API"
fi

# Démarrer l'infrastructure (sans outils optionnels)
echo "🐳 Démarrage Docker Compose..."
docker compose -f infra/docker-compose.yml up -d postgres redis minio minio-init

echo "⏳ Attente PostgreSQL..."
until docker exec yobalco_postgres pg_isready -U yobalco -d yobalco_db > /dev/null 2>&1; do
  sleep 1
done

echo "✅ PostgreSQL prêt"

# Migrations
echo "🗄️  Application des migrations Alembic..."
cd backend && alembic upgrade head && cd ..

echo ""
echo "============================================"
echo "✅ YobalCo Dev prêt !"
echo ""
echo "📡 API Backend:    http://localhost:8000"
echo "📚 API Docs:       http://localhost:8000/docs"
echo "🗄️  pgAdmin:        http://localhost:5050"
echo "🪣  MinIO Console:  http://localhost:9001"
echo ""
echo "Pour démarrer le backend en hot-reload:"
echo "  cd backend && uvicorn app.main:app --reload"
echo ""
echo "Pour les outils dev (pgAdmin, RedisInsight):"
echo "  docker compose -f infra/docker-compose.yml --profile tools up -d"
echo "============================================"
