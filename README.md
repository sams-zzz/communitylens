# CommunityLens

**Une communauté d'investisseurs affirme quelque chose : est-ce que les données le confirment ?**

CommunityLens suit 28 grandes actions américaines. Pour chacune, il prévoit le risque des 5 prochains jours de bourse, confronte les messages de Hacker News aux données de marché, et montre ce que ce risque représente sur votre argent.

C'est un outil pédagogique : il ne prédit pas si une action va monter et ne donne aucun conseil d'investissement. Projet annuel 4IABD, thème « Communauté ».

**[Ouvrir le site](https://communitylens-api.icyisland-7094751d.italynorth.azurecontainerapps.io)** (le premier chargement peut être lent : le site s'éteint sans visiteur)

![Portefeuille : 4 000 € sur Apple, 77 scénarios sur 1 000 touchent la limite de 5 %](docs/img/portefeuille.png)

## Ce que fait le site

- **Vérifier les messages.** Chaque affirmation est classée *soutenue*, *contredite* ou *non vérifiable*, avec sa source.
- **Chiffrer le risque.** La volatilité prévue est donnée avec un intervalle, à côté de ce qui s'est réellement passé.
- **L'appliquer à son argent.** On saisit un montant et une perte maximale ; le site compte combien de scénarios sur 1 000 touchent cette limite. Le montant ne quitte jamais le navigateur.
- **Prévenir dans Discord.** Un message confirme la création d'une alerte. Après chaque calcul quotidien, un autre part si l'alerte change d'état : sous le seuil, seuil dépassé ou limite franchie.
- **Partager.** Chaque analyse a un lien et peut recevoir des votes anonymes.

## Comment ça marche

```mermaid
flowchart LR
  Y[Yahoo Finance] --> J
  H[Hacker News] --> J
  J[Job quotidien<br>prévisions, scénarios, index] --> D[(Azure Files)]
  D <--> A[Site et API<br>FastAPI]
  A --> L[Azure OpenAI<br>gpt-5.4-mini]
  L --> V{Vérificateur}
  V -- accepté --> A
  V -- refusé deux fois --> F[Texte écrit par le code]
  F --> A
  J -. alertes .-> C[Discord]
  A -. alertes .-> C
```

1. **Collecte.** Un job récupère les prix et les messages. Un message qui ne cite pas l'entreprise est rejeté.
2. **Prévision.** Une régression Ridge prévoit la volatilité à 5 jours. Les scénarios reprennent des mouvements passés, remis à l'échelle de ce risque.
3. **Rédaction.** Le LLM reçoit les chiffres calculés et les messages, puis propose un texte.
4. **Contrôle.** Le code vérifie les chiffres, les sources et l'absence de conseil. Après deux refus, il écrit lui-même la réponse.

**Le LLM propose, le code décide.** Les choix techniques sont expliqués dans [les décisions d'architecture](docs/adr/).

## Lancer le projet en local

Il faut Python 3.11 ou plus. Aucun compte cloud n'est nécessaire.

**Linux, macOS ou WSL**

```bash
pip install -e ".[dev,ui]"
make demo
make run
```

**Windows (PowerShell)**

```powershell
pip install -e ".[dev,ui]"
python scripts/fetch_benchmark_data.py
python scripts/build_demo_data.py
$env:CL_STATIC_DIR = "frontend"
python -m uvicorn --factory communitylens.api.main:build_app --port 8000
```

Le site est sur http://localhost:8000. Cette démo utilise de vrais prix, arrêtés au 7 février 2018, des **messages fictifs** et des **règles simples à la place du LLM** ; un bandeau le signale.

| Pour aller plus loin | Commande ou variable |
| --- | --- |
| Prix récents et vrais messages | `make demo-yahoo`, puis `make run` |
| LLM local | `ollama pull mistral`, puis `CL_LLM_BACKEND=ollama make run` |
| Alertes Discord | `CL_DISCORD_WEBHOOK`, à garder secret et hors de Git |
| Docker | `make demo`, puis `docker compose up --build` |

## Résultats mesurés

### Les probabilités de perte

Test sur le passé, sans utiliser le futur : 45 024 cas par limite ([détail](results/scenario_calibration.json)).

| Limite de perte | Risque annoncé | Fréquence observée |
| --- | --- | --- |
| 2 % | 36,3 % | 34,8 % |
| 3 % | 24,4 % | 22,7 % |
| 5 % | 11,4 % | 9,8 % |
| 8 % | 4,2 % | 3,4 % |

Le risque est légèrement surestimé, dans le sens de la prudence.

### La prévision de volatilité

54 404 prévisions sur 28 titres, de février 2019 à novembre 2026 ([détail](results/forecast_eval_yahoo.json)). Plus la MAE et le QLIKE sont bas, mieux c'est.

| Modèle | MAE (log) | R² face à la moyenne historique | QLIKE |
| --- | --- | --- | --- |
| **Ridge (retenu)** | **0,407** | **0,241** | 0,810 |
| XGBoost | 0,411 | 0,224 | 0,873 |
| HAR | 0,418 | 0,198 | 0,897 |
| Moyenne historique | 0,462 | 0,000 | 1,785 |
| Volatilité sur 20 jours reconduite | 0,462 | 0,027 | **0,729** |

Ridge a l'erreur la plus faible, sans écart significatif avec XGBoost (p = 0,09) : nous gardons le plus simple à expliquer. Reconduire la volatilité des 20 derniers jours donne un meilleur QLIKE moyen, car cette méthode surestime le risque ([analyse](results/qlike_diagnostic.json)).

L'intervalle à 80 % contient la réalité 80,0 % du temps, celui à 90 %, 89,9 %. La méthode adaptative vise ces taux par construction.

### La direction du cours

**Nous ne savons pas prédire si une action va monter.** XGBoost a raison 51,0 % du temps, contre 52,1 % en répondant toujours « hausse ». C'est pourquoi le projet prévoit le risque.

### Le LLM

- **Attaques.** Sur 12 messages piégés, aucun n'a trompé l'outil avec `gpt-5.4-mini` ([détail](results/injection_eval_azure.json)). Si l'on simule un modèle qui obéit aux attaques, 2 sur 12 passent ([détail](results/injection_eval_compromised.json)).
- **Classement.** 5 réponses justes sur 5 ([détail](results/llm_benchmark.json)), mais ces exemples, écrits à la main, ont servi à régler le prompt. Ils ne mesurent pas la qualité réelle.

## Déploiement

Le site tourne sur Azure depuis le 13 décembre 2026, en serverless, avec une infrastructure décrite en Terraform.

| Besoin | Service |
| --- | --- |
| Site et API | Azure Container Apps, éteint sans trafic |
| Calcul quotidien | Container Apps Job, du mardi au samedi à 5 h UTC |
| Données, votes et alertes | Azure Files |
| LLM | Azure OpenAI, par identité managée, sans clé |
| Journaux | Log Analytics |
| Images Docker | GitHub Actions et GitHub Container Registry |

Les étapes sont dans [le guide Azure](docs/azure.md). La première version visait AWS : son code reste dans `infra/terraform/` et `deploy/ec2/`, avec [son guide](docs/runbook.md), mais n'est pas utilisé par le site en ligne.

## Limites connues

- L'API tourne en une seule copie, car les votes et les alertes sont des fichiers partagés. Une base de données lèverait cette limite.
- Hacker News est la seule communauté active. Les connecteurs Reddit et SEC EDGAR sont testés sur des réponses simulées, jamais sur les vrais services.
- Beaucoup de messages restent « non vérifiables » : nos données couvrent les prix, pas l'actualité des entreprises.
- Les scénarios ignorent le taux de change entre l'euro et le dollar.
- La qualité du LLM reste à mesurer sur un vrai jeu annoté.

## Tests et qualité

```bash
make test   # 131 tests, 94 % de couverture
make lint   # black, pylint, bandit
```

La couverture exclut `forecast_eval.py`, vérifié par son exécution sur les données réelles. À chaque push sur `main`, GitHub Actions lance les tests, simule un LLM détourné, construit les images et valide le Terraform.

## Structure du dépôt

```text
src/communitylens/
  domain/         contrats de données et liste des titres
  ingestion/      prix, communautés, EDGAR
  forecasting/    modèle, intervalles, scénarios
  rag/            découpage, index et recherche des messages
  llm/            clients, prompts, vérificateur
  alerts.py       alertes et envoi dans Discord
  services.py     assemblage et cache des analyses
  api/            routes FastAPI
  jobs/           traitement quotidien
  storage/        fichiers locaux, S3, DynamoDB
  evaluation/     mesures du modèle et du LLM
frontend/         site
streamlit_app/    premier prototype
infra/azure/      infrastructure en ligne
infra/terraform/  ancienne infrastructure AWS
evaluation_data/  messages de démo, attaques, exemples annotés
results/          résultats mesurés
docs/             décisions et guides
```

## Attributions

Données, méthodes reprises et usage de l'IA : [ATTRIBUTIONS.md](ATTRIBUTIONS.md).
