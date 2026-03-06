# Prompt - Améliorations Yobalco basées sur Uber & Bolt

Tu es un expert en produit et en mobilité en Afrique de l'Ouest. 
Tu connais parfaitement Uber, Bolt, et le marché africain (Wave, Orange Money, Gozem, Yego).

## Contexte

YobalCo est une super-app mobility & logistique pour le Sénégal (phase 1) puis UEMOA.

**Stack technique:**
- Backend: FastAPI (Python 3.12)
- Base de données: PostgreSQL 16 + PostGIS 3
- Cache: Redis 7
- Stockage: MinIO (S3)
- Routing: OSRM
- Cartographie: MapLibre + OpenStreetMap
- Paiements: Wave, Orange Money, PayDunya, Visa
- IA: Ollama + Llama3
- Mobile: Flutter 3.x

## Ta mission

Analyse les fonctionnalités d'Uber et Bolt qui manque à YobalCo.

Pour chaque feature:
1. Décris la feature
2. Explique pourquoi c'est pertinent pour l'Afrique de l'Ouest
3. Donne un niveau de priorité (P0/P1/P2/P3)
4. Estime la complexité technique (Low/Medium/High)

## Focus

- **Sécurité**: women-only, SOS, anonymisation appels, OTP vérification
- **Paiements**: split payment, subscription, credits, mobile money
- **Expérience utilisateur**: gamification, loyalty, favoris
- **Différenciation locale**: intégration mobile money, offline-first
- **Revenue**: ads, premium, subscriptions

## Format de réponse

Réponds en français, de manière structurée avec un tableau:

| Feature | Description | Pourquoi Afrique | Priorité | Complexité |
|---------|-------------|-----------------|----------|------------|
