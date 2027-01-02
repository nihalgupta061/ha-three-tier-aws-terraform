# Checks the architecture claims with `terraform test`. The AWS provider is
# mocked, so nothing is created and no credentials are needed. This proves what
# the configuration asks for, not how AWS behaves.

mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["test-region-1a", "test-region-1b", "test-region-1c"]
    }
  }

  mock_data "aws_partition" {
    defaults = {
      partition = "aws"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id               = "ami-0123456789abcdef0"
      root_device_name = "/dev/xvda"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::111122223333:role/mock"
    }
  }

  mock_resource "aws_lb" {
    defaults = {
      arn      = "arn:aws:elasticloadbalancing:us-east-1:111122223333:loadbalancer/app/mock/0123456789abcdef"
      dns_name = "mock.elb.example"
    }
  }

  mock_resource "aws_lb_target_group" {
    defaults = {
      arn = "arn:aws:elasticloadbalancing:us-east-1:111122223333:targetgroup/mock/0123456789abcdef"
    }
  }

  mock_resource "aws_launch_template" {
    defaults = {
      id             = "lt-0123456789abcdef0"
      latest_version = 1
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "database.internal.example"
      master_user_secret = [{
        kms_key_id    = "mock"
        secret_arn    = "arn:aws:secretsmanager:us-east-1:111122223333:secret:mock"
        secret_status = "active"
      }]
    }
  }
}

run "whole_stack_applies_with_default_settings" {
  command = apply

  variables {
    aws_region = "us-east-1"
  }

  assert {
    condition     = output.application_url == "http://mock.elb.example"
    error_message = "The stack should publish the load balancer address."
  }
}

run "a_name_that_rds_would_reject_is_refused" {
  command = plan

  variables {
    aws_region   = "us-east-1"
    project_name = "demo-"
  }

  expect_failures = [var.project_name]
}

run "a_single_instance_is_rejected" {
  command = plan

  variables {
    aws_region       = "us-east-1"
    min_capacity     = 1
    desired_capacity = 1
  }

  expect_failures = [var.min_capacity]
}

run "a_single_availability_zone_is_rejected" {
  command = plan

  variables {
    aws_region              = "us-east-1"
    availability_zone_count = 1
  }

  expect_failures = [var.availability_zone_count]
}

run "network_is_multi_az_with_private_application_and_database_tiers" {
  command = apply

  module {
    source = "./modules/network"
  }

  variables {
    name                    = "test"
    vpc_cidr                = "10.20.0.0/16"
    availability_zone_count = 2
    allowed_ingress_cidrs   = ["0.0.0.0/0"]
    tags                    = {}
  }

  assert {
    condition = alltrue([
      for tier in [aws_subnet.public, aws_subnet.application, aws_subnet.database] :
      length(distinct([for subnet in values(tier) : subnet.availability_zone])) == 2
    ])
    error_message = "Every tier needs subnets in two Availability Zones."
  }

  assert {
    condition = alltrue([
      for subnet in concat(values(aws_subnet.public), values(aws_subnet.application), values(aws_subnet.database)) :
      subnet.map_public_ip_on_launch == false
    ])
    error_message = "No subnet should assign public addresses on launch."
  }

  assert {
    condition = alltrue([
      for zone, table in aws_route_table.application :
      [for route in table.route : route.nat_gateway_id] == [aws_nat_gateway.this[zone].id]
    ])
    error_message = "Each application subnet should leave through the NAT gateway in its own zone."
  }

  assert {
    condition     = length(aws_route_table.database.route) == 0
    error_message = "The database route table must have no route out of the VPC."
  }

  assert {
    condition = (
      aws_vpc_security_group_ingress_rule.application_from_alb.referenced_security_group_id == aws_security_group.load_balancer.id &&
      aws_vpc_security_group_ingress_rule.application_from_alb.from_port == 8080 &&
      aws_vpc_security_group_ingress_rule.application_from_alb.to_port == 8080
    )
    error_message = "Application instances should accept only port 8080 from the load balancer."
  }
}

