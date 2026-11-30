locals {
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
  }
}

module "network" {
  source = "./modules/network"

  name                    = var.project_name
  vpc_cidr                = var.vpc_cidr
  availability_zone_count = var.availability_zone_count
  allowed_ingress_cidrs   = var.allowed_ingress_cidrs
  tags                    = local.common_tags
}

module "database" {
  source = "./modules/database"

  name                          = "${var.project_name}-db"
  vpc_id                        = module.network.vpc_id
  subnet_ids                    = module.network.database_subnet_ids
  application_security_group_id = module.network.application_security_group_id
  database_name                 = var.database_name
  master_username               = var.database_username
  instance_class                = var.database_instance_class
  engine_version                = var.database_engine_version
  deletion_protection           = var.database_deletion_protection
  skip_final_snapshot           = var.database_skip_final_snapshot
  final_snapshot_identifier     = var.database_final_snapshot_identifier
  tags                          = local.common_tags
}

module "application" {
  source = "./modules/application"

  name                            = var.project_name
  vpc_id                          = module.network.vpc_id
  public_subnet_ids               = module.network.public_subnet_ids
  private_subnet_ids              = module.network.application_subnet_ids
  application_security_group_id   = module.network.application_security_group_id
  load_balancer_security_group_id = module.network.load_balancer_security_group_id
  instance_type                   = var.instance_type
  min_capacity                    = var.min_capacity
  desired_capacity                = var.desired_capacity
  max_capacity                    = var.max_capacity
  database_host                   = module.database.address
  database_port                   = module.database.port
  database_name                   = var.database_name
  database_secret_arn             = module.database.master_secret_arn
  acm_certificate_arn             = var.acm_certificate_arn
  tags                            = local.common_tags
}
