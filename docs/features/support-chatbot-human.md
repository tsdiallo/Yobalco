# Feature: Support Client à Deux Niveaux (Chatbot + Appel Humain)

## Description

Système de support client en deux étapes :
1. **Niveau 1** : Chatbot IA (Ollama) pour réponses instantanées 24/7
2. **Niveau 2** : Appel téléphonique avec un agent humain si le chatbot ne résout pas le problème

Inspiré d'Uber mais adapté au marché Sénégalais (WhatsApp, appels audio, connectivité).

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    USER (App Flutter)                        │
│  ┌─────────────────────────────────────────────────────┐    │
│  │         Support Chat Interface                      │    │
│  │  - Chatbot Ollama (Niveau 1)                     │    │
│  │  - Bouton "Parler à un humain" (Niveau 2)        │    │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      BACKEND (FastAPI)                       │
│  ┌──────────────┐    ┌──────────────┐    ┌────────────┐  │
│  │ Chat Service │───▶│ Ollama LLM  │    │ Ticket Sys │  │
│  │              │    │ (Local AI)   │    │            │  │
│  └──────────────┘    └──────────────┘    └────────────┘  │
│         │                                        │          │
│         ▼                                        ▼          │
│  ┌──────────────┐                       ┌──────────────┐   │
│  │  WhatsApp    │                       │   Twilio     │   │
│  │  Integration │                       │  (VOIP)      │   │
│  └──────────────┘                       └──────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                  OPERATEURS HUMAINS                          │
│  - Team support YobalCo                                    │
│  - Available via appel VOIP                                │
└─────────────────────────────────────────────────────────────┘
```

## Niveau 1 : Chatbot Ollama

### Fonctionnalités

| Capacité | Description |
|----------|-------------|
| **FAQ** | Questions fréquentes (prix, paiements, annulations) |
| **Tracking** | Suivre une course/livraison |
| **Problèmes courants** | Paiement échoué, driver pas arrivé |
| **Règlement disputes** | Résoudre conflits mineurs |
| **Multilingue** | Français, Wolof, Anglais |

### Prompt Système

```
Tu es un agent de support YobalCo, une super-app de mobilité et livraison au Sénégal.
Ta mission est d'aider les utilisateurs de manière bienveillante et efficace.

Règles:
- Réponds en français ou en wolof selon la langue de l'utilisateur
- Sois concis et clair
- Si tu ne peux pas résoudre le problème, propose de transférer vers un agent humain
- Ne donne jamais d'informations financières sensibles
- Sois patient avec les utilisateurs novices

Contexte YobalCo:
- VTC: courses Eco, Comfort, Van
- Livraison P2P: envoi de colis entre particuliers
- Paiements: Wave, Orange Money, PayDunya, espèces
- Zones: Dakar (phase 1)
```

### Intégration Ollama

```python
# Backend - Service chatbot
from ollama import Client

client = Client(host='http://localhost:11434')

def chat_with_ollama(user_message: str, context: dict) -> str:
    response = client.chat(
        model='llama3.2',
        messages=[
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': user_message}
        ]
    )
    return response['message']['content']
```

### Fallback Automatique

Le chatbot escalate automatiquement si :
- 3 messages sans résolution
- Mots clés sensibles : "arnaque", "police", "plainte", "urgent"
- Score de confiance < 0.5

## Niveau 2 : Appel Téléphone Humain

### Déclencheurs

| Trigger | Action |
|---------|--------|
| Utilisateur clique "Parler à un humain" | Création ticket + appel |
| Échec chatbot (3 msgs) | Proposition automatique |
| Mots clés sensibles | Escalade immédiate |
| Demande explicite | Transfert direct |

### Processus d'Appel

```
1. Ticket créé avec contexte complet
   - Historique chat
   - Données utilisateur
   - Détails du problème
   
2. Recherche agent disponible
   - Round-robin ou
   - Agent spécialisé (technique, paiement, dispute)
   
