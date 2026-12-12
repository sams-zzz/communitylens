# Attributions

Le cours demande de déclarer ce qui n'a pas été fait par l'équipe.

## Assistant IA

Nous avons utilisé l'assistant Claude (Anthropic) en novembre et décembre 2026. Il a généré le code, les tests, l'infrastructure et la documentation de ce dépôt, à partir d'un plan établi avec lui, ainsi que les premiers brouillons du rapport et des slides.

En décembre, il a aussi relu le projet, corrigé la recherche de messages et le cache, puis écrit le portefeuille, les alertes et l'infrastructure Azure, à partir de nos demandes.

## Travail de l'équipe

Le document `TP_Financial_AI_Analyst.md` et le premier prototype ont été préparés par un membre de l'équipe.

| Membre | Parties relues et maîtrisées | Modifications, choix et mesures personnels |
| --- | --- | --- |
| Samy Tamazirt | *à compléter* | *à compléter* |
| *à compléter* | *à compléter* | *à compléter* |
| *à compléter* | *à compléter* | *à compléter* |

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
