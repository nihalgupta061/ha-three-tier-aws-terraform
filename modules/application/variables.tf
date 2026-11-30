variable "name" {
  description = "Resource name prefix."
  type        = string
}

variable "vpc_id" {
  description = "VPC hosting the ALB and application instances."
  type        = string
}

variable "public_subnet_ids" {
  description = "Public subnets for the internet-facing ALB."
  type        = list(string)
}

variable "private_subnet_ids" {
  description = "Private application subnets for the Auto Scaling group."
  type        = list(string)
}

variable "application_security_group_id" {
  description = "Security group used by private application instances."
  type        = string
}

variable "load_balancer_security_group_id" {
  description = "Security group used by the public ALB."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type for application instances."
  type        = string
}

variable "min_capacity" {
  description = "Minimum Auto Scaling group capacity."
  type        = number
}

variable "desired_capacity" {
  description = "Initial desired Auto Scaling group capacity."
  type        = number
}

variable "max_capacity" {
  description = "Maximum Auto Scaling group capacity."
  type        = number
}

variable "database_host" {
  description = "Private RDS endpoint address passed to the sample application."
  type        = string
}

variable "database_port" {
  description = "PostgreSQL port passed to the sample application."
  type        = number
}

variable "database_name" {
  description = "Database name passed to the sample application."
  type        = string
}

variable "database_secret_arn" {
  description = "Secrets Manager ARN of the RDS-managed credentials the sample application may read."
  type        = string
}

variable "acm_certificate_arn" {
  description = "Optional ACM certificate ARN for HTTPS."
  type        = string
  default     = null
  nullable    = true
}

variable "tags" {
  description = "Tags applied to application resources."
  type        = map(string)
  default     = {}
}
