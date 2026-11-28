output "vpc_id" {
  description = "ID of the VPC."
  value       = aws_vpc.this.id
}

output "public_subnet_ids" {
  description = "Public subnet IDs hosting the internet-facing ALB and NAT gateways."
  value       = [for zone in sort(keys(aws_subnet.public)) : aws_subnet.public[zone].id]
}

output "application_subnet_ids" {
  description = "Private application subnet IDs with AZ-local NAT routes."
  value       = [for zone in sort(keys(aws_subnet.application)) : aws_subnet.application[zone].id]
}

output "database_subnet_ids" {
  description = "Private isolated subnet IDs for RDS."
  value       = [for zone in sort(keys(aws_subnet.database)) : aws_subnet.database[zone].id]
}

output "application_security_group_id" {
  description = "Security group shared by the application ASG and database ingress rule."
  value       = aws_security_group.application.id
}

output "load_balancer_security_group_id" {
  description = "Security group for the public ALB."
  value       = aws_security_group.load_balancer.id
}
