variable "subscription_id" {
  type = string
}

variable "project" {
  type    = string
  default = "communitylens"
}

variable "location" {
  description = "L'abonnement étudiant n'autorise que 5 régions ; l'Italie propose aussi Azure OpenAI"
  type        = string
  default     = "italynorth"
}

variable "image_registry" {
  description = "Registre public des images, par exemple ghcr.io/organisation"
  type        = string
}

variable "image_tag" {
  type = string
}

variable "model_name" {
  type    = string
  default = "gpt-5.4-mini"
}

variable "model_version" {
  type    = string
  default = "2026-03-17"
}

variable "model_capacity" {
  description = "Milliers de tokens par minute : plafonne aussi le coût en cas d'abus"
  type        = number
  default     = 50
}

variable "min_replicas" {
  type    = number
  default = 0
}

variable "discord_webhook" {
  description = "À fournir par la variable d'environnement TF_VAR_discord_webhook, jamais dans un fichier"
  type        = string
  default     = ""
  sensitive   = true
}

variable "sec_user_agent" {
  type    = string
  default = ""
}