3. Appel VOIP via Twilio
   - Numéro masqué (保护隐私)
   - Enregistrement (consentement)
   
4. Résolution
   - Agent résout le problème
   - Création rapport
   - Feedback utilisateur
```

### Disponibilité

| Période | Disponibilité |
|---------|--------------|
| 8h - 22h (Tous les jours) | ✅ Agents humains |
| 22h - 8h | 🤖 Chatbot uniquement (sauf urgence) |

## Canaux de Support

| Canal | Utilisation |
|-------|-------------|
| **In-app Chat** | Principal (Niveau 1 → Niveau 2) |
| **WhatsApp** | Alternatif (très populaire au Sénégal) |
| **Appel Vocal** | Niveau 2 seulement |
| **Email** | Tier 3 (non urgent) |

## Fonctionnalités Spécial Senegal

### Adaptation Locale

| Feature | Description |
|---------|-------------|
| **WhatsApp Integration** | Support via WhatsApp (92% pénétration) |
| **Langue Locale** | Français, Wolof, Serer |
| **Appels Audio** | Préféré aux appels vidéo (data) |
| **Offline Chat** | Fonctionne avec faible connectivité |
| **SMS Fallback** | Si pas d'internet |

### Numéro Vert

| Service | Numéro |
|---------|--------|
| Support général | 80 000 XXX (gratuit) |
| Urgences | 17 (Police) - redirection |
| Litiges | Via l'app uniquement |

## Interface Utilisateur (Flutter)

### Écran Support

```
┌────────────────────────────────────────┐
│  ← Retour     Support YobalCo          │
├────────────────────────────────────────┤
│                                        │
│  ┌──────────────────────────────────┐  │
│  │ 🤖 YobalCo Assistant           │  │
│  │ Bonjour! Comment puis-je vous  │  │
│  │ aider aujourd'hui?              │  │
│  └──────────────────────────────────┘  │
│                                        │
│  [💬 Questions fréquentes]              │
│  [📦 Suivre ma livraison]              │
│  [🚗 Ma course]                        │
│  [💳 Problème paiement]                │
│                                        │
│  ┌──────────────────────────────────┐  │
│  │ Tapez votre message...          │  │
│  └──────────────────────────────────┘  │
│                                        │
│  ──────────────────────────────────    │
│  │ Cette conversation nécessite     │  │
│  │ une aide humaine.               │  │
│  │ [Parler à un humain 📞]        │  │
│  └──────────────────────────────────┘  │
└────────────────────────────────────────┘
```

### Écran Niveau 2

```
┌────────────────────────────────────────┐
│  ← Retour     Appel en cours...       │
├────────────────────────────────────────┤
│                                        │
│         👤                            │
│    Agent Mamadou                       │
│    Disponibile                        │
│                                        │
│    ┌────────────────────────────┐    │
│    │  Durée: 00:01:23           │    │
│    └────────────────────────────┘    │
│                                        │
│    Problème: Course annulée           │
│    Ref: #REQ-2024-XXXX              │
│                                        │
│    [💬 Chat]  [📞 Audio]  [❌ Raccrocher]│
│                                        │
└────────────────────────────────────────┘
```

## Métriques KPIs

| Métrique | Cible |
|----------|-------|
| Temps de réponse chatbot | < 5 secondes |
| Taux de résolution chatbot | 70% |
| Temps d'attente niveau 2 | < 2 minutes |
| Satisfaction utilisateur | > 4.0/5 |
| Taux d'escalade | < 30% |

## Budget Estimé

| Composant | Coût估算 |
|-----------|----------|
| Ollama (serveur) | Inclus |
| Twilio VOIP | 500-1000€/mois |
| Agents support (2) | 800-1500€/mois |
| WhatsApp Business API | ~40€/mois |

## Priorité

**P1** — Critical pour confiance utilisateur

## Complexité

**Medium-High**
- Intégration Ollama
- Gestion tickets
- Orchestration appels VOIP
- Formation agents

---

*Feature spec - YobalCo Support System*
*Créé: 2026-03-06*
