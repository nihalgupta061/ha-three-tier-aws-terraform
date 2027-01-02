variable "aws_region" {
  description = "AWS region in which to deploy the infrastructure."
  type        = string

  validation {
    condition     = length(trimspace(var.aws_region)) > 0 && !strcontains(var.aws_region, "REPLACE_")
    error_message = "Set aws_region to a real AWS region before planning."
  }
}

variable "project_name" {
  description = "Short prefix used in resource names."
  type        = string
  default     = "ha-three-tier"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,24}$", var.project_name))
    error_message = "project_name must start with a lowercase letter and contain only lowercase letters, digits, and hyphens (2-25 characters)."
  }

  # The database identifier is "<project_name>-db", and RDS rejects two hyphens in a row.
  validation {
    condition     = !endswith(var.project_name, "-") && !strcontains(var.project_name, "--")
    error_message = "project_name cannot end with a hyphen or contain two in a row, because RDS rejects the database name built from it."
  }
}

variable "environment" {
  description = "Environment tag applied to created resources."
  type        = string
  default     = "demo"
}

variable "vpc_cidr" {
  description = "IPv4 CIDR block for the VPC. Three /20 subnet tiers are carved from this /16 by default."
  type        = string
  default     = "10.20.0.0/16"

  validation {
    condition     = can(cidrnetmask(var.vpc_cidr)) && can(regex("^.+/(1[6-9]|2[0-3])$", var.vpc_cidr))
    error_message = "vpc_cidr must be a valid IPv4 CIDR with a prefix between /16 and /23, so each subnet is at least /27 as the load balancer requires."
  }
}

variable "availability_zone_count" {
  description = "Number of available AZs to use. Keep at least two for high availability."
  type        = number
  default     = 2

  validation {
    condition     = var.availability_zone_count >= 2 && var.availability_zone_count <= 3 && floor(var.availability_zone_count) == var.availability_zone_count
    error_message = "availability_zone_count must be 2 or 3."
  }
}

variable "instance_type" {
  description = "EC2 instance type used by the application Auto Scaling group."
  type        = string
  default     = "t3.micro"
}

variable "min_capacity" {
  description = "Minimum number of application instances."
  type        = number
  default     = 2

  validation {
    condition     = var.min_capacity >= 2
    error_message = "min_capacity must be at least 2, so that losing one instance or one Availability Zone does not take the application down."
  }
}

variable "desired_capacity" {
  description = "Initial desired number of application instances."
  type        = number
  default     = 2
}

variable "max_capacity" {
  description = "Maximum number of application instances."
  type        = number
  default     = 4
}

variable "database_name" {
  description = "Initial PostgreSQL database name."
  type        = string
  default     = "appdb"

  validation {
    condition     = can(regex("^[a-zA-Z][a-zA-Z0-9_]{0,62}$", var.database_name))
    error_message = "database_name must begin with a letter and contain only letters, digits, and underscores (up to 63 characters)."
  }
}

variable "database_username" {
  description = "RDS master username; its password is generated and managed by AWS Secrets Manager."
  type        = string
  default     = "appadmin"

  validation {
    condition     = can(regex("^[a-zA-Z][a-zA-Z0-9_]{0,62}$", var.database_username))
    error_message = "database_username must begin with a letter and contain only letters, digits, and underscores (up to 63 characters)."
  }
}

variable "database_instance_class" {
  description = "RDS instance class. Multi-AZ instances and NAT gateways add ongoing cost."
  type        = string
  default     = "db.t4g.micro"
}

variable "database_engine_version" {
  description = "Optional PostgreSQL engine version. Leave null to use the AWS regional default."
  type        = string
  default     = null
  nullable    = true
}

variable "database_deletion_protection" {
  description = "Protect the database from accidental deletion. Disable deliberately before teardown."
  type        = bool
  default     = true
}

variable "database_skip_final_snapshot" {
  description = "Whether to skip a final DB snapshot on destroy. Set false and provide an identifier to retain a final snapshot."
  type        = bool
  default     = true
}

variable "database_final_snapshot_identifier" {
  description = "Unique final snapshot identifier required when database_skip_final_snapshot is false."
  type        = string
  default     = null
  nullable    = true
}

variable "acm_certificate_arn" {
  description = "Optional ACM certificate ARN in this region. When set, HTTPS is enabled and HTTP redirects to HTTPS."
  type        = string
  default     = null
  nullable    = true
}

variable "allowed_ingress_cidrs" {
  description = "CIDR ranges allowed to reach the public ALB on ports 80 and 443. Restrict this for non-public demos."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}
