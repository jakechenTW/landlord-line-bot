from pathlib import Path
import re

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = PROJECT_ROOT / ".github" / "workflows"
CANONICAL_IMAGE = "ghcr.io/jakechentw/landlord-line-bot"
PINNED_SETUP_UV = (
    "astral-sh/setup-uv@08807647e7069bb48b6ef5acd8ec9567f424441b"
)


def load_workflow(name: str) -> dict[str, object]:
    return yaml.load(
        (WORKFLOW_ROOT / name).read_text(),
        Loader=yaml.BaseLoader,
    )


def job_commands(job: dict[str, object]) -> str:
    steps = job["steps"]
    return "\n".join(step.get("run", "") for step in steps)


def used_actions(workflow: dict[str, object]) -> set[str]:
    return {
        step["uses"]
        for job in workflow["jobs"].values()
        for step in job.get("steps", [])
        if "uses" in step
    }


def test_ci_triggers_and_permissions_are_read_only():
    workflow = load_workflow("ci.yml")

    assert workflow["on"]["pull_request"] == {}
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "true"


def test_ci_runs_all_language_and_container_checks():
    quality = load_workflow("_quality.yml")
    jobs = quality["jobs"]

    python_commands = job_commands(jobs["python"])
    assert "uv sync --frozen" in python_commands
    assert "uv run playwright install --with-deps chromium" in python_commands
    assert "uv run ruff check ." in python_commands
    assert "uv run mypy apps" in python_commands
    assert "uv run mypy ." not in python_commands
    assert "uv run pytest" in python_commands

    frontend_commands = job_commands(jobs["frontend"])
    assert "npm ci" in frontend_commands
    assert "npm test" in frontend_commands
    assert "npm run typecheck" in frontend_commands
    assert "npm run build" in frontend_commands
    assert "git diff --exit-code -- static/dist/liff.js" in frontend_commands

    workflow = load_workflow("ci.yml")
    assert workflow["jobs"]["quality"]["uses"] == "./.github/workflows/_quality.yml"
    assert workflow["jobs"]["container"]["needs"] == ["quality"]
    build_step = next(
        step
        for step in workflow["jobs"]["container"]["steps"]
        if step.get("uses") == "docker/build-push-action@v7"
    )
    assert build_step["with"]["push"] == "false"


def test_ci_actions_use_approved_versions():
    workflows = (load_workflow("_quality.yml"), load_workflow("ci.yml"))
    actions = set().union(*(used_actions(workflow) for workflow in workflows))

    assert PINNED_SETUP_UV in actions
    assert all(
        action == PINNED_SETUP_UV
        or re.fullmatch(r"[^@]+@v[1-9][0-9]*", action)
        for action in actions
    )


def test_release_trigger_permissions_and_dependency_chain():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert workflow["on"] == {"push": {"tags": ["v*.*.*"]}}
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert jobs["quality"]["needs"] == ["validate-tag"]
    assert jobs["quality"]["uses"] == "./.github/workflows/_quality.yml"
    assert jobs["image"]["needs"] == ["validate-tag", "quality"]
    assert jobs["image"]["permissions"] == {
        "contents": "read",
        "packages": "write",
    }
    assert jobs["github-release"]["needs"] == ["image"]
    assert jobs["github-release"]["permissions"] == {"contents": "write"}
    assert jobs["image"]["outputs"]["digest"] == "${{ steps.build.outputs.digest }}"


def test_release_revalidates_source_and_publishes_multi_platform_image():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert "GITHUB_REF_NAME" in job_commands(jobs["validate-tag"])

    image_steps = jobs["image"]["steps"]
    login = next(step for step in image_steps if step.get("uses") == "docker/login-action@v4")
    assert login["with"]["registry"] == "ghcr.io"
    assert login["with"]["password"] == "${{ secrets.GITHUB_TOKEN }}"

    metadata = next(
        step for step in image_steps if step.get("uses") == "docker/metadata-action@v6"
    )
    tags = metadata["with"]["tags"]
    assert "type=semver,pattern={{version}}" in tags
    assert "type=semver,pattern={{major}}.{{minor}}" in tags
    assert "type=semver,pattern={{major}}" in tags
    assert "type=sha,format=long" in tags
    assert "type=raw,value=latest" in tags

    build = next(
        step for step in image_steps if step.get("uses") == "docker/build-push-action@v7"
    )
    assert build["with"]["platforms"] == "linux/amd64,linux/arm64"
    assert build["with"]["push"] == "true"


def test_release_uses_canonical_image_name_everywhere():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert workflow["env"]["IMAGE"] == CANONICAL_IMAGE

    metadata = next(
        step
        for step in jobs["image"]["steps"]
        if step.get("uses") == "docker/metadata-action@v6"
    )
    assert metadata["with"]["images"] == "${{ env.IMAGE }}"

    summary = next(
        step for step in jobs["image"]["steps"] if step.get("name") == "Record immutable image"
    )
    assert "${IMAGE}@${{ steps.build.outputs.digest }}" in summary["run"]

    assert "Container image: ${IMAGE}@${DIGEST}" in job_commands(
        jobs["github-release"]
    )


def test_release_is_created_last_with_generated_notes_and_digest():
    workflow = load_workflow("release.yml")
    release_job = workflow["jobs"]["github-release"]
    command = job_commands(release_job)

    assert "gh release create" in command
    assert "--verify-tag" in command
    assert "--generate-notes" in command
    assert "--prerelease" in command
    assert "needs.image.outputs.digest" in str(release_job)
    assert release_job["env"]["GH_REPO"] == "${{ github.repository }}"


def test_release_actions_use_stable_major_versions():
    workflow = load_workflow("release.yml")

    assert used_actions(workflow)
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in used_actions(workflow))
