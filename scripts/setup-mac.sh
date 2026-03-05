#!/bin/bash
# ============================================================
# YobalCo — Setup macOS (première installation)
# Installe tous les prérequis et configure l'environnement
# Usage : chmod +x scripts/setup-mac.sh && ./scripts/setup-mac.sh
# ============================================================

set -e

BOLD="\033[1m"
GREEN="\033[0;32m"
YELLOW="\033[1;33m"
RED="\033[0;31m"
BLUE="\033[0;34m"
RESET="\033[0m"

info()    { echo -e "${BLUE}ℹ️  $1${RESET}"; }
success() { echo -e "${GREEN}✅ $1${RESET}"; }
warn()    { echo -e "${YELLOW}⚠️  $1${RESET}"; }
error()   { echo -e "${RED}❌ $1${RESET}"; exit 1; }
step()    { echo -e "\n${BOLD}▶ $1${RESET}"; }

echo -e "${BOLD}"
echo "  ╔══════════════════════════════════════╗"
echo "  ║     YobalCo — Setup macOS            ║"
echo "  ║  Super-App Mobilité & Livraison P2P  ║"
echo "  ╚══════════════════════════════════════╝"
echo -e "${RESET}"

# Aller à la racine du projet (le script peut être appelé depuis n'importe où)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"
info "Répertoire projet : $ROOT_DIR"

# ============================================================
# 1. Homebrew
# ============================================================
step "Homebrew"
if ! command -v brew &>/dev/null; then
  info "Installation de Homebrew..."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  # Ajouter Homebrew au PATH (Apple Silicon)
  if [[ $(uname -m) == "arm64" ]]; then
    echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
    eval "$(/opt/homebrew/bin/brew shellenv)"
  fi
else
  success "Homebrew déjà installé ($(brew --version | head -1))"
fi

# ============================================================
# 2. Docker Desktop
# ============================================================
step "Docker Desktop"
if ! command -v docker &>/dev/null; then
  info "Installation de Docker Desktop..."
  brew install --cask docker
  info "Ouverture de Docker Desktop (nécessite votre mot de passe)..."
  open -a Docker
  echo ""
  warn "Docker Desktop s'ouvre. Attendez qu'il démarre (icône de baleine dans la barre de menu)."
  echo -n "  Appuyez sur ENTRÉE quand Docker est prêt... "
  read -r
else
  success "Docker déjà installé ($(docker --version | cut -d' ' -f3 | tr -d ','))"
  # S'assurer que Docker tourne
  if ! docker info &>/dev/null; then
    info "Démarrage de Docker Desktop..."
    open -a Docker
    echo -n "  Attendez Docker puis appuyez sur ENTRÉE... "
    read -r
  fi
fi

# ============================================================
# 3. Python 3.12 + uv (gestionnaire de paquets ultra-rapide)
# ============================================================
step "Python 3.12 + uv"
if ! command -v uv &>/dev/null; then
  info "Installation de uv (gestionnaire Python moderne)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.cargo/bin:$PATH"
  source "$HOME/.cargo/env" 2>/dev/null || true
fi

if ! command -v python3.12 &>/dev/null && ! uv python list 2>/dev/null | grep -q "3.12"; then
  info "Installation de Python 3.12..."
  uv python install 3.12
fi
success "Python 3.12 disponible"

# ============================================================
# 4. Dépendances backend Python
# ============================================================
step "Dépendances backend Python"
cd "$ROOT_DIR/backend"

if [ ! -f ".venv/bin/activate" ]; then
  info "Création de l'environnement virtuel Python 3.12..."
  uv venv --python 3.12 .venv
fi

info "Installation des dépendances Python (via uv — rapide)..."
# Installer depuis pyproject.toml sans Poetry (plus simple sur Mac)
uv pip install --python .venv/bin/python \
  fastapi uvicorn[standard] pydantic[email] pydantic-settings \
  sqlalchemy[asyncio] asyncpg alembic geoalchemy2 \
  redis[hiredis] httpx \
  "python-jose[cryptography]" "passlib[bcrypt]" \
  python-multipart boto3 pyotp \
  shapely pyproj cryptography structlog \
  prometheus-fastapi-instrumentator slowapi \
  aiosqlite  # Pour les tests SQLite

