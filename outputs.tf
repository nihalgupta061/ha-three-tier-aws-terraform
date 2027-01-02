output "application_url" {
  description = "Public URL for the application load balancer. With a certificate, use your own domain instead: this name will not match it."
  value       = module.application.url
}

output "load_balancer_dns_name" {
  description = "DNS name of the public Application Load Balancer."
  value       = module.application.load_balancer_dns_name
}

output "database_address" {
  description = "Private RDS endpoint address."
  value       = module.database.address
}

output "database_master_secret_arn" {
  description = "Secrets Manager ARN containing the RDS-managed master credentials."
  value       = module.database.master_secret_arn
  sensitive   = true
}
