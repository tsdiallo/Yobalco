# Feature: OTP de Vérification (PIN Course/Livraison)

## Description

Générer un **code PIN à 4-6 chiffres** qui doit être partagé entre :
- Le client et le chauffeur (pour une course)
- L'expéditeur et le destinataire (pour une livraison)

## Cas d'usage

| Scénario | Code |
|----------|------|
| Course VTC | Le chauffeur demande le code au client |
| Livraison | Le destinataire donne le code au livreur |
| Pick-up | Code pour confirmer le bon endroit |

## Workflow

```
1. Course créée → OTP généré automatiquement
2. Chauffeur arrive → Demande OTP au client
3. Client donne OTP → Chauffeur valide
4. Course starts
```

## Implémentation

| Composant | Détail |
|-----------|--------|
| Longueur | 4-6 chiffres |
| Validité | Until course completed |
| Retry | 3 tentatives max |
| Fallback | Appel vérification |

## Nigeria (Bolt) inspiration

- PIN verification standard in ride-hailing
- Reduces wrong pickup disputes
- Builds trust

## Priorité

**P0** — Critique pour sécurité

---

*Ajouté le 2026-03-06*
