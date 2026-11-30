"""Input validation that can be checked without Terraform."""

import pathlib
import re

import pytest

VARIABLES = (pathlib.Path(__file__).resolve().parents[1] / "variables.tf").read_text()


@pytest.mark.parametrize("prefix, allowed", [(15, False), (16, True), (23, True), (24, False)])
def test_vpc_size_leaves_room_for_the_load_balancer_subnets(prefix, allowed):
    # Subnets are four bits smaller than the VPC, and an ALB needs /27 or larger.
    pattern = re.search(r'regex\("([^"]+)", var\.vpc_cidr\)', VARIABLES).group(1)

    assert bool(re.search(pattern, f"10.0.0.0/{prefix}")) is allowed
