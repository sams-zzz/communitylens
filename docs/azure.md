# Déploiement sur Azure

Le Terraform est validé (`terraform validate`), mais pas encore appliqué. Région : `italynorth`, car l'abonnement étudiant n'autorise ni la France ni `westeurope`.

| Besoin | Service |
| --- | --- |
| Site et API | Container Apps, s'éteint sans trafic |
| Traitement quotidien | Container Apps Job, du mardi au samedi à 5 h UTC |
| Prévisions, index, votes, alertes | Azure Files, monté dans les deux conteneurs |
| LLM | Azure OpenAI, par identité managée, sans clé |
| Journaux | Log Analytics |

**Compromis assumé.** Les fichiers partagés limitent l'API à une seule copie. Pour passer à l'échelle, il faudrait écrire un adaptateur vers une vraie base derrière le port `Repository`.

## Étapes

1. Lancer le workflow GitHub `Images`, puis rendre publics les deux paquets `communitylens-api` et `communitylens-job`.
2. Créer les ressources :

```bash
cd infra/azure
export TF_VAR_subscription_id=$(az account show --query id -o tsv)
export TF_VAR_image_registry=ghcr.io/sams-zzz
export TF_VAR_image_tag=SHA_DU_COMMIT
read -rs TF_VAR_discord_webhook && export TF_VAR_discord_webhook   # coller l'URL, elle ne s'affiche pas
terraform init
terraform apply
```

3. Publier les résultats d'évaluation et lancer le job une première fois :

```bash
COMPTE=$(terraform output -raw storage_account)
CLE=$(az storage account keys list -n "$COMPTE" --query "[0].value" -o tsv)
az storage directory create -s runtime -n serving --account-name "$COMPTE" --account-key "$CLE"
az storage file upload -s runtime --source ../../results/forecast_eval_yahoo.json -p serving/metrics.json --account-name "$COMPTE" --account-key "$CLE"
az containerapp job start -n communitylens-job -g rg-communitylens
```

4. Le jour de la soutenance : `terraform apply -var min_replicas=1` évite l'attente au premier clic.

L'état Terraform local contient la clé du stockage et le webhook : il est ignoré par Git et ne doit pas être partagé. Après la soutenance : `terraform destroy`.

## Salon Discord

Dans Discord : *Paramètres du salon*, *Intégrations*, *Webhooks*, *Nouveau webhook*, *Copier l'URL*. Cette URL permet d'écrire dans le salon : elle se traite comme un mot de passe.
