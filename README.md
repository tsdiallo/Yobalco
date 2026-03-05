# YobalCo — Super-App Mobilité & Livraison P2P (Afrique de l'Ouest)

> Phase 1 : Dakar, Sénégal

## Vue d'ensemble

YobalCo est une super-application couvrant :
- **VTC** : courses voiture (Eco / Comfort / Van)
- **Covoiturage** : trajet partagé conducteur → passagers
- **Livraison P2P** : particulier → particulier (colis), avec escrow paiement + OTP sécurisé

## Architecture

```
yobalco/
├── backend/          # FastAPI + PostgreSQL/PostGIS + Redis
├── mobile/           # Flutter monorepo (3 flavors)
│   ├── packages/core          # Shared code
│   ├── packages/yobalco_client
│   ├── packages/yobalco_driver
│   └── packages/yobalco_admin
├── infra/            # Docker, Nginx, OSRM config
├── docs/             # Schéma DB, OpenAPI spec, ADRs
└── scripts/          # Utilitaires dev/ops
```

## Stack Technique

| Couche | Technologie |
|--------|-------------|
| Backend API | FastAPI (Python 3.12) + Uvicorn |
| Base de données | PostgreSQL 16 + PostGIS 3 |
| Cache / Jobs | Redis 7 |
| Temps réel | WebSocket (FastAPI native) |
| Stockage fichiers | MinIO (S3-compatible) |
| Routing / ETA | OSRM |
| Cartes | MapLibre + OpenStreetMap |
| Paiements | PayDunya + Wave + Orange Money + Visa |
| Notifications | Firebase Cloud Messaging |
| IA Support | Ollama + Llama3 + RAG |
| Frontend | Flutter 3.x — Riverpod + Freezed + go_router |

## Démarrage rapide (Dev)

```bash
# 1. Cloner et configurer l'environnement
cp backend/.env.example backend/.env

# 2. Démarrer l'infrastructure
docker-compose -f infra/docker-compose.yml up -d

# 3. Appliquer les migrations
cd backend && alembic upgrade head

# 4. Lancer le backend en développement
uvicorn app.main:app --reload --port 8000

# 5. (Flutter) Installer les dépendances
cd mobile && dart pub global activate melos
melos bootstrap

# 6. Lancer l'app client
cd mobile/packages/yobalco_client
flutter run --flavor development -t lib/main_development.dart
```

## Plan de Release

| Version | Fonctionnalités | Cible |
|---------|----------------|-------|
| **V0 — MVP Dakar** | VTC (now/scheduled) + P2P livraison + Admin console | M+3 |
| **V1 — Covoiturage + Assurance** | Covoiturage complet, assurance colis, rating étendu | M+6 |
| **V2 — Multi-villes** | Thiès, Saint-Louis, puis Abidjan | M+12 |

## Sécurité

- RBAC strict (client / driver / admin)
- JWT + refresh token rotation + device binding
- Admin 2FA obligatoire + audit logs
- KYC documents chiffrés (AES-256)
- Anti-fraude GPS, multi-comptes, anomalies comportementales
- SOS in-app + partage de trajet + contacts de confiance
