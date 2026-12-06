"""Checks on how the stack is wired and what its security groups and IAM role allow.

`terraform test` (tests/architecture.tftest.hcl) tries each module on its own with made-up IDs and a mocked
IAM policy, so it cannot see these things: whether main.tf plugs the database into the database subnets,
and what the instance role is allowed to do. These tests read the Terraform files. Each one fails when the
code stops saying what the README says. If you change something on purpose, change the test and the README
together.
"""

from terraform_data import terraform

ROOT = terraform(".")
VARIABLES = ROOT.variables
NETWORK = terraform("modules/network")
DATABASE = terraform("modules/database")
APPLICATION = terraform("modules/application")

MODULES = ROOT.modules
APP_SG = "${aws_security_group.application.id}"
LB_SG = "${aws_security_group.load_balancer.id}"


def rules(module, kind, group):
    """The security group rules of `kind` ("ingress" or "egress") that belong to the group `group`."""
    found = module.resources.get(f"aws_vpc_security_group_{kind}_rule", {})
    return {name: rule for name, rule in found.items() if rule["security_group_id"] == group}


def ports(rule):
    return (rule["from_port"], rule["to_port"], rule["ip_protocol"])


# --- how main.tf plugs the tiers together ----------------------------------------------------------


def test_the_database_sits_in_the_database_subnets_and_only_the_application_group_may_reach_it():
    database = MODULES["database"]

    assert database["subnet_ids"] == "${module.network.database_subnet_ids}"
    assert database["vpc_id"] == "${module.network.vpc_id}"
    assert database["application_security_group_id"] == "${module.network.application_security_group_id}"


def test_the_instances_sit_in_the_application_subnets_and_the_load_balancer_in_the_public_ones():
    application = MODULES["application"]

    assert application["private_subnet_ids"] == "${module.network.application_subnet_ids}"
    assert application["public_subnet_ids"] == "${module.network.public_subnet_ids}"
    assert application["application_security_group_id"] == "${module.network.application_security_group_id}"
    assert application["load_balancer_security_group_id"] == "${module.network.load_balancer_security_group_id}"
    assert application["vpc_id"] == "${module.network.vpc_id}"


def test_the_instances_read_the_secret_of_the_database_that_is_built():
    application = MODULES["application"]

    assert application["database_secret_arn"] == "${module.database.master_secret_arn}"
    assert application["database_host"] == "${module.database.address}"


def test_the_module_outputs_main_tf_plugs_in_return_what_their_names_say():
    def value(module, name):
        return module.outputs[name]["value"]

    def subnets(tier):
        return f"${{[for zone in sort(keys(aws_subnet.{tier})) : aws_subnet.{tier}[zone].id]}}"

    assert value(NETWORK, "public_subnet_ids") == subnets("public")
    assert value(NETWORK, "application_subnet_ids") == subnets("application")
    assert value(NETWORK, "database_subnet_ids") == subnets("database")
    assert value(NETWORK, "vpc_id") == "${aws_vpc.this.id}"
    assert value(NETWORK, "application_security_group_id") == "${aws_security_group.application.id}"
    assert value(NETWORK, "load_balancer_security_group_id") == "${aws_security_group.load_balancer.id}"
    assert value(DATABASE, "address") == "${aws_db_instance.this.address}"
    assert value(DATABASE, "master_secret_arn") == "${aws_db_instance.this.master_user_secret[0].secret_arn}"


def test_the_modules_use_the_zone_count_and_settings_the_variables_choose():
    assert MODULES["network"]["availability_zone_count"] == "${var.availability_zone_count}"
    assert MODULES["network"]["allowed_ingress_cidrs"] == "${var.allowed_ingress_cidrs}"
    assert MODULES["database"]["deletion_protection"] == "${var.database_deletion_protection}"
    assert MODULES["database"]["skip_final_snapshot"] == "${var.database_skip_final_snapshot}"
    for name in ("min_capacity", "desired_capacity", "max_capacity"):
        assert MODULES["application"][name] == f"${{var.{name}}}"


def test_the_defaults_are_two_zones_two_instances_and_a_protected_database():
    assert VARIABLES["availability_zone_count"]["default"] == 2
    assert (VARIABLES["min_capacity"]["default"], VARIABLES["desired_capacity"]["default"], VARIABLES["max_capacity"]["default"]) == (2, 2, 4)
    assert VARIABLES["database_deletion_protection"]["default"] is True
    assert VARIABLES["database_skip_final_snapshot"]["default"] is True


