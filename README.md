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

## Démarrage rapide sur macOS 🍎

### Première installation (une seule fois)
```bash
git clone <repo-url> yobalco && cd yobalco
chmod +x scripts/*.sh
./scripts/setup-mac.sh
```
Installe automatiquement : Homebrew, Docker Desktop, Python 3.12, dépendances Python, et démarre la base de données.

### Lancer YobalCo au quotidien
```bash
./scripts/start.sh       # Démarre Docker + migrations + backend hot-reload
```

### Autres commandes
```bash
./scripts/stop.sh        # Arrêter l'infrastructure Docker
./scripts/logs.sh        # Voir les logs (tous les services)
./scripts/logs.sh redis  # Logs d'un service spécifique
./scripts/test.sh        # Tous les tests + rapport couverture
./scripts/test.sh unit   # Tests unitaires seulement
./scripts/reset-db.sh    # Reset complet DB (⚠️ détruit les données)
```

### URLs après démarrage
| Service | URL | Credentials |
|---------|-----|-------------|
| API Backend | http://localhost:8000 | — |
| Swagger Docs | http://localhost:8000/docs | — |
| MinIO Console | http://localhost:9001 | admin / minioadmin |

### (Optionnel) Développement Flutter mobile
```bash
# Flutter installé via setup-mac.sh (option)
cd mobile && melos bootstrap

# App client
cd packages/yobalco_client
flutter run -t lib/main_development.dart

# App driver
cd packages/yobalco_driver
flutter run -t lib/main_development.dart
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
