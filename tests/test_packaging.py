"""Offline packaging, network isolation, Keycloak realm, and OIDC JWKS tests."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import hcl2
import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa

from core.config import Settings
from services.governance.auth import verify_token

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_docker_compose_private_network_and_no_db_ports() -> None:
    """Databases live strictly on private_net (internal: true) with zero host ports."""
    compose_path = REPO_ROOT / "infra" / "docker-compose.yml"
    raw_text = compose_path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw_text)

    assert data["networks"]["private_net"]["internal"] is True

    for db_service in ("postgres", "erp_postgres"):
        svc = data["services"][db_service]
        assert "ports" not in svc
        assert svc["networks"] == ["private_net"]

    assert "d:\\" not in raw_text.lower()
    assert "c:\\" not in raw_text.lower()
    assert "/users/" not in raw_text.lower()
    assert "nvapi-" not in raw_text.lower()


def test_keycloak_realm_contains_all_roles() -> None:
    """Keycloak realm JSON is valid and defines all 6 NexusOps roles."""
    realm_path = REPO_ROOT / "infra" / "keycloak" / "nexusops-realm.json"
    realm = json.loads(realm_path.read_text(encoding="utf-8"))

    assert realm["realm"] == "nexusops"
    role_names = {r["name"] for r in realm["roles"]["realm"]}
    assert role_names == {
        "FINANCE",
        "FINANCE_MANAGER",
        "DEVELOPER",
        "IT_LEAD",
        "GUEST",
        "ADMIN",
    }


def test_dockerfiles_exist_with_expected_entrypoints() -> None:
    """API and Web Dockerfiles exist and configure uvicorn and nginx."""
    api_df = (REPO_ROOT / "infra" / "Dockerfile.api").read_text(encoding="utf-8")
    web_df = (REPO_ROOT / "infra" / "Dockerfile.web").read_text(encoding="utf-8")

    assert "uvicorn" in api_df
    assert "services.api.main:app" in api_df
    assert "nginx" in web_df


def test_verify_token_supports_oidc_rs256_and_keycloak_roles() -> None:
    """verify_token validates RS256 OIDC tokens via JWKS and extracts realm_access.roles."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    token = jwt.encode(
        {
            "sub": "kc-user-42",
            "iss": "http://localhost:8080/realms/nexusops",
            "aud": "nexusops-web",
            "realm_access": {"roles": ["offline_access", "FINANCE_MANAGER"]},
            "department": "finance",
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "demo-kid"},
    )

    fake_jwk_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=public_key)
    )
    settings = Settings(
        _env_file=None,
        oidc_jwks_url="http://keycloak:8080/realms/nexusops/protocol/openid-connect/certs",
        oidc_issuer="http://localhost:8080/realms/nexusops",
        oidc_audience="nexusops-web",
    )

    claims = verify_token(token, settings=settings, jwk_client=fake_jwk_client)
    assert claims.sub == "kc-user-42"
    assert claims.role == "FINANCE_MANAGER"
    assert claims.department == "finance"


def test_aws_terraform_hcl_validates_and_enforces_private_rds() -> None:
    """All infra/aws/*.tf files parse cleanly, define required resources, and have no secrets."""
    aws_dir = REPO_ROOT / "infra" / "aws"
    tf_files = sorted(aws_dir.glob("*.tf"))
    assert len(tf_files) >= 6

    resources_by_type: dict[str, list[dict[str, object]]] = {}
    named_resources: dict[tuple[str, str], dict[str, object]] = {}
    for tf_file in tf_files:
        raw = tf_file.read_text(encoding="utf-8")
        assert "nvapi-" not in raw.lower()
        assert "sk-nexusops-local" not in raw.lower()

        with tf_file.open("r", encoding="utf-8") as fh:
            parsed = hcl2.load(fh)
        for block in parsed.get("resource", []):
            for rtype, rmap in block.items():
                clean_type = rtype.strip('"')
                for rname, rbody in rmap.items():
                    resources_by_type.setdefault(clean_type, []).append(rbody)
                    named_resources[(clean_type, rname.strip('"'))] = rbody

    assert len(resources_by_type.get("aws_vpc", [])) == 1
    assert len(resources_by_type.get("aws_ecs_cluster", [])) == 1
    assert len(resources_by_type.get("aws_ecs_task_definition", [])) == 3
    assert len(resources_by_type.get("aws_secretsmanager_secret", [])) >= 5

    rds_instances = resources_by_type.get("aws_db_instance", [])
    assert len(rds_instances) == 2
    for rds in rds_instances:
        assert rds["publicly_accessible"] is False
        assert rds["storage_encrypted"] is True

    api_task = named_resources[("aws_ecs_task_definition", "api")]
    api_container_defs = str(api_task["container_definitions"])
    assert "DATABASE_URL" in api_container_defs
    assert "aws_secretsmanager_secret.nexusops_db_credentials.arn" in api_container_defs
    assert "ERP_DATABASE_URL" in api_container_defs
    assert "aws_secretsmanager_secret.erp_db_credentials.arn" in api_container_defs
    assert "NEXUSOPS_RDS_ENDPOINT" in api_container_defs
    assert "aws_db_instance.nexusops.endpoint" in api_container_defs
    assert "ERP_RDS_ENDPOINT" in api_container_defs
    assert "aws_db_instance.legacy_erp.endpoint" in api_container_defs


def test_optional_terraform_cli_validate() -> None:
    """If terraform CLI is installed, run offline validate; otherwise skip cleanly."""
    terraform_bin = shutil.which("terraform")
    if terraform_bin is None:
        pytest.skip("terraform CLI not installed on PATH")

    aws_dir = REPO_ROOT / "infra" / "aws"
    subprocess.run([terraform_bin, "init", "-backend=false"], cwd=aws_dir, check=True)
    subprocess.run([terraform_bin, "validate"], cwd=aws_dir, check=True)
