# 🚀 YobalCo — Super-App Mobilité & Logistique pour l'Afrique de l'Ouest

<p align="center">
  <img src="https://img.shields.io/badge/Version-V0.1.0--MVP-blue?style=for-the-badge" alt="Version">
  <img src="https://img.shields.io/badge/Plateforme-iOS_Android_WEB-green?style=for-the-badge" alt="Platform">
  <img src="https://img.shields.io/badge/Licence-PROPRIETARY-red?style=for-the-badge" alt="License">
  <img src="https://img.shields.io/badge/Statut-EN_DÉVELOPPEMENT-orange?style=for-the-badge" alt="Status">
</p>

---

## 🎯 Vision

> **Transformer la mobilité et la logistique en Afrique de l'Ouest** en offrant une plateforme unifiée qui connecte conducteurstrouveurs, livreurs et clients — le tout soutenu par une intelligence artificielle de pointe.

YobalCo n'est pas juste une application de transport. C'est un **écosystème complet** qui répond aux besoins réels des populations africaines :
- 🚗 **Transport personnel** (VTC)
- 🚙 **Covoiturage** (share rides, reduce costs)
- 📦 **Livraison P2P** (colis entre particuliers)
- 🤖 **IA intelligente** (pricing dynamique, routing optimisé, assistance)

---

## 💡 Problème & Solution

### Le Problème

| Challenge | Impact |
|-----------|--------|
| Fragmentation des services | 5+ apps needed pour différents besoins |
| Paiements complexes | Cash dominant, pas de solutions unifiées |
| Prix opaques | Pas de tarification transparente |
| Manque de confiance | Risques pour les deux parties |
| IA sous-exploitée | Routing inefficace, matching suboptimal |

### Notre Solution

| Solution | Bénéfice |
|----------|----------|
| Super-app unique | 1 app pour tous les besoins |
| Multi-paiements | Wave, Orange Money, PayDunya, Visa |
| Pricing dynamique | IA calcule le prix optimal en temps réel |
| Escrow + OTP | Transactions sécurisées |
| Matching AI |IA optimise les correspondances |

---

## 🌎 Marché Cible

### Phase 1 : Sénégal
| Ville | Population | Potentiel |
|-------|------------|-----------|
| Dakar | 3+ M | Marché initial |

### Phase 2 : Expansion UEMOA
| Pays | Villes |
|------|--------|
| Côte d'Ivoire | Abidjan |
| Mali | Bamako |
| Burkina Faso | Ouagadougou |
| Niger | Niamey |

### Opportunité
- **500M+** personnes en Afrique de l'Ouest
- **<5%** de pénétration ride-hailing vs 50%+ en Asie
- **Explosion** mobile money (Wave, Orange Money)

---

## 📱 Fonctionnalités

### V0 — MVP (Dakar)

| Feature | Description | Status |
|---------|-------------|--------|
| 🚗 **VTC** | Courses instantanées (Eco, Comfort, Van) | ✅ |
| 📅 **VTC Réservé** | Réservation à l'avance | ✅ |
| 📦 **Livraison P2P** | Envoi de colis entre particuliers | ✅ |
| 💳 **Paiements** | Wave, Orange Money, Cash | ✅ |
| 🔐 **KYC** | Vérification identité | ✅ |
| ⭐ **Ratings** | Système de notation | ✅ |
| 📍 **Suivi GPS** | Tracking en temps réel | ✅ |

### V1 — Prochaines Versions

| Feature | Description | Cible |
|---------|-------------|-------|
| 🚙 **Covoiturage** | Trajets partagés | V1 |
| 🛡️ **Assurance** | Couverture colis trajet | V1 |
| 📊 **Analytics** | Dashboard chauffeur | V1 |
| 🤖 **IA Avancée** | Pricing dynamique, prédiction demande | V1 |
| 🌐 **Multi-villes** | Thiès, Saint-Louis | V2 |

### V2 — Vision

| Feature | Description |
|---------|-------------|
| 🌆 **Expansion** | Multi-pays UEMOA |
| 🏦 **Services Financiers** | Micro-crédit drivers |
| 📦 **Logistique B2B** | Livraison e-commerce |
| 🏥 **Health Transport** | VTC médical |

---

## 🛠️ Architecture Technique

