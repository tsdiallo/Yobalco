#!/bin/bash
# ============================================================
# Script de préparation des données OSRM pour Dakar, Sénégal
# Utilise les données OpenStreetMap
# ============================================================

set -e

OSRM_DATA_DIR="./infra/osrm_data"
OSM_FILE="senegal-latest.osm.pbf"
OSM_URL="https://download.geofabrik.de/africa/senegal-latest.osm.pbf"

echo "🗺️  Préparation OSRM pour le Sénégal (Dakar Phase 1)"

mkdir -p "$OSRM_DATA_DIR"

# 1. Télécharger les données OSM Sénégal
if [ ! -f "$OSRM_DATA_DIR/$OSM_FILE" ]; then
  echo "📥 Téléchargement des données OSM Sénégal..."
  curl -L "$OSM_URL" -o "$OSRM_DATA_DIR/$OSM_FILE"
else
  echo "✅ Données OSM déjà présentes"
fi

# 2. Extraction OSRM
echo "⚙️  Extraction OSRM (profile voiture)..."
docker run -t -v "$(pwd)/$OSRM_DATA_DIR:/data" \
  ghcr.io/project-osrm/osrm-backend:v5.27.1 \
  osrm-extract -p /opt/car.lua /data/$OSM_FILE

# 3. Partitionnement
echo "⚙️  Partitionnement..."
docker run -t -v "$(pwd)/$OSRM_DATA_DIR:/data" \
  ghcr.io/project-osrm/osrm-backend:v5.27.1 \
  osrm-partition /data/senegal-latest.osrm

# 4. Customisation (MLD algorithm)
echo "⚙️  Customisation..."
docker run -t -v "$(pwd)/$OSRM_DATA_DIR:/data" \
  ghcr.io/project-osrm/osrm-backend:v5.27.1 \
  osrm-customize /data/senegal-latest.osrm

# Renommer pour correspondre à la config docker-compose
mv "$OSRM_DATA_DIR/senegal-latest.osrm" "$OSRM_DATA_DIR/dakar-latest.osrm" 2>/dev/null || true

echo "✅ OSRM prêt! Démarrez le service avec: docker-compose up osrm"
