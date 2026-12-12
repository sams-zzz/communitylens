# Attributions

## Travail de l'équipe

Le document `TP_Financial_AI_Analyst.md` et le premier prototype ont été préparés par un membre de l'équipe.

## Données

| Source | Usage | Remarque |
| --- | --- | --- |
| Yahoo Finance via yfinance | Évaluation, prévisions et scénarios | Non affilié à Yahoo ; vérifier les conditions d'usage |
| Hacker News via Algolia | Messages de la communauté | Pseudonymes non conservés |
| [plotly/datasets, all_stocks_5yr.csv](https://github.com/plotly/datasets) | Première évaluation et démo hors ligne | Prix de 2013 à 2018 |
| `evaluation_data/demo_posts.jsonl` | Démo hors ligne | **Messages fictifs**, écrits pour la démo |
| SEC EDGAR, Reddit | Optionnels | Adaptateurs écrits, désactivés par défaut |

## Composants principaux

FastAPI, Pydantic, scikit-learn, XGBoost, pandas, NumPy, yfinance, azure-identity, boto3, Streamlit, Plotly, pytest, moto, Terraform.

## Idées reprises

- Modèle HAR, baseline : Corsi (2009).
- Test de Diebold et Mariano (1995).
- Intervalles conformes adaptatifs : Gibbs et Candès (2021).
- Simulation historique filtrée, pour les scénarios : Barone-Adesi, Giannopoulos et Vosper (1999).
