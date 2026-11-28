# Highly Available Three-Tier AWS Infrastructure

Terraform reference project for a highly available three-tier architecture on AWS. It creates a multi-AZ VPC, a public Application Load Balancer, private Auto Scaling application instances, and a private Multi-AZ PostgreSQL database.

> **Deployment status:** Infrastructure code is prepared; it has not been applied to an AWS account. No AWS credentials, account, domain, or ACM certificate were provided. Fill in the deployment details below after you deploy and collect evidence.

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
    ASG -->|Outbound updates and SSM| NAT1
    ASG -->|Outbound updates and SSM| NAT2
```

The ALB is internet-facing. EC2 instances have no public IPs and accept port 8080 only from the ALB security group. RDS is not publicly accessible, has no internet route, and accepts PostgreSQL traffic only from the application security group. Application subnets use an AZ-local NAT gateway for outbound package access and Systems Manager connectivity.

## Components

| Layer | AWS resources | Notes |
| --- | --- | --- |
| Network | VPC, public/app/database subnets, internet gateway, route tables, EIPs, NAT gateways | Defaults to two AZs; supports three. Database subnets have no default route. |
| Web | Application Load Balancer, target group, HTTP listener | Optional ACM certificate enables HTTPS and redirects HTTP to HTTPS. |
| Application | Amazon Linux 2023 EC2 launch template, Auto Scaling group, CPU target tracking | Two instances by default, spread across private subnets. Rolling instance refresh and ELB health checks are configured. |
| Database | Encrypted PostgreSQL RDS, subnet group, security group, backups | Multi-AZ, private, 7-day backups, storage autoscaling, and deletion protection by default. Master password is managed by RDS in Secrets Manager. |
| Operations | EC2 instance role, IAM instance profile, Systems Manager | No SSH key or inbound SSH rule is created. Use SSM Session Manager when account prerequisites are met. |

## Application endpoints

The launch template installs a small Python standard-library HTTP service as a runnable example:

- `/health` is the ALB health check. It checks that the service responds.
- `/db-status` attempts a TCP connection to the private PostgreSQL endpoint and reports reachability. It does not authenticate or run a SQL query.
- `/` returns a small JSON service description.

Replace this sample service with the application you intend to host. The database master secret is not injected into the instance or exposed by the sample app.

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

## Portfolio details to complete

Use only values and screenshots you personally verify after deployment.

- **Owner:** `[YOUR NAME]`
- **AWS region:** `[FILL AFTER DEPLOYMENT]`
- **Deployment date:** `[FILL AFTER DEPLOYMENT]`
- **Public URL:** `[ADD AFTER CONFIGURING DNS AND TLS]`
- **Architecture diagram or AWS screenshots:** `[ADD VERIFIED EVIDENCE]`
- **Observed scaling or failover result:** `[ADD TEST METHOD AND MEASURED RESULT]`
- **Estimated or measured monthly cost:** `[ADD REGION, DATE, AND ASSUMPTIONS]`
- **License:** `[CHOOSE A LICENSE IF YOU WANT TO GRANT REUSE RIGHTS]`

## Design decisions and limits

- The default is two AZs to keep the initial demo smaller; set `availability_zone_count = 3` to use three when the selected region has enough AZs.
- Each application AZ gets its own NAT gateway and route. This avoids routing one AZ's egress through another AZ, at additional cost.
- The sample has HTTP enabled when no certificate is set. Provide an ACM certificate ARN in the same region to enable HTTPS and HTTP redirection.
- Terraform's local backend is the default until `backend.tf.example` is configured. Local state contains infrastructure metadata and must not be committed. The S3 bucket is intentionally not created by this stack because it must exist before backend initialization.
- No AWS deployment, failover exercise, load test, cost measurement, or live monitoring result is claimed here.