```
┌─────────────────────────────────────────────────────────────────┐
│                         FRONTEND                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   Client    │  │   Driver    │  │    Admin    │              │
│  │   (Flutter) │  │  (Flutter)  │  │  (Web Vue)  │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                         BACKEND                                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   FastAPI   │  │   WebSocket │  │     IA      │              │
│  │  (Python)   │  │   (Temps)   │  │   (Ollama)  │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
│                              │                                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │ PostgreSQL  │  │    Redis    │  │   MinIO     │              │
│  │  + PostGIS  │  │   (Cache)   │  │   (S3)      │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       INFRASTRUCTURE                             │
│         Docker  │  Nginx  │  OSRM  │  MapLibre + OSM           │
└─────────────────────────────────────────────────────────────────┘
```

---

## 💻 Stack Technique

| Couche | Technologie | Justification |
|--------|------------|--------------|
| **Backend API** | FastAPI (Python 3.12) | Performance, async, auto-docs |
| **Base de données** | PostgreSQL 16 + PostGIS 3 | Géospatial, robustesse |
| **Cache & Jobs** | Redis 7 | Performance, queues |
| **Temps réel** | WebSocket | Live tracking |
| **Stockage** | MinIO (S3) | Fichiers, images KYC |
| **Routing** | OSRM | Itinéraires, ETA |
| **Cartographie** | MapLibre + OSM | Maps offline-first |
| **Paiements** | PayDunya, Wave, Orange Money, Visa | Multi-modes |
| **Notifications** | FCM (Firebase) | Push notifications |
| **IA/ML** | Ollama + Llama3 + RAG | Support bot, prédiction |
| **Mobile** | Flutter 3.x | iOS + Android mono-repo |
| **State** | Riverpod | Gestion d'état réactive |
| **Auth** | JWT + Refresh Tokens |Sécurisé |

---

## 🚀 Démarrage Rapide

### Prérequis

| Outil | Version |
|-------|---------|
| Docker | 24+ |
| Python | 3.12+ |
| Flutter | 3.x |
| Git | 2.x |

### Installation

```bash
# 1. Cloner le repo
git clone https://github.com/tsdiallo/Yobalco.git
cd Yobalco

# 2. Configuration initiale
cp .env.example .env
# Éditer .env avec vos配置

# 3. Lancer l'infrastructure
docker compose up -d

# 4. Lancer le backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload

# 5. Lancer le mobile
cd mobile
flutter pub get
flutter run
```

### URLs de Développement

| Service | URL | Description |
|---------|-----|-------------|
| API Backend | http://localhost:8000 | FastAPI |
| Swagger Docs | http://localhost:8000/docs | API Documentation |
| Admin Panel | http://localhost:3000 | Dashboard admin |
| MinIO Console | http://localhost:9001 | Stockage fichiers |
| Mailhog | http://localhost:8025 | Tests emails |

---

## 📁 Structure du Projet

```
Yobalco/
├── backend/                    # API FastAPI
│   ├── app/
│   │   ├── api/             # Endpoints
│   │   ├── core/            # Config, auth
│   │   ├── models/          # SQLModel
│   │   ├── services/        # Business logic
│   │   └── ai/              # Ollama integration
│   ├── alembic/             # Migrations DB
│   ├── tests/               # Tests unitaires
│   └── requirements.txt
│
├── mobile/                    # Flutter monorepo
│   ├── packages/
│   │   ├── core/           # Shared code (DTOs, utils)
│   │   ├── yobalco_client/ # App client
│   │   ├── yobalco_driver/ # App chauffeur
│   │   └── yobalco_admin/  # Panel admin
│   └── melos.yaml
│
├── infra/                     # Docker & co
│   ├── docker-compose.yml
│   ├── nginx/
│   └── postgres/
│
├── docs/                     # Documentation
│   ├── db/                  # Schéma base de données
│   ├── api/                 # OpenAPI spec
│   └── adr/                 # Architecture Decision Records
│
└── scripts/                  # Scripts utilitaires
    ├── setup.sh
    ├── start.sh
    ├── stop.sh
    └── test.sh
```

---

## 🔐 Sécurité

