# Highly Available Three-Tier AWS Infrastructure

[![ci](https://github.com/nihalgupta061/ha-three-tier-aws-terraform/actions/workflows/ci.yml/badge.svg)](https://github.com/nihalgupta061/ha-three-tier-aws-terraform/actions/workflows/ci.yml)

Terraform for a web stack that survives the loss of an Availability Zone: a multi-AZ VPC, a public Application Load Balancer, private Auto Scaling EC2 instances and a private Multi-AZ PostgreSQL database.

```mermaid
flowchart TB
    Internet((Internet)) --> ALB[Public Application Load Balancer]
    subgraph VPC[Multi-AZ VPC]
        subgraph Public[Public subnets]
            ALB
            NAT1[NAT gateway AZ 1]
            NAT2[NAT gateway AZ 2]
        end
        subgraph App[Private application subnets]
            ASG[EC2 Auto Scaling group]
        end
        subgraph DB[Private isolated database subnets]
            RDS[(Encrypted Multi-AZ PostgreSQL RDS)]
        end
    end
    ALB -->|HTTP 8080| ASG
    ASG -->|TCP 5432| RDS
    ASG -->|Packages, SSM and Secrets Manager| NAT1
    ASG -->|Packages, SSM and Secrets Manager| NAT2
```

> **Deployment status:** Not deployed. This code has not been applied to an AWS account, so there is no deployment evidence yet.

## See the claims checked without an AWS account

```bash
terraform init -backend=false
terraform test
```

| Claim | What `terraform test` checks |
| --- | --- |
| Multi-AZ VPC | Public, application and database subnets in two zones; each application subnet uses the NAT gateway in its own zone |
| Application Load Balancer | Public, across both public subnets; HTTPS redirect when a certificate is set |
| Auto Scaling EC2 instances | At least two (a lower minimum is refused), in private subnets without public addresses, replaced on load balancer health, with release rollback |
| Private RDS database | Multi-AZ, encrypted, not public, no outbound route, reachable only from the application tier |

The AWS provider is mocked, so this shows what the configuration asks for, not how AWS behaves.

## Design decisions

| Decision | Why |
| --- | --- |
| A NAT gateway in every zone | Losing one zone does not cut outbound access for the other. Costs more than a single NAT. |
| Database subnets have no default route, and the database group has no egress rule | The database cannot reach the internet. |
| Between tiers, security groups refer to each other, not to IP ranges | Inside the VPC, the only inbound paths are ALB to app on 8080 and app to database on 5432. |
| No SSH and no key pair; Systems Manager for access | No port 22 to attack. IMDSv2 is required and disks are encrypted. |
| ELB health checks on the Auto Scaling group | An instance whose application fails is replaced, not only one that powers off. |
| Rolling instance refresh with automatic rollback | Replacements start before old instances stop. |
| `/health` does not query the database | A database failover does not make the group replace healthy web servers. |
| RDS keeps the password in Secrets Manager | No database password in Terraform variables, state or user data. |

Defaults to two zones; set `availability_zone_count = 3` for three.

## Components

| Layer | AWS resources | Notes |
| --- | --- | --- |
| Network | VPC, public/app/database subnets, internet gateway, route tables, EIPs, NAT gateways | Defaults to two AZs; supports three. Database subnets have no default route. |
| Web | Application Load Balancer, target group, HTTP listener | Optional ACM certificate enables HTTPS and redirects HTTP to HTTPS. |
| Application | Amazon Linux 2023 EC2 launch template, Auto Scaling group, CPU target tracking | Two instances by default, spread across private subnets, with ELB health checks. A rolling instance refresh launches replacements first and rolls back if they fail. The scaling policy owns the desired count after creation. |
| Database | Encrypted PostgreSQL RDS, subnet group, security group, backups | Multi-AZ, private, 7-day backups, storage autoscaling, and deletion protection by default. Master password is managed by RDS in Secrets Manager. |
| Operations | EC2 instance role, IAM instance profile, Systems Manager | The instance role can read only the database secret, besides Systems Manager access. No SSH key or inbound SSH rule is created. Instances require IMDSv2 and encrypt their root volume. Use SSM Session Manager when account prerequisites are met. |

## Application endpoints

The launch template installs a small Python standard-library HTTP service as a runnable example:

- `/health` is the ALB health check. It checks that the service responds and does not depend on the database.
- `/db-status` reads the RDS-managed secret from Secrets Manager and runs `SELECT 1` over TLS with `psql`. It returns `query_ok`, with status 200 or 503, and reuses the result for 15 seconds.
- `/` returns a small JSON service description.

The `psql` client is installed at boot after the service starts. If the installation fails, `/health` still passes and `/db-status` reports failure. The service journal on the instance records the failed check, and `/var/log/cloud-init-output.log` shows the installation output.

Replace this sample service with the application you intend to host. The sample uses the master credentials and encrypts the connection without verifying the server certificate (`sslmode=require`). A real application should use its own limited database user and verify the RDS certificate.

## Requirements

- Terraform 1.10 or later.
- AWS CLI configured with credentials for a deployment role.
- Permissions to create VPC, EC2, Auto Scaling, ELB, IAM instance roles, RDS, and Secrets Manager resources.
- An existing ACM certificate in the selected region if HTTPS is required. A custom domain and DNS record are not created by this project.

## Deploy

1. Copy the example variables file and select a region:

   ```powershell
   Copy-Item terraform.tfvars.example terraform.tfvars
   ```

   Replace `REPLACE_WITH_AWS_REGION` in `terraform.tfvars`. Set an ACM certificate ARN if you have one. The optional variables and their defaults are documented in `variables.tf`.

2. Configure AWS credentials, for example with an AWS CLI SSO profile:

   ```powershell
   aws sso login --profile YOUR_PROFILE
   $env:AWS_PROFILE = "YOUR_PROFILE"
   ```

3. Initialize and review the plan:

   ```powershell
   terraform init
   terraform fmt -recursive
   terraform validate
   terraform plan
   ```

4. Apply only after reviewing the resources and expected cost:

   ```powershell
   terraform apply
   ```

The ALB URL is printed as `application_url` after apply. Without an ACM certificate, the example uses HTTP. With one, point a DNS record for your domain at `load_balancer_dns_name` and use `https://your-domain`; the certificate does not cover the load balancer's own name. For shared use, configure remote state first: copy `backend.tf.example` to `backend.tf`, fill in a versioned S3 state bucket, then run `terraform init`. The S3 backend example enables native state locking. Keep the bucket separate from this stack and restrict access to the Terraform operators.

## Cost and teardown

The default configuration creates two NAT gateways, a public ALB, two EC2 instances, and a Multi-AZ RDS database. Each can incur hourly, storage, or data-transfer charges. Multi-AZ RDS and per-AZ NAT gateways are deliberate availability choices; check current prices for the selected region before applying. This is a learning and portfolio stack, not a free-tier guarantee.

RDS deletion protection is enabled. Before teardown, set `database_deletion_protection = false` in `terraform.tfvars` and apply that change. To retain a final snapshot, also set `database_skip_final_snapshot = false` and choose a unique `database_final_snapshot_identifier`, then apply and destroy using those same variable values. To discard the database, leave final snapshot skipping enabled. Confirm backups and state retention before destroying resources.

## Prove it on real AWS

This costs money for as long as the stack exists. Deploy, record what you see, then destroy.

```bash
terraform apply
url=$(terraform output -raw application_url)
curl "$url/db-status"          # expect "query_ok": true

# Replace a failed instance: terminate one, then watch the group launch another.
aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names ha-three-tier-app \
  --query "AutoScalingGroups[0].Instances[].[InstanceId,AvailabilityZone,HealthStatus]" --output table
aws ec2 terminate-instances --instance-ids <INSTANCE_ID>

# Fail the database over to its standby, then check /db-status again.
aws rds reboot-db-instance --db-instance-identifier ha-three-tier-db --force-failover
```

Change the names if you set `project_name`, and pass `--region` if your CLI default differs. Add the region, date, outputs and cost to this README only after you have seen them.

## Limits

- Terraform state is local until you configure `backend.tf.example`. State describes your infrastructure, so do not commit it.
- The VPC prefix must be between /16 and /23.
- HTTP unless you provide an ACM certificate; no custom domain or DNS record is created.
- The sample app uses the master database credentials and `sslmode=require` without verifying the server certificate. A real application needs its own limited user and certificate verification.
- A failing release can retry for about an hour before it rolls back, and `terraform apply` does not wait. Check `aws autoscaling describe-instance-refreshes`.
- After the first apply, change `min_capacity` or `max_capacity` to scale by hand; `desired_capacity` is ignored.
- No load test, failover exercise, cost measurement or live monitoring has been done.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests run the application from the user-data template with stand-ins for the AWS CLI and `psql`, and check the VPC size rule. `tests/test_readme_claims.py` reads the Terraform files and fails if `main.tf` plugs a tier into the wrong subnets or security group, if a security group or the instance role allows more than this README says, or if the backup, rollout or default settings change; `terraform test` cannot see these because it tries each module alone and mocks the IAM policy. They need Bash; on Windows, run them in WSL. The GitHub Actions workflow also runs `shellcheck`, `terraform fmt -check` and `terraform validate`. `terraform test` runs the architecture checks in `tests/architecture.tftest.hcl`. None of this creates AWS resources.
