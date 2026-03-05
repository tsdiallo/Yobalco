# YobalCo — Architecture Technique

## Vue d'ensemble

```
                    ┌─────────────────────────────────────────┐
                    │            CLIENTS                      │
                    │  [App Client]  [App Driver]  [Admin Web]│
                    └──────────────┬──────────────────────────┘
                                   │ HTTPS + WSS
                    ┌──────────────▼──────────────────────────┐
                    │          NGINX (Reverse Proxy)          │
                    └──────────────┬──────────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────────┐
                    │         FastAPI Backend (Python)        │
                    │  ┌────────────┐  ┌──────────────────┐  │
                    │  │ REST API   │  │  WebSocket       │  │
                    │  │ /v1/*      │  │  /ws/driver/*    │  │
                    │  │            │  │  /ws/track/*     │  │
                    │  └────────────┘  └──────────────────┘  │
                    │  ┌──────────────────────────────────┐   │
                    │  │         Services Métier           │   │
                    │  │  Matching | Pricing | Escrow     │   │
                    │  │  OTP      | Payment Providers    │   │
                    │  └──────────────────────────────────┘   │
                    └──┬────────────┬──────────────┬──────────┘
                       │            │              │
           ┌───────────▼──┐  ┌─────▼────┐  ┌─────▼─────────┐
           │  PostgreSQL   │  │  Redis   │  │    MinIO       │
           │  + PostGIS    │  │  Cache   │  │  (S3-compat)   │
           │  (Données)    │  │  Pub/Sub │  │  Photos/Docs   │
           └───────────────┘  └──────────┘  └───────────────┘
                    │
           ┌────────▼────────────────────────────────────────┐
           │              Services Externes                   │
           │  OSRM (Routing)  | Ollama (IA Support)          │
           │  Wave Money      | Orange Money | PayDunya      │
           │  Termii (SMS)    | Firebase FCM                 │
           └──────────────────────────────────────────────────┘
```

## Flux Métier Critiques

### 1. Course VTC

```
Client → POST /rides (pickup, dropoff, category)
      → MatchingService.find_drivers() [PostGIS ST_DWithin + OSRM ETA]
      → Driver assigné (meilleur score: distance + rating)
      → WS notification driver
      → Driver: accept → arrived → start → complete
      → Payment capture → Driver wallet crédité
      → Rating possible 48h
```

### 2. Livraison P2P (Escrow + OTP)

```
Expéditeur → POST /deliveries (pickup, dropoff, parcel_info)
           → OTP pickup généré (4 chiffres, bcrypt hash)
           → OTP dropoff généré (4 chiffres, bcrypt hash)
           → Paiement initié → Escrow LOCKED

Matching   → MatchingService.find_couriers() [capacité véhicule + distance]
           → Coursier notifié

Collecte   → Coursier: POST /verify-pickup-otp {otp: "XXXX"}
           → OTP vérifié → Status: in_transit

Livraison  → Coursier: POST /verify-dropoff-otp {otp: "YYYY"}
           → OTP vérifié → Status: delivered
           → EscrowService.release_escrow() → Driver wallet crédité
```

### 3. Covoiturage

```
Conducteur → POST /carpools (route, horaire, places, prix)
          → Passager: GET /carpools?origin=...&dest=...
          → Passager: POST /carpools/{id}/book
          → OTP embarquement généré (QR code)

Départ    → Conducteur: POST /carpools/{id}/depart
          → Validation OTP passagers
          → Status: departed → completed
          → Paiements libérés (10% commission)
```

### 4. WebSocket Tracking

```
Driver App     Backend           Client App
    │     GPS ping (JSON)   │         │
    │────────────────────►  │         │
    │                       │  Broadcast to subscribers
    │                       │ ──────────────────────►
    │                       │  {lat, lng, heading, eta}
    │                       │         │
    │     (every 3s)        │         │
```

## Sécurité

### RBAC
| Action | client | driver | admin |
|--------|--------|--------|-------|
| Créer course | ✅ | ❌ | ✅ |
| Accepter course | ❌ | ✅ | ❌ |
| Voir profils KYC | ❌ | ❌ | ✅ |
| Suspendre utilisateur | ❌ | ❌ | ✅ |
| Libérer escrow manuellement | ❌ | ❌ | ✅ |

### Anti-fraude
- **GPS Spoofing** : Détection par vitesse impossible (>150km/h entre 2 pings)
- **Multi-comptes** : Device binding (1 device_id ↔ 1 compte actif)
- **Anomalies** : Score comportemental (annulations répétées, no-show)
- **OTP Brute force** : Max 3 tentatives puis OTP invalidé

## Plan de Release

### V0 — MVP Dakar (M+3)
- [x] Authentification OTP
- [x] VTC (Eco/Comfort/Van)
- [x] Livraison P2P + Escrow + OTP
- [x] Tracking temps réel WebSocket
- [x] Wave Money + PayDunya
- [x] Console Admin (KYC, véhicules, disputes)

### V1 — Covoiturage + Assurance (M+6)
- [ ] Covoiturage complet (recherche, réservation, QR embarquement)
- [ ] Assurance colis intégrée (partenaire TBD)
- [ ] Orange Money complet
- [ ] Programme fidélité (YobalCo Points)
- [ ] Wallet client (pas seulement driver)

### V2 — Multi-villes / Multi-pays (M+12)
- [ ] Thiès + Saint-Louis
- [ ] Abidjan (Côte d'Ivoire) — adapter à CIE/MTN Money
- [ ] API partenaires (B2B livraison)
- [ ] Marketplace services additionnels