success "Dépendances backend installées"
cd "$ROOT_DIR"

# ============================================================
# 5. Flutter (optionnel — pour le développement mobile)
# ============================================================
step "Flutter SDK (optionnel)"
if command -v flutter &>/dev/null; then
  success "Flutter déjà installé ($(flutter --version 2>/dev/null | head -1 | cut -d' ' -f2))"
else
  warn "Flutter non installé."
  echo -n "  Installer Flutter pour le développement mobile ? [o/N] "
  read -r install_flutter
  if [[ "$install_flutter" =~ ^[Oo]$ ]]; then
    info "Installation de Flutter via Homebrew..."
    brew install --cask flutter
    # Melos pour le monorepo
    dart pub global activate melos
    echo 'export PATH="$PATH:$HOME/.pub-cache/bin"' >> ~/.zprofile
    source ~/.zprofile 2>/dev/null || true
    success "Flutter installé"
  else
    info "Flutter ignoré. Vous pouvez l'installer plus tard avec : brew install --cask flutter"
  fi
fi

# ============================================================
# 6. Fichier .env
# ============================================================
step "Configuration .env"
cd "$ROOT_DIR"
if [ ! -f "backend/.env" ]; then
  cp backend/.env.example backend/.env
  success "Fichier backend/.env créé depuis .env.example"
  warn "Pensez à mettre vos clés API dans backend/.env avant de passer en production"
else
  success "backend/.env déjà présent"
fi

# ============================================================
# 7. Démarrage de l'infrastructure Docker
# ============================================================
step "Démarrage infrastructure Docker (postgres, redis, minio)"
docker compose -f infra/docker-compose.yml up -d postgres redis minio minio-init --remove-orphans

info "Attente de PostgreSQL..."
until docker exec yobalco_postgres pg_isready -U yobalco -d yobalco_db &>/dev/null; do
  printf "."
  sleep 1
done
echo ""
success "PostgreSQL prêt"

info "Attente de Redis..."
until docker exec yobalco_redis redis-cli ping 2>/dev/null | grep -q PONG; do
  printf "."
  sleep 1
done
echo ""
success "Redis prêt"

# ============================================================
# 8. Migrations Alembic
# ============================================================
step "Migrations base de données"
cd "$ROOT_DIR/backend"
# Utiliser le python du venv
source .venv/bin/activate
# Pointer vers la DB Docker
export DATABASE_URL="postgresql+asyncpg://yobalco:yobalco_pass@localhost:5432/yobalco_db"
alembic upgrade head 2>/dev/null || {
  warn "Alembic migrations ignorées (pas encore de fichier de révision)."
  warn "Créez la première migration avec : alembic revision --autogenerate -m 'init'"
}
deactivate
cd "$ROOT_DIR"

# ============================================================
# RÉSUMÉ
# ============================================================
echo ""
echo -e "${BOLD}${GREEN}"
echo "  ╔══════════════════════════════════════════════╗"
echo "  ║           ✅ Setup terminé !                 ║"
echo "  ╚══════════════════════════════════════════════╝"
echo -e "${RESET}"
echo ""
echo -e "  ${BOLD}Démarrer YobalCo :${RESET}"
echo -e "    ${GREEN}./scripts/start.sh${RESET}                 # Tout démarrer"
echo ""
echo -e "  ${BOLD}Services disponibles :${RESET}"
echo -e "    📡 API Backend    → ${BLUE}http://localhost:8000${RESET}"
echo -e "    📚 Swagger Docs   → ${BLUE}http://localhost:8000/docs${RESET}"
echo -e "    🪣  MinIO Console  → ${BLUE}http://localhost:9001${RESET}  (admin/minioadmin)"
echo ""
echo -e "  ${BOLD}Commandes utiles :${RESET}"
echo -e "    ${YELLOW}./scripts/start.sh${RESET}       # Démarrer tout"
echo -e "    ${YELLOW}./scripts/stop.sh${RESET}        # Arrêter tout"
echo -e "    ${YELLOW}./scripts/logs.sh${RESET}        # Voir les logs"
echo -e "    ${YELLOW}./scripts/test.sh${RESET}        # Lancer les tests"
echo ""