| Mécanisme | Implémentation |
|-----------|----------------|
| **Auth** | JWT + refresh tokens + device binding |
| **Rôle** | RBAC (client, driver, admin) |
| **Paiements** | Escrow + OTP |
| **Données** | Chiffrement AES-256 documents KYC |
| **Anti-fraude** | GPS anomaly detection, multi-account detection |
| **2FA** | Obligatoire pour admins |
| **Audit** | Logs complets toutes les actions |

---

## 📊 Métriques & KPIs

### V0 — MVP (3 mois)

| KPI | Cible |
|-----|-------|
| Utilisateurs | 10,000 |
| Courses/jour | 500 |
| Chauffeurs actifs | 200 |
| Taux de complétion | 95% |
| Note moyenne | 4.5/5 |

### V1 (6 mois)

| KPI | Cible |
|-----|-------|
| Utilisateurs | 50,000 |
| Courses/jour | 5,000 |
| Chauffeurs | 1,000 |
| Villes | 3 (Dakar, Thiès, Saint-Louis) |

---

## 🤝 Contribuer

### Comment participer

1. **Fork** le projet
2. Créer une branche (`feature/your-feature`)
3. **Commit** avec messages conventionnels
4. **Pull Request** vers `main`

### Standards de Code

- **Backend** : Black, isort, mypy
- **Mobile** : flutter_lint
- **Commits** : Conventional Commits

---

## 📞 Contact

| Canal | Contact |
|-------|---------|
| **Email** | contact@yobalco.com |
| **Site** | https://yobalco.com |
| **LinkedIn** | YobalCo |

---

## ⚠️ Avertissements

- Ce projet est en **développement actif**
- Les fonctionnalités peuvent changer
- Pour usage **production**, une licence est requise
- Les paiements via Wave/Orange Money nécessitent des accords commerciaux

---

## 📝 Licence

> PROPRIETARY — Tous droits réservés © 2026 YobalCo

Pour toute demande de licence ou partenariat : contact@yobalco.com

---

<p align="center">
  <strong>Build with ❤️ for Africa 🌍</strong>
</p>

---

## 🛡️ Nouvelles Features (2026)

### 🔐 Sécurité

| Feature | Description | Status |
|---------|-------------|--------|
| **OTP Vérification** | Code PIN pour valider course/livraison | ✅ Spec |
| **SOS Urgence** | Bouton urgence avec appel police automatique | ✅ Spec |
| **Women-Only** | Option femme pour femme | ✅ Spec |
| **Anonymisation appels** | Proxy calls pour protéger vie privée | ✅ Spec |

### 🎧 Support Client

| Feature | Description | Status |
|---------|-------------|--------|
| **Chatbot Ollama** | IA locale pour support 24/7 | ✅ Spec |
| **Support Humain** | Appel avec agent si chatbot échoue | ✅ Spec |
| **WhatsApp Support** | Support via WhatsApp | ✅ Spec |
| **Multilingue** | Français, Wolof, Anglais | ✅ Spec |

### 💰 Paiements & Revenue

| Feature | Description | Status |
|---------|-------------|--------|
| **Split Payment** | Diviser note entre plusieurs personnes | ✅ Spec |
| **Credits/Wallet** | Crédit prepaid via Mobile Money | ✅ Spec |
| **Subscription Pass** | Abonnement mensuel | ✅ Spec |

---

## 📚 Documentation

| Document | Description |
|----------|-------------|
| [FEATURES.md](./docs/FEATURES.md) | Index des features |
| [OTP Verification](./docs/features/otp-verification.md) | Spec technique OTP |
| [SOS Emergency](./docs/features/sos-police-emergency.md) | Spec technique SOS |
| [Support System](./docs/features/support-chatbot-human.md) | Spec support 2 niveaux |
| [Uber/Bolt Analysis](./docs/features/analysis-uber-bolt.md) | Analyse comparative |

---

## 🚀 Roadmap

- **V0 (M+3)** : MVP Dakar - VTC + Livraison P2P + Sécurité (OTP, SOS)
- **V1 (M+6)** : Covoiturage + Subscription + Support IA
- **V2 (M+12)** : Multi-villes UEMOA

---

## 🤝 Contribuer

1. Fork le projet
2. Créer une branche feature
3. Soumettre une PR

---

*Dernière mise à jour: 2026-03-06*
