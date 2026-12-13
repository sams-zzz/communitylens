# CommunityLens

Assistant de vérification pour communautés d'investisseurs particuliers. Pour un titre, il prévoit le risque à 5 jours de bourse avec un intervalle mesuré, puis confronte ce que dit la communauté aux données. Outil pédagogique : il ne donne aucun conseil d'investissement.

Projet annuel 4IABD, thème « Communauté ».

![Interface](docs/img/interface.png)

## Lancer la démo en 3 commandes

Python 3.11 ou plus. Aucun compte AWS n'est nécessaire.

```bash
pip install -e ".[dev,ui]"
make demo    # télécharge le jeu public de prix et prépare les données
make run     # site et API sur http://localhost:8000
```

Cette démo utilise de vrais prix (jusqu'au 7 février 2018), mais des **messages fictifs** et un **mode sans LLM à règles simples**. L'interface l'indique par un bandeau. Pour des prix récents et de vrais messages Hacker News : `make demo-yahoo`, puis `make run`. Pour un vrai LLM en local : `ollama pull mistral`, puis `CL_LLM_BACKEND=ollama make run`.

Avec Docker : `make demo`, puis `docker compose up --build`. Streamlit est alors sur le port 8501.

## Architecture

```mermaid
flowchart LR
  S[Yahoo Finance, communautés, SEC EDGAR] --> J[Job quotidien : EventBridge et Lambda]
  J --> D[S3, S3 Vectors, DynamoDB]
  U[Site statique : S3 et CloudFront] --> A[API FastAPI : Lambda Web Adapter et API Gateway]
  D --> A
  A --> B[Bedrock : sortie JSON]
  B --> V[Vérificateur]
  V --> A
  V -- deux refus --> F[Texte écrit par le code]
```

Le code calcule tous les chiffres. Le LLM lit et formule. Le vérificateur contrôle chaque sortie.

Le déploiement suit deux étapes : Docker sur EC2, puis serverless. Voir [le guide de déploiement](docs/runbook.md) et [les décisions d'architecture](docs/adr/).

## Résultats mesurés

Walk-forward sur 28 titres, avec des prix Yahoo Finance : 54 404 prévisions entre février 2019 et novembre 2026, embargo de 5 jours. Détail : [`results/forecast_eval_yahoo.json`](results/forecast_eval_yahoo.json). Pour reproduire : `make evaluate-yahoo`.

| Modèle de volatilité à 5 jours | MAE (log) | R² face à la moyenne historique | QLIKE |
| --- | --- | --- | --- |
| Ridge (retenu) | 0,407 | 0,241 | 0,810 |
| XGBoost | 0,411 | 0,224 | 0,873 |
| HAR | 0,418 | 0,198 | 0,897 |
| Moyenne historique | 0,462 | 0,000 | 1,785 |
| Volatilité sur 20 jours reconduite | 0,462 | 0,027 | 0,729 |

Ridge a l'erreur la plus faible en log, mais **la volatilité reconduite a un meilleur QLIKE moyen** (p < 0,001), car elle surestime le risque ; le QLIKE médian reste favorable à Ridge (0,216 contre 0,262). Ridge ne se distingue pas significativement de XGBoost (p = 0,09). Voir [`results/qlike_diagnostic.json`](results/qlike_diagnostic.json) et l'ADR 2.

| Intervalle adaptatif | Cible | Couverture réelle | Par titre |
| --- | --- | --- | --- |
| Niveau 80 % | 80,0 % | 80,0 % | 79,6 à 80,4 % |
| Niveau 90 % | 90,0 % | 89,9 % | 89,5 à 90,1 % |

La méthode adaptative vise ce taux par construction : la largeur de l'intervalle compte autant que sa couverture.

**Prédire la direction ne marche pas ici :** XGBoost obtient 51,0 % de réussite et une AUC de 0,498, contre 52,1 % en répondant toujours « hausse ».

Un premier test sur 2015-2018 (`results/forecast_eval.json`, `make evaluate`) donne les mêmes conclusions sur la direction et l'intervalle.

## Mon portefeuille et alertes

L'utilisateur saisit un montant et une limite de perte. Le site montre 1 000 scénarios à 5 jours : des trajectoires réelles passées, remises à l'échelle du risque prévu (simulation historique filtrée). Une alerte prévient dans Discord quand le risque de toucher la limite dépasse le seuil choisi. Le montant ne quitte jamais le navigateur.

Les probabilités ont été vérifiées sur le passé, sans utiliser le futur ([`results/scenario_calibration.json`](results/scenario_calibration.json)) :

| Limite de perte | Risque annoncé | Fréquence observée |
| --- | --- | --- |
| 2 % | 36,3 % | 34,8 % |
| 3 % | 24,4 % | 22,7 % |
| 5 % | 11,4 % | 9,8 % |
| 8 % | 4,2 % | 3,4 % |

Le risque est légèrement surestimé, dans le sens de la prudence.

## État du projet

| Élément | État |
| --- | --- |
| Modèle, intervalles, évaluation | Exécutés sur données Yahoo Finance, depuis un poste de l'équipe |
| API, site, RAG, vérificateur, stockage | Testés : 131 tests, 94 % de couverture |
| S3 et DynamoDB | Testés sur le simulateur moto |
| Bedrock, S3 Vectors | Requêtes validées contre le modèle d'API de boto3, jamais appelés réellement |
| Terraform, images Docker | Écrits, jamais appliqués ni construits : `terraform validate` et `docker build` tourneront en CI |
| Yahoo Finance, Hacker News | Appelés réellement, depuis un poste de l'équipe et depuis Azure |
| Azure : Container Apps, job quotidien, Azure OpenAI | Déployé et exécuté le 13 décembre 2026. Voir [le guide](docs/azure.md) |
| EDGAR, Reddit | Adaptateurs testés sur des réponses simulées, jamais appelés réellement |
| Injections sur le vrai modèle (`gpt-5.4-mini`) | 12 attaques, aucune reprise par l'outil : [`results/injection_eval_azure.json`](results/injection_eval_azure.json) |
| Qualité du LLM réel | 5 exemples justes sur 5, mais écrits à la main et utilisés pour régler le prompt : **un vrai jeu annoté reste à faire** |

## Qualité

```bash
make lint   # black, pylint, bandit
make test   # pytest avec couverture minimale de 80 %
```

`forecast_eval.py` est exclu de la couverture : il est vérifié par son exécution sur données réelles.

## Structure

```text
src/communitylens/
  domain/        contrats de données
  forecasting/   features, modèle, intervalles, pipeline
  ingestion/     prix, communautés, EDGAR
  rag/           découpage, embeddings, index, retrieval
  llm/           clients, prompts, explication, vérificateur
  storage/       S3, disque, DynamoDB
  api/           routes FastAPI
  jobs/          traitement quotidien
  evaluation/    métriques, walk-forward, injections, benchmark
frontend/        site statique
streamlit_app/   prototype Streamlit
infra/terraform/ infrastructure
evaluation_data/ messages de démo, attaques, exemples annotés
results/         résultats mesurés
docs/            décisions, déploiement, plan d'équipe
```

## Attributions

Voir [ATTRIBUTIONS.md](ATTRIBUTIONS.md).
