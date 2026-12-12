# ADR 1 : prévoir la volatilité plutôt que la direction

**Contexte.** Le prototype prédisait la hausse du lendemain, avec une confiance tirée de la probabilité du modèle. Les notes du professeur posent la question « confiance ? » et évoquent une régression.

**Décision.** Le modèle principal prévoit la volatilité réalisée à 5 jours. Le classifieur de direction reste uniquement comme contre-preuve.

**Preuves.** Sur 28 titres de 2019 à 2026 : direction à 51,0 % contre 52,1 % pour « toujours hausse », AUC de 0,498. Volatilité : R² de 0,241 face à la moyenne historique.

**Conséquences.** Le produit ne répond plus à « faut-il s'attendre à une hausse ? ». Il répond à « à quel point cela risque-t-il de bouger ? ».