# --- security groups -------------------------------------------------------------------------------


def test_nothing_reaches_the_instances_except_port_8080_from_the_load_balancer():
    group = NETWORK.resources["aws_security_group"]["application"]
    (rule,) = rules(NETWORK, "ingress", APP_SG).values()

    assert "ingress" not in group and "egress" not in group
    assert rule["referenced_security_group_id"] == LB_SG
    assert "cidr_ipv4" not in rule and "cidr_ipv6" not in rule and "prefix_list_id" not in rule
    assert ports(rule) == (8080, 8080, "tcp")


def test_the_load_balancer_takes_http_and_https_from_the_allowed_networks_and_sends_only_to_port_8080():
    group = NETWORK.resources["aws_security_group"]["load_balancer"]
    ingress = rules(NETWORK, "ingress", LB_SG)
    (egress,) = rules(NETWORK, "egress", LB_SG).values()

    assert "ingress" not in group and "egress" not in group
    assert sorted(ports(rule) for rule in ingress.values()) == [(80, 80, "tcp"), (443, 443, "tcp")]
    for rule in ingress.values():
        assert rule["for_each"] == "${toset(var.allowed_ingress_cidrs)}" and rule["cidr_ipv4"] == "${each.value}"
    assert egress["referenced_security_group_id"] == APP_SG
    assert ports(egress) == (8080, 8080, "tcp")


def test_the_database_accepts_postgresql_from_the_application_group_and_has_no_egress_rule():
    group = DATABASE.resources["aws_security_group"]["this"]
    (rule,) = DATABASE.resources["aws_vpc_security_group_ingress_rule"].values()

    assert "ingress" not in group and "egress" not in group
    assert "aws_vpc_security_group_egress_rule" not in DATABASE.resources
    assert "aws_security_group_rule" not in DATABASE.resources
    assert rule["security_group_id"] == "${aws_security_group.this.id}"
    assert rule["referenced_security_group_id"] == "${var.application_security_group_id}"
    assert "cidr_ipv4" not in rule and "cidr_ipv6" not in rule
    assert ports(rule) == (5432, 5432, "tcp")


def test_no_rule_opens_ssh_and_no_key_pair_exists():
    every_rule = [
        rule
        for module in (NETWORK, DATABASE, APPLICATION)
        for rule in module.resources.get("aws_vpc_security_group_ingress_rule", {}).values()
    ]
    launch_template = APPLICATION.resources["aws_launch_template"]["application"]

    assert {(rule["from_port"], rule["to_port"]) for rule in every_rule} <= {(80, 80), (443, 443), (8080, 8080), (5432, 5432)}
    assert "key_name" not in launch_template
    for module in (NETWORK, DATABASE, APPLICATION):
        assert "aws_key_pair" not in module.resources
        assert "aws_security_group_rule" not in module.resources


# --- the database ----------------------------------------------------------------------------------


def test_the_database_keeps_seven_days_of_backups_grows_its_storage_and_is_protected_by_default():
    instance = DATABASE.resources["aws_db_instance"]["this"]

    assert instance["backup_retention_period"] == 7
    assert instance["max_allocated_storage"] > instance["allocated_storage"]
    assert instance["deletion_protection"] == "${var.deletion_protection}"
    assert instance["vpc_security_group_ids"] == ["${aws_security_group.this.id}"]
    assert instance["db_subnet_group_name"] == "${aws_db_subnet_group.this.name}"
    assert DATABASE.resources["aws_db_subnet_group"]["this"]["subnet_ids"] == "${var.subnet_ids}"


# --- the instance role -----------------------------------------------------------------------------


def test_the_instance_role_is_assumed_only_by_ec2_and_is_used_by_the_instances():
    (trust,) = APPLICATION.data["aws_iam_policy_document"]["ec2_assume_role"]["statement"]
    launch_template = APPLICATION.resources["aws_launch_template"]["application"]

    assert trust["effect"] == "Allow" and trust["actions"] == ["sts:AssumeRole"]
    assert trust["principals"] == [{"type": "Service", "identifiers": ["ec2.amazonaws.com"]}]
    assert APPLICATION.resources["aws_iam_role"]["application"]["assume_role_policy"] == "${data.aws_iam_policy_document.ec2_assume_role.json}"
    assert APPLICATION.resources["aws_iam_instance_profile"]["application"]["role"] == "${aws_iam_role.application.name}"
    assert launch_template["iam_instance_profile"] == [{"name": "${aws_iam_instance_profile.application.name}"}]


