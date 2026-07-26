import json
from pathlib import Path

import yaml
from django.urls import reverse


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_compose_has_separate_healthy_persistent_production_topology():
    compose = yaml.safe_load((PROJECT_ROOT / "compose.yaml").read_text())
    services = compose["services"]

    assert set(services) == {
        "web",
        "worker",
        "beat",
        "postgres",
        "redis",
        "minio",
        "minio-init",
    }
    app_images = {
        services[name]["image"]
        for name in ("web", "worker", "beat")
    }
    assert len(app_images) == 1
    assert app_images.pop().startswith("${APP_IMAGE:")
    assert services["web"]["ports"] == [
        "127.0.0.1:${WEB_PORT:-8000}:8000"
    ]
    assert services["worker"]["command"] == [
        "celery",
        "-A",
        "config",
        "worker",
        "-l",
        "INFO",
    ]
    assert all(
        services[name]["environment"]["DJANGO_SETTINGS_MODULE"]
        == "config.settings.production"
        for name in ("web", "worker", "beat")
    )
    assert all(
        services[name]["restart"] == "unless-stopped"
        for name in ("web", "worker", "beat")
    )
    assert all("healthcheck" in services[name] for name in ("postgres", "redis", "minio"))
    assert "healthcheck" in services["web"]
    assert services["minio-init"]["restart"] == "no"
    assert services["minio-init"]["image"] == (
        "minio/mc:RELEASE.2025-08-13T08-35-41Z-cpuv1"
    )
    assert services["minio"]["environment"] == {
        "MINIO_ROOT_USER": "${MINIO_ROOT_USER:?Set MINIO_ROOT_USER}",
        "MINIO_ROOT_PASSWORD": (
            "${MINIO_ROOT_PASSWORD:?Set MINIO_ROOT_PASSWORD}"
        ),
    }
    minio_init = services["minio-init"]
    assert minio_init["environment"]["MINIO_ROOT_USER"].startswith(
        "${MINIO_ROOT_USER:"
    )
    assert minio_init["environment"][
        "PRIVATE_FILES_ACCESS_KEY_ID"
    ].startswith("${PRIVATE_FILES_ACCESS_KEY_ID:")
    init_command = minio_init["command"][0]
    assert "mc admin user info" in init_command
    assert "|| mc admin user add" in init_command
    assert "mc admin user add" in init_command
    assert "mc admin policy create" in init_command
    assert "mc admin policy attach" in init_command
    assert all(
        not service.get("image", "").endswith((":latest", ":main"))
        for service in services.values()
    )
    assert all(
        not any(
            bind.startswith((".", "/"))
            for bind in services[name].get("volumes", [])
        )
        for name in ("web", "worker", "beat")
    )
    assert set(compose["volumes"]) == {
        "postgres-data",
        "redis-data",
        "minio-data",
        "celery-beat-data",
    }


def test_dockerfile_has_frozen_runtime_only_non_root_gunicorn_image():
    raw_lines = (PROJECT_ROOT / "Dockerfile").read_text().splitlines()
    instructions = [
        line.strip()
        for line in raw_lines
        if line.strip() and not line.lstrip().startswith("#")
    ]

    assert any(line.startswith("FROM python:3.13") for line in instructions)
    assert any(
        line == "RUN uv sync --frozen --no-dev --no-install-project"
        for line in instructions
    )
    assert any(
        "manage.py collectstatic --noinput" in line
        for line in instructions
    )
    user_index = instructions.index("USER app")
    writable_directory_index = next(
        index
        for index, line in enumerate(instructions)
        if line.startswith("RUN mkdir -p ")
        and "/app/staticfiles" in line
        and "/app/run/celery" in line
    )
    command_line = next(line for line in raw_lines if line.startswith("CMD "))
    cmd_index = instructions.index(command_line)
    assert writable_directory_index < user_index < cmd_index
    command = json.loads(command_line.removeprefix("CMD "))
    assert command[:2] == ["gunicorn", "config.wsgi:application"]
    assert any(line.startswith("HEALTHCHECK ") for line in instructions)


def test_docker_context_excludes_secrets_caches_and_private_data():
    patterns = {
        line.strip()
        for line in (PROJECT_ROOT / ".dockerignore").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }

    assert {
        ".env",
        ".env.*",
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        "private_uploads",
        "media",
        "static/src",
    }.issubset(patterns)
    assert "!static/dist/liff.js" in patterns


def test_operations_guide_covers_required_runbook_sections():
    guide = (PROJECT_ROOT / "docs/operations/deployment.md").read_text()
    headings = {
        line.removeprefix("## ").strip()
        for line in guide.splitlines()
        if line.startswith("## ")
    }

    assert {
        "Architecture and TLS boundary",
        "Required environment",
        "Deploy",
        "LINE endpoints",
        "Backups and restore verification",
        "Credential and encryption-key rotation",
        "Troubleshooting",
        "Rollback",
    }.issubset(headings)
    assert "docker compose config --quiet" in guide
    assert "python manage.py migrate" in guide
    assert "python manage.py readiness" in guide
    assert "collectstatic --noinput --check" not in guide
    assert "collectstatic --noinput --dry-run" in guide
    assert "findstatic dist/liff.js" in guide
    assert f"${{PUBLIC_BASE_URL}}{reverse('line-webhook')}" in guide
    assert f"${{PUBLIC_BASE_URL}}{reverse('app-liff-login')}" in guide
    assert "`MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`" in guide
    assert "bucket-scoped" in guide


def test_operations_guide_documents_automatic_release_and_recovery():
    guide = (PROJECT_ROOT / "docs/operations/deployment.md").read_text()

    assert "semantic-release" in guide
    assert "`fix`" in guide
    assert "`feat`" in guide
    assert "`BREAKING CHANGE`" in guide
    assert "do not create a release" in guide
    assert "workflow summary" in guide
    assert "Release recovery" in guide
    assert "vMAJOR.MINOR.PATCH" in guide
    assert "Git tags and GitHub Releases" in guide
    assert "select `main`" in guide
    assert "superseded" in guide
    assert "exact-version and full-SHA tags" in guide
    assert "does not update the major/minor, major, or `latest` aliases" in guide
    assert "git tag -a" not in guide
    assert "v1.2.3-rc.1" not in guide
