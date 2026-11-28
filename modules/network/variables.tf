variable "name" {
  description = "Resource name prefix."
  type        = string
}

variable "vpc_cidr" {
  description = "VPC IPv4 CIDR. Must be large enough for three subnet tiers."
  type        = string
}

variable "availability_zone_count" {
  description = "Number of AZs to use."
  type        = number
}

variable "allowed_ingress_cidrs" {
  description = "Client CIDRs allowed to reach the public ALB."
  type        = list(string)
}

variable "tags" {
  description = "Tags applied to network resources."
  type        = map(string)
  default     = {}
}
