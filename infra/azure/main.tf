terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.40"
    }
    azapi = {
      source  = "azure/azapi"
      version = "~> 2.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id
  # Les fournisseurs nécessaires sont déjà enregistrés sur l'abonnement étudiant.
  resource_provider_registrations = "none"
}

provider "azapi" {
  subscription_id = var.subscription_id
}

resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

locals {
  environment = {
    CL_DATA_DIR                = "/data"
    CL_LLM_BACKEND             = "azure"
    CL_AZURE_OPENAI_ENDPOINT   = "https://${azurerm_cognitive_account.openai.custom_subdomain_name}.openai.azure.com"
    CL_AZURE_OPENAI_DEPLOYMENT = azurerm_cognitive_deployment.llm.name
    AZURE_CLIENT_ID            = azurerm_user_assigned_identity.app.client_id
    CL_SEC_USER_AGENT          = var.sec_user_agent
  }
}

resource "azurerm_resource_group" "main" {
  name     = "rg-${var.project}"
  location = var.location
}

# Disque partagé entre l'API et le job : le stockage local du projet fonctionne sans adaptateur.
resource "azurerm_storage_account" "data" {
  name                            = "${var.project}${random_string.suffix.result}"
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
}

resource "azurerm_storage_share" "data" {
  name               = "runtime"
  storage_account_id = azurerm_storage_account.data.id
  quota              = 5
}

resource "azurerm_log_analytics_workspace" "main" {
  name                = "log-${var.project}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.5
}

# L'application s'authentifie auprès du modèle par identité managée : aucune clé à stocker.
resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${var.project}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
}

resource "azurerm_cognitive_account" "openai" {
  name                  = "oai-${var.project}-${random_string.suffix.result}"
  resource_group_name   = azurerm_resource_group.main.name
  location              = azurerm_resource_group.main.location
  kind                  = "OpenAI"
  sku_name              = "S0"
  custom_subdomain_name = "oai-${var.project}-${random_string.suffix.result}"
  local_auth_enabled    = false
}

resource "azurerm_cognitive_deployment" "llm" {
  name                 = var.model_name
  cognitive_account_id = azurerm_cognitive_account.openai.id
  model {
    format  = "OpenAI"
    name    = var.model_name
    version = var.model_version
  }
  sku {
    name     = "GlobalStandard"
    capacity = var.model_capacity
  }
}

resource "azurerm_role_assignment" "llm" {
  scope                = azurerm_cognitive_account.openai.id
  role_definition_name = "Cognitive Services OpenAI User"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
}

# Le mode par défaut, « Express », refuse les disques partagés. azurerm ne permet pas encore de
# choisir le mode : l'environnement passe donc par azapi.
# Permet à la personne qui déploie de lancer le benchmark du LLM depuis son poste.
data "azurerm_client_config" "current" {}

resource "azurerm_role_assignment" "developer" {
  scope                = azurerm_cognitive_account.openai.id
  role_definition_name = "Cognitive Services OpenAI User"
  principal_id         = data.azurerm_client_config.current.object_id
}

resource "azapi_resource" "environment" {
  type      = "Microsoft.App/managedEnvironments@2026-07-01"
  name      = "cae-${var.project}-std"
  parent_id = azurerm_resource_group.main.id
  location  = azurerm_resource_group.main.location

  schema_validation_enabled = false

  body = {
    properties = {
      environmentMode  = "WorkloadProfiles"
      workloadProfiles = [{ name = "Consumption", workloadProfileType = "Consumption" }]
      appLogsConfiguration = {
        destination = "log-analytics"
        logAnalyticsConfiguration = {
          customerId = azurerm_log_analytics_workspace.main.workspace_id
        }
      }
    }
  }
  sensitive_body = {
    properties = {
      appLogsConfiguration = {
        logAnalyticsConfiguration = {
          sharedKey = azurerm_log_analytics_workspace.main.primary_shared_key
        }
      }
    }
  }
}

resource "azurerm_container_app_environment_storage" "data" {
  name                         = "runtime"
  container_app_environment_id = azapi_resource.environment.id
  account_name                 = azurerm_storage_account.data.name
  access_key                   = azurerm_storage_account.data.primary_access_key
  share_name                   = azurerm_storage_share.data.name
  access_mode                  = "ReadWrite"
}

resource "azurerm_container_app" "api" {
  name                         = "${var.project}-api"
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azapi_resource.environment.id
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"
  depends_on                   = [azurerm_role_assignment.llm]

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  dynamic "secret" {
    for_each = nonsensitive(var.discord_webhook != "") ? [1] : []
    content {
      name  = "discord-webhook"
      value = var.discord_webhook
    }
  }

  ingress {
    external_enabled = true
    target_port      = 8080
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    # 0 : s'éteint sans trafic. Passer à 1 le jour de la soutenance pour éviter l'attente du démarrage.
    min_replicas = var.min_replicas
    # Une seule copie : les votes et les alertes sont des fichiers sur le disque partagé.
    max_replicas = 1

    container {
      name   = "api"
      image  = "${var.image_registry}/communitylens-api:${var.image_tag}"
      cpu    = 0.5
      memory = "1Gi"

      dynamic "env" {
        for_each = merge(local.environment, { CL_STATIC_DIR = "/app/frontend" })
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = nonsensitive(var.discord_webhook != "") ? [1] : []
        content {
          name        = "CL_DISCORD_WEBHOOK"
          secret_name = "discord-webhook"
        }
      }
      volume_mounts {
        name = "runtime"
        path = "/data"
      }
      liveness_probe {
        transport = "HTTP"
        port      = 8080
        path      = "/health"
      }
    }

    volume {
      name         = "runtime"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.data.name
    }
  }
}

resource "azurerm_container_app_job" "daily" {
  name                         = "${var.project}-job"
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  container_app_environment_id = azapi_resource.environment.id
  replica_timeout_in_seconds   = 1800
  replica_retry_limit          = 1
  workload_profile_name        = "Consumption"

  # Du mardi au samedi à 5 h UTC : la séance américaine de la veille est complète.
  schedule_trigger_config {
    cron_expression = "0 5 * * 2-6"
  }

  dynamic "secret" {
    for_each = nonsensitive(var.discord_webhook != "") ? [1] : []
    content {
      name  = "discord-webhook"
      value = var.discord_webhook
    }
  }

  template {
    container {
      name   = "job"
      image  = "${var.image_registry}/communitylens-job:${var.image_tag}"
      cpu    = 1
      memory = "2Gi"

      dynamic "env" {
        # Le job n'appelle pas le LLM : il n'a donc ni l'identité ni l'adresse du modèle.
        for_each = { CL_DATA_DIR = "/data", CL_SEC_USER_AGENT = var.sec_user_agent, GIT_SHA = var.image_tag }
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = nonsensitive(var.discord_webhook != "") ? [1] : []
        content {
          name        = "CL_DISCORD_WEBHOOK"
          secret_name = "discord-webhook"
        }
      }
      volume_mounts {
        name = "runtime"
        path = "/data"
      }
    }
    volume {
      name         = "runtime"
      storage_type = "AzureFile"
      storage_name = azurerm_container_app_environment_storage.data.name
    }
  }
}
