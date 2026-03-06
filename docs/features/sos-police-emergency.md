# Feature: SOS Urgence avec Appel Police Automatique

## Description

Un bouton d'urgence accessible depuis l'app qui permet en cas de danger de :
1. Envoyer sa localisation en temps réel
2. Lancer un appel automatique aux services de police
3. Informer un contact de confiance

## Cas d'usage

| Scénario | Utilisateur |
|----------|-------------|
| Agression | Client, Chauffeur, Livreur |
| Accident | Client, Chauffeur |
| Harcèlement | Client |
| Vol | Chauffeur, Livreur |
| Situation dangereuse | Tout utilisateur |

## Workflow

```
1. Bouton SOS activé (appuyé 3x ou long press)
    ↓
2. Géolocalisation transmise (lat, long, adresse)
    ↓
3. Appel automatique au 17 (Police) OU au numéro d'urgence défini
    ↓
4. Confirmation vocale OU
   - Si pas de réponse : envoi automatique SMS + email
    ↓
5. Contact de confiance notifié (si configuré)
    ↓
6. Enregistrement audio démarre (si activé)
```

## Confirmation System

| Étape | Action |
|-------|--------|
| 1 | Appel INITIÉ vers 17 |
| 2 | L'opérateur demande confirmation |
| 3 | Le système transmet localisation AUTOMATIQUEMENT |
| 4 | Si pas de réponse : envoi SMS au 17 avec position GPS |

## Notifications

| Contact | Type de notif |
|---------|---------------|
| Police (17) | Appel + SMS avec coords GPS |
| Contact confiance | SMS + Notification push |
| YobalCo backend | Log pour suivi |

## Implémentation Technique

### Backend (FastAPI)

```python
# Schéma Emergency
{
    "user_id": "uuid",
    "type": "sos_police|medical|fire",
    "location": {
        "lat": 14.6925,
        "long": -17.4467,
        "address": "Dakar, Senegal"
    },
    "timestamp": "ISO8601",
    "device_info": {...},
    "status": "initiated|callback_confirmed|resolved"
}
```

### APIs

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `/emergency/sos` | POST | Déclencher SOS |
| `/emergency/confirm` | POST | Confirmer emergencia |
| `/emergency/location/stream` | WS | Streaming position |
| `/emergency/contacts` | GET/POST | Gérer contacts confiance |

### Intégrations

| Service | Usage |
|---------|-------|
| Twilio / Vonage | Appel VOIP vers 17 |
| SMS API (Orange) | SMS定位 vers police |
| Firebase | Push notifications |
| PostGIS | Géocodage inverse |

### App Mobile (Flutter)

```dart
// Bouton SOS
- Position: floating button (always visible)
- Activation: long press (3 sec) OR 3 taps
- Feedback: vibration + son
- States: idle, activating, confirmed, resolved
```

## Priorité

**P0** — Critique pour sécurité et confiance

## Complexité

**Medium** — Depends on:
- Intégration VOIP/Telco
- Conformité réglementaire Senegal
- Gestion emergency calls

## Conformité Senegal

| Requirement | Action |
|------------|--------|
| Autorisation appels urgence | Traiter avec autorités |
| Conservation données | GDPR + loi Senegal |
| Numéro urgence | 17 (Police), 18 (Samu), 15 (Pompiers) |

## UI/UX

```
┌─────────────────────────────────┐
│         ⚠️ SOS URGENCE         │
│                                 │
│   📍 Localisation en cours...   │
│   🗺️ Dakar, Senegal            │
│                                 │
│   ┌─────────────────────────┐   │
│   │   🔴 APPELER 17       │   │
│   │   (Confirmer dans 5s) │   │
│   └─────────────────────────┘   │
│                                 │
│   Contact confiance:            │
│   Marie +33 6 XX XX XX XX      │
│   [Notifier]                   │
│                                 │
│   ❌ ANNULER                   │
└─────────────────────────────────┘
```

## Métriques

| KPI | Cible |
|-----|-------|
| Temps de réponse | < 30 secondes |
| Taux de confirmation | 95% |
| Localisation précise | < 10 mètres |

## Budget Estimé

| Composant | Coût估算 |
|-----------|----------|
| API VOIP | 50-100€/mois |
| SMS urgency | Inclus |
| Serveur | Inclus infra |

---

*Feature spec - YobalCo*
*Créé: 2026-03-06*