run "database_is_private_multi_az_and_encrypted" {
  command = apply

  module {
    source = "./modules/database"
  }

  variables {
    name                          = "test-db"
    vpc_id                        = "vpc-0123456789abcdef0"
    subnet_ids                    = ["subnet-db-a", "subnet-db-b"]
    application_security_group_id = "sg-application"
    database_name                 = "appdb"
    master_username               = "appadmin"
    instance_class                = "db.t4g.micro"
  }

  assert {
    condition     = aws_db_instance.this.multi_az
    error_message = "The database must be Multi-AZ."
  }

  assert {
    condition     = aws_db_instance.this.publicly_accessible == false
    error_message = "The database must not be publicly accessible."
  }

  assert {
    condition     = aws_db_instance.this.storage_encrypted && aws_db_instance.this.manage_master_user_password
    error_message = "Storage must be encrypted and the password managed by RDS."
  }

  assert {
    condition     = toset(aws_db_subnet_group.this.subnet_ids) == toset(["subnet-db-a", "subnet-db-b"])
    error_message = "The database must use the database subnets it is given."
  }

  assert {
    condition = (
      aws_vpc_security_group_ingress_rule.postgres_from_application.referenced_security_group_id == "sg-application" &&
      aws_vpc_security_group_ingress_rule.postgres_from_application.from_port == 5432 &&
      aws_vpc_security_group_ingress_rule.postgres_from_application.to_port == 5432
    )
    error_message = "Only the application tier may reach PostgreSQL."
  }
}

run "load_balancer_and_auto_scaling_span_both_zones" {
  command = apply

  module {
    source = "./modules/application"
  }

  variables {
    name                            = "test"
    vpc_id                          = "vpc-0123456789abcdef0"
    public_subnet_ids               = ["subnet-public-a", "subnet-public-b"]
    private_subnet_ids              = ["subnet-app-a", "subnet-app-b"]
    application_security_group_id   = "sg-application"
    load_balancer_security_group_id = "sg-load-balancer"
    instance_type                   = "t3.micro"
    min_capacity                    = 2
    desired_capacity                = 2
    max_capacity                    = 4
    database_host                   = "database.internal.example"
    database_port                   = 5432
    database_name                   = "appdb"
    database_secret_arn             = "arn:aws:secretsmanager:us-east-1:111122223333:secret:mock"
  }

  assert {
    condition = (
      aws_lb.this.internal == false &&
      aws_lb.this.load_balancer_type == "application" &&
      toset(aws_lb.this.subnets) == toset(["subnet-public-a", "subnet-public-b"])
    )
    error_message = "A public Application Load Balancer should span the public subnets."
  }

  assert {
    condition = (
      toset(aws_autoscaling_group.application.vpc_zone_identifier) == toset(["subnet-app-a", "subnet-app-b"]) &&
      aws_autoscaling_group.application.min_size == 2 &&
      aws_autoscaling_group.application.health_check_type == "ELB"
    )
    error_message = "Auto Scaling should keep two instances in private subnets and replace ones the load balancer reports unhealthy."
  }

  assert {
    condition     = aws_autoscaling_group.application.instance_refresh[0].preferences[0].auto_rollback
    error_message = "A failed release should roll back."
  }

  assert {
    condition     = tostring(aws_launch_template.application.network_interfaces[0].associate_public_ip_address) == "false"
    error_message = "Instances must not get public addresses."
  }

  assert {
    condition     = length(aws_lb_listener.http) == 1 && length(aws_lb_listener.https) == 0
    error_message = "Without a certificate the load balancer should serve HTTP."
  }
}

run "a_certificate_enables_https_and_redirects_http" {
  command = apply

  module {
    source = "./modules/application"
  }

  variables {
    name                            = "test"
    vpc_id                          = "vpc-0123456789abcdef0"
    public_subnet_ids               = ["subnet-public-a", "subnet-public-b"]
    private_subnet_ids              = ["subnet-app-a", "subnet-app-b"]
    application_security_group_id   = "sg-application"
    load_balancer_security_group_id = "sg-load-balancer"
    instance_type                   = "t3.micro"
    min_capacity                    = 2
    desired_capacity                = 2
    max_capacity                    = 4
    database_host                   = "database.internal.example"
    database_port                   = 5432
    database_name                   = "appdb"
    database_secret_arn             = "arn:aws:secretsmanager:us-east-1:111122223333:secret:mock"
    acm_certificate_arn             = "arn:aws:acm:us-east-1:111122223333:certificate/mock"
  }

  assert {
    condition = (
      length(aws_lb_listener.https) == 1 &&
      aws_lb_listener.http_redirect[0].default_action[0].redirect[0].protocol == "HTTPS"
    )
    error_message = "With a certificate, HTTPS should be served and HTTP redirected."
  }
}
