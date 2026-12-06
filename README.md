# Highly Available Three-Tier AWS Infrastructure

Terraform reference project for a highly available three-tier architecture on AWS. It creates a multi-AZ VPC, a public Application Load Balancer, private Auto Scaling application instances, and a private Multi-AZ PostgreSQL database.

> **Deployment status:** Not deployed. This code has not been applied to an AWS account, so there is no deployment evidence yet.

## See the claims checked

No AWS account is needed:

```bash
terraform init -backend=false
terraform test
```

| Claim | What `terraform test` checks |
| --- | --- |
| Multi-AZ VPC | Public, application and database subnets in two zones; each application subnet uses the NAT gateway in its own zone |
| Application Load Balancer | Public, across both public subnets; HTTPS redirect when a certificate is set |
| Auto Scaling EC2 instances | At least two, in private subnets without public addresses, replaced on load balancer health, with release rollback |
| Private RDS database | Multi-AZ, encrypted, not public, no outbound route, reachable only from the application tier |

The AWS provider is mocked, so this shows what the configuration asks for. It does not show how AWS behaves; see [Deployment evidence](#deployment-evidence).

## Architecture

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

The ALB is internet-facing. EC2 instances have no public IPs and accept port 8080 only from the ALB security group. The ALB can send traffic only to port 8080 on the application instances. RDS is not publicly accessible, has no internet route, accepts PostgreSQL traffic only from the application security group, and has no egress rules. Application subnets use an AZ-local NAT gateway to reach package repositories, Systems Manager and Secrets Manager.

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

The ALB URL is printed as `application_url` after apply. Without an ACM certificate, the example uses HTTP. For shared use, configure remote state first: copy `backend.tf.example` to `backend.tf`, fill in a versioned S3 state bucket, then run `terraform init`. The S3 backend example enables native state locking. Keep the bucket separate from this stack and restrict access to the Terraform operators.

## Cost and teardown

The default configuration creates two NAT gateways, a public ALB, two EC2 instances, and a Multi-AZ RDS database. Each can incur hourly, storage, or data-transfer charges. Multi-AZ RDS and per-AZ NAT gateways are deliberate availability choices; check current prices for the selected region before applying. This is a learning and portfolio stack, not a free-tier guarantee.

RDS deletion protection is enabled. Before teardown, set `database_deletion_protection = false` in `terraform.tfvars` and apply that change. To retain a final snapshot, also set `database_skip_final_snapshot = false` and choose a unique `database_final_snapshot_identifier`, then apply and destroy using those same variable values. To discard the database, leave final snapshot skipping enabled. Confirm backups and state retention before destroying resources.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The tests run the application from the user-data template with stand-ins for the AWS CLI and `psql`, and check the VPC size rule. `tests/test_readme_claims.py` reads the Terraform files and fails if `main.tf` plugs a tier into the wrong subnets or security group, if a security group or the instance role allows more than this README says, or if the backup, rollout or default settings change; `terraform test` cannot see these because it tries each module alone and mocks the IAM policy. They need Bash; on Windows, run them in WSL. The GitHub Actions workflow also runs `shellcheck`, `terraform fmt -check` and `terraform validate`. `terraform test` runs the architecture checks in `tests/architecture.tftest.hcl`. None of this creates AWS resources.

## Deployment evidence

None yet. Owner: Nihal Gupta. After deploying, record only what you observe: the region and date, the `/db-status` response, the Auto Scaling group replacing an instance you terminate, the effect of an RDS failover (`aws rds reboot-db-instance --force-failover`), and the cost.

## Design decisions and limits

- The default is two AZs to keep the initial demo smaller; set `availability_zone_count = 3` to use three when the selected region has enough AZs.
- An instance refresh can retry failing replacements for about an hour before it rolls back, and `terraform apply` does not wait for the refresh. Check its status with `aws autoscaling describe-instance-refreshes`.
- Changing `desired_capacity` after the first apply has no effect. To scale by hand, change `min_capacity` or `max_capacity`; `desired_capacity` must still lie between them.
- The VPC prefix must be between /16 and /23.
- Each application AZ gets its own NAT gateway and route. This avoids routing one AZ's egress through another AZ, at additional cost.
- The sample has HTTP enabled when no certificate is set. Provide an ACM certificate ARN in the same region to enable HTTPS and HTTP redirection.
- Terraform's local backend is the default until `backend.tf.example` is configured. Local state contains infrastructure metadata and must not be committed. The S3 bucket is intentionally not created by this stack because it must exist before backend initialization.
- No AWS deployment, failover exercise, load test, cost measurement, or live monitoring result is claimed here.
