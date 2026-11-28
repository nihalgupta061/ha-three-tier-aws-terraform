variable "name" {
  description = "RDS DB instance identifier and resource name prefix."
  type        = string
}

variable "vpc_id" {
  description = "VPC where the database security group is created."
  type        = string
}

variable "subnet_ids" {
  description = "Private database subnets spanning at least two AZs."
  type        = list(string)
}

variable "application_security_group_id" {
  description = "Application-tier security group allowed to connect to PostgreSQL."
  type        = string
}

variable "database_name" {
  description = "Initial PostgreSQL database name."
  type        = string
}

variable "master_username" {
  description = "RDS master username; AWS manages the corresponding password in Secrets Manager."
  type        = string
}

variable "instance_class" {
  description = "RDS instance class."
  type        = string
}

variable "engine_version" {
  description = "Optional PostgreSQL engine version. Null selects the AWS regional default."
  type        = string
  default     = null
  nullable    = true
}

variable "deletion_protection" {
  description = "Whether RDS deletion protection is enabled."
  type        = bool
  default     = true
}

variable "skip_final_snapshot" {
  description = "Whether destroy skips a final RDS snapshot."
  type        = bool
  default     = true
}

variable "final_snapshot_identifier" {
  description = "Optional final snapshot identifier. A stable default is used if omitted and snapshots are enabled."
  type        = string
  default     = null
  nullable    = true
}

variable "tags" {
  description = "Tags applied to database resources."
  type        = map(string)
  default     = {}
}