def test_besides_systems_manager_the_instance_role_can_only_read_the_database_secret():
    (attachment,) = APPLICATION.resources["aws_iam_role_policy_attachment"].values()
    (inline,) = APPLICATION.resources["aws_iam_role_policy"].values()
    (statement,) = APPLICATION.data["aws_iam_policy_document"]["read_database_secret"]["statement"]

    assert attachment["policy_arn"] == "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
    assert attachment["role"] == "${aws_iam_role.application.name}"
    assert inline["role"] == "${aws_iam_role.application.id}"
    assert inline["policy"] == "${data.aws_iam_policy_document.read_database_secret.json}"
    assert statement["actions"] == ["secretsmanager:GetSecretValue"]
    assert statement["resources"] == ["${var.database_secret_arn}"]
    assert "condition" not in statement and statement.get("effect", "Allow") == "Allow"
    assert "aws_iam_policy" not in APPLICATION.resources and "aws_iam_user" not in APPLICATION.resources
    # A document that merges another one (source_ or override_policy_documents) could add permissions unseen.
    assert all(set(body) == {"statement"} for body in APPLICATION.data["aws_iam_policy_document"].values())


def test_instances_require_imdsv2_and_encrypt_their_disk():
    launch_template = APPLICATION.resources["aws_launch_template"]["application"]
    (metadata,) = launch_template["metadata_options"]
    (mapping,) = launch_template["block_device_mappings"]

    assert metadata["http_tokens"] == "required" and metadata["http_put_response_hop_limit"] == 1
    assert mapping["ebs"][0]["encrypted"] is True


# --- Auto Scaling ----------------------------------------------------------------------------------


def test_the_group_serves_the_target_group_uses_the_latest_template_and_scales_on_cpu():
    group = APPLICATION.resources["aws_autoscaling_group"]["application"]
    policy = APPLICATION.resources["aws_autoscaling_policy"]["cpu_target_tracking"]

    assert group["target_group_arns"] == ["${aws_lb_target_group.application.arn}"]
    assert group["vpc_zone_identifier"] == "${var.private_subnet_ids}"
    assert group["launch_template"] == [
        {"id": "${aws_launch_template.application.id}", "version": "${aws_launch_template.application.latest_version}"}
    ]
    assert policy["autoscaling_group_name"] == "${aws_autoscaling_group.application.name}"
    assert policy["policy_type"] == "TargetTrackingScaling"
    assert policy["target_tracking_configuration"][0]["predefined_metric_specification"][0]["predefined_metric_type"] == "ASGAverageCPUUtilization"
    assert group["lifecycle"] == [{"ignore_changes": ["desired_capacity"]}]


def test_a_release_launches_replacements_first_and_rolls_back_if_they_fail():
    (refresh,) = APPLICATION.resources["aws_autoscaling_group"]["application"]["instance_refresh"]
    (preferences,) = refresh["preferences"]

    assert refresh["strategy"] == "Rolling"
    assert preferences["min_healthy_percentage"] == 100
    assert preferences["max_healthy_percentage"] > 100
    assert preferences["auto_rollback"] is True


def test_the_load_balancer_checks_health_on_the_port_the_instances_listen_on():
    target_group = APPLICATION.resources["aws_lb_target_group"]["application"]
    (check,) = target_group["health_check"]

    assert target_group["port"] == 8080 and check["path"] == "/health" and check["port"] == "traffic-port"
    assert APPLICATION.resources["aws_lb"]["this"]["security_groups"] == ["${var.load_balancer_security_group_id}"]
    assert APPLICATION.resources["aws_lb"]["this"]["subnets"] == "${var.public_subnet_ids}"
    assert APPLICATION.resources["aws_launch_template"]["application"]["network_interfaces"] == [
        {"associate_public_ip_address": False, "security_groups": ["${var.application_security_group_id}"]}
    ]
