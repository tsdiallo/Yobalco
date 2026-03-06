# Analyse des Features Uber & Bolt pour YobalCo

> Généré le 6 mars 2026

## Vue d'ensemble

Cette analyse identifie les fonctionnalités d'Uber et Bolt pertinentes pour YobalCo, avec priorisation et complexité technique.

---

## 🔴 PRIORITÉ P0 (Critique - Safety)

| Feature | Description | Pourquoi Afrique | Complexité |
|---------|-------------|------------------|------------|
| **Women-Only (Femmes pour Femmes)** | Option permettant aux femmes de choisir un chauffeur femme | Sécurité féminine, marché important au Sénégal | Medium |
| **OTP Vérification (PIN)** | Code PIN à 4 chiffres pour valider course/livraison | Réduit les erreurs et fraudes | Low |
| **SOS / Bouton Urgence** | Bouton d'alerte avec geolocation | Emergences, zones isolées | Low |
| **Anonymisation Appels** | Proxy calls (numéro masqué) | Protection vie privée | Medium |
| **Ride Check** | Détection anomalie GPS/accident | Sécurité temps réel | Medium |
| **Vérification Driver** | KYC rigoureux + historique | Confiance用户 | Low |

---

## 🟠 PRIORITÉ P1 (Revenue & Engagement)

| Feature | Description | Pourquoi Afrique | Complexité |
|---------|-------------|------------------|------------|
| **Split Payment** | Diviser la note entre plusieurs personnes | Groupes, familles | Low |
| **Subscription (YobalCo Pass)** | Abonnement mensuel courses/commissions réduites | Fidélisation, revenus récurents | Medium |
| **Credits / Wallet** | Credit prepaid pour courses | Intégration Mobile Money | Low |
| **Gamification** | Points, niveaux, badges | Engagement utilisateurs | Low |
| **Favoris** | Adresses sauvegardées | Utilisation fréquente | Low |
| **Ride Later** | Réservation anticipée (30j) | Planification | Low |

---

## 🟡 PRIORITÉ P2 (Différenciation)

| Feature | Description | Pourquoi Afrique | Complexité |
|---------|-------------|------------------|------------|
| **Covoiturage (Car-sharing)** | Trajets partagés driver→passagers | Réduire coûts, impact environnemental | High |
| **Delivery P2P Etendu** | Courses, colis, courses | Existant mais à améliorer | Medium |
| **Sièges Bébé / Enfant** | Option véhicules équipés | Familles | Low |
| **Animaux Acceptés** | Pet-friendly rides | Propriétaires animaux | Low |
| **Premium / Berline** | Catégories luxe | Marché émergent Dakar | Low |
| **Zone Sécurisée** | Trusted contacts, partage trajet | Famille/amis | Low |

---

## 🟢 PRIORITÉ P3 (Future)

| Feature | Description | Pourquoi Afrique | Complexité |
|---------|-------------|------------------|------------|
| **Uber Eats-style** | Food delivery, restaurants | Revenus additionnels | High |
| **Analytics Dashboard** | Stats chauffeur détaillés | Engagement drivers | Medium |
| **Multi-villes** | Expansion Thiès, Saint-Louis, Abidjan | Croissance | High |
| **Assurance Colis** | Couverture risque livraison | Confiance utilisateurs | Medium |
| **Ads in-App** | Publicités ciblées | Revenus publicitaires | Medium |
| **Micro-crédit Drivers** | Prêts pour achat véhicule | Inclusion financière | High |
| **Éco-Routing** | Trajets CO2 faible | Conscience écologique | Low |
| **Offline Mode** | Fonctionne sans internet | Connectivité limitée | High |

---

## 📊 Tableau Récapitulatif Global

| Feature | Priorité | Complexité | Status YobalCo |
|---------|----------|------------|----------------|
| OTP Vérification | P0 | Low | À ajouter |
| Women-Only | P0 | Medium | À ajouter |
| SOS Bouton | P0 | Low | À ajouter |
| Anonymisation Appels | P0 | Medium | À ajouter |
| Split Payment | P1 | Low | À ajouter |
| Subscription/Pass | P1 | Medium | À ajouter |
| Credits Wallet | P1 | Low | À ajouter |
| Gamification | P1 | Low | À ajouter |
| Ride Later | P1 | Low | ✅ Existant |
| Covoiturage | P2 | High | V1 prévu |
| Food Delivery | P3 | High | À considérer |
| Multi-villes | P3 | High | V2 prévu |

---

## 🎯 Recommandations pour MVP (V0)

### À inclure absolument:

1. **OTP Vérification** - Simplement implementer
2. **SOS Bouton** - Critical pour confiance
3. **Split Payment** - Fort engagement
4. **Women-Only** - Différenciant fort pour Dakar

### À ajouter en V1:

5. **Subscription Pass**
6. **Credits Wallet**
7. **Gamification**

---

## 📝 Notes

- Le marché Sénégalais est sensible à la sécurité (femmes, nocturn)
- L'intégration Wave/Orange Money est un différenciant majeur vs Uber/Bolt
- Le pricing dynamique basé sur l'IA peut être un vrai avantage compétitif

---

*Document généré pour YobalCo - by Megumin 💥*
