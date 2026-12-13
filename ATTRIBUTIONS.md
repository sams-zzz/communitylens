# Attributions

Ce fichier déclare ce qui ne vient pas de l'équipe : aide de l'IA, données, logiciels et méthodes.

## Usage de l'IA

### Pour réaliser le projet

Nous avons utilisé l'assistant Claude (Anthropic) en novembre et décembre 2026. À partir de nos demandes et d'un plan établi avec lui, il a :

- relu le projet en décembre, puis corrigé la recherche de messages et le cache ;
- écrit le portefeuille, les alertes Discord et l'infrastructure Azure, et réalisé le déploiement ;
- lancé les évaluations ajoutées en décembre : scénarios, attaques et classement du LLM.

### Dans le produit

Le site utilise `gpt-5.4-mini`, par Azure OpenAI, pour classer les affirmations et rédiger les analyses. Il ne calcule aucun chiffre, et notre code contrôle ses réponses.

## Travail de l'équipe

Le document `TP_Financial_AI_Analyst.md` et le premier prototype ont été préparés par un membre de l'équipe.

## Données

| Source | Usage | Remarque |
| --- | --- | --- |
| Yahoo Finance, via yfinance | Prévisions, scénarios et évaluation | Projet non affilié à Yahoo ; vérifier les conditions d'usage |
| Hacker News, via Algolia | Messages de la communauté | Pseudonymes non conservés |
| [plotly/datasets, all_stocks_5yr.csv](https://github.com/plotly/datasets) | Première évaluation et démo hors ligne | Prix de 2013 à 2018 |
| `evaluation_data/demo_posts.jsonl` | Démo hors ligne | **Messages fictifs**, écrits pour la démo |
| SEC EDGAR, Reddit | Optionnels | Connecteurs écrits, désactivés par défaut |

Les attaques et les exemples annotés de `evaluation_data/` ont été écrits pour ce projet.

## Logiciels et services

- **Application :** FastAPI, Pydantic, Uvicorn, Requests.
- **Données et modèle :** pandas, NumPy, scikit-learn, XGBoost, PyArrow, yfinance.
- **Interface :** polices Schibsted Grotesk et Newsreader, par Google Fonts ; Streamlit et Plotly pour le prototype.
- **Cloud :** Terraform, Docker, GitHub Actions, Azure, azure-identity ; boto3 pour l'ancienne version AWS.
- **Alertes :** webhooks Discord.
- **Qualité :** pytest, moto, Black, Pylint, Bandit.

## Méthodes reprises

- Modèle HAR, utilisé comme référence : Corsi (2009).
- Test de comparaison de prévisions : Diebold et Mariano (1995).
- Intervalles conformes adaptatifs : Gibbs et Candès (2021).
- Simulation historique filtrée, pour les scénarios : Barone-Adesi, Giannopoulos et Vosper (1999).
