"""Run the application that user_data installs, with stand-ins for aws and psql."""

import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "modules" / "application" / "user_data.sh.tftpl").read_text()
SECRET_ARN = "arn:aws:secretsmanager:ap-south-1:111122223333:secret:rds-demo"
VALUES = {
    "database_host": "db.internal",
    "database_port": "5432",
    "database_name": "appdb",
    "database_secret_arn": SECRET_ARN,
}
PASSWORD = "s3cr3t-from-secrets-manager"

FAKE_AWS = f"""#!{sys.executable}
import json, sys
if "{SECRET_ARN}" not in sys.argv or "ap-south-1" not in sys.argv:
    sys.exit(2)
print(json.dumps({{"username": "appadmin", "password": "{PASSWORD}"}}))
"""

# Succeeds only for a real query made with the managed credentials.
FAKE_PSQL = f"""#!{sys.executable}
import os, pathlib, sys
with open(pathlib.Path(__file__).with_name("psql.calls"), "a") as calls:
    calls.write("call\\n")
expected = {{"PGHOST": "db.internal", "PGDATABASE": "appdb", "PGUSER": "appadmin", "PGPASSWORD": "{PASSWORD}"}}
if any(os.environ.get(key) != value for key, value in expected.items()) or "SELECT 1" not in sys.argv:
    sys.exit(2)
if pathlib.Path(__file__).with_name("database.down").exists():
    sys.stderr.write("could not connect to server")
    sys.exit(2)
print(1)
"""


def render():
    text = TEMPLATE
    for name, value in VALUES.items():
        text = text.replace("${%s}" % name, value)
    assert "${" not in text and "%{" not in text, "unexpected Terraform template sequence"
    return text


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@pytest.fixture
def tools(tmp_path):
    for name, source in (("aws", FAKE_AWS), ("psql", FAKE_PSQL)):
        (tmp_path / name).write_text(source)
        (tmp_path / name).chmod(0o755)
    return tmp_path


@pytest.fixture
def start(tmp_path):
    """Start the app with the environment its systemd unit would give it."""
    processes = []

    def _start(tools_directory):
        script = render()
        source = re.search(r"<<'PYTHON'\n(.*?)\nPYTHON\n", script, re.S).group(1)
        port = free_port()
        program = tmp_path / "app.py"
        program.write_text(source.replace("8080", str(port)))
        unit = dict(re.findall(r"^Environment=(\w+)=(.*)$", script, re.M))
        environment = {**unit, "PATH": str(tools_directory)}
        process = subprocess.Popen([sys.executable, str(program)], env=environment, stdout=subprocess.DEVNULL)
        processes.append(process)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.1).close()
                return port
            except OSError:
                time.sleep(0.05)
        raise AssertionError("the app did not start")

    yield _start
    for process in processes:
        process.kill()
        process.wait()


def get(port, path, timeout=3):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}{path}", timeout=timeout) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def test_health_responds_while_another_client_holds_a_connection_open(start, tools):
    port = start(tools)

    with socket.create_connection(("127.0.0.1", port)):
        assert get(port, "/health", timeout=2)[0] == 200


def test_db_status_runs_a_query_with_the_managed_credentials(start, tools):
    status, body = get(start(tools), "/db-status")

    assert status == 200
    assert json.loads(body) == {"database": "appdb", "query_ok": True}


def test_db_status_reports_a_failed_query_without_leaking_credentials(start, tools):
    (tools / "database.down").touch()

    status, body = get(start(tools), "/db-status")

    assert status == 503
    assert json.loads(body) == {"database": "appdb", "query_ok": False}
    assert PASSWORD not in body


def test_repeated_status_requests_do_not_repeat_the_query(start, tools):
    port = start(tools)

    for _ in range(3):
        assert get(port, "/db-status")[0] == 200

    assert (tools / "psql.calls").read_text().splitlines() == ["call"]


def test_health_does_not_depend_on_the_database_tools(start, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    port = start(empty)

    assert get(port, "/health")[0] == 200
    assert get(port, "/db-status")[0] == 503


def test_user_data_is_valid_bash(tmp_path):
    script = tmp_path / "user_data.sh"
    script.write_text(render())

    subprocess.run(["bash", "-n", str(script)], check=True)
