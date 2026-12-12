# ADR 2 : Ridge plutôt que XGBoost

**Décision.** Ridge sert en production.

**Preuves, 28 titres, 2019-2026.** Erreur quadratique en log plus faible sur 22 titres sur 28, mais différence non significative (p = 0,09). Contributions exactes par feature. Pas de dépendance lourde. Le choix repose donc sur la simplicité et l'explication, pas sur une supériorité démontrée.

**Limite 1.** Les hyperparamètres de XGBoost n'ont pas été optimisés.

**Limite 2 : QLIKE.** La volatilité sur 20 jours reconduite obtient un meilleur QLIKE moyen (0,729 contre 0,810, p < 0,001). Elle surestime la cible de 0,159 en log, alors que le biais de Ridge est de 0,026 dans l'autre sens, et QLIKE punit surtout les sous-estimations. Le QLIKE médian reste favorable à Ridge (0,216 contre 0,262). Décaler Ridge de 0,1 en log suffit à repasser devant sur les deux critères (QLIKE 0,673, MAE 0,409). Détail : `results/qlike_diagnostic.json`.

**Conséquence.** Ce décalage a été évalué sur la période de test : ce n'est pas un résultat hors échantillon, et le modèle ne change donc pas. Il reste à tester un décalage estimé uniquement sur le passé, si l'usage visé est de ne pas sous-estimer le risque.
