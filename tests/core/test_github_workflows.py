from pathlib import Path
import re

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = PROJECT_ROOT / ".github" / "workflows"
CANONICAL_IMAGE = "ghcr.io/jakechentw/landlord-line-bot"
PINNED_SETUP_UV = "astral-sh/setup-uv@08807647e7069bb48b6ef5acd8ec9567f424441b"
PUBLICATION_CONCURRENCY_GROUP = "${{ github.repository }}-publication"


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
        action == PINNED_SETUP_UV or re.fullmatch(r"[^@]+@v[1-9][0-9]*", action)
        for action in actions
    )


def test_quality_workflow_accepts_an_optional_source_ref():
    workflow = load_workflow("_quality.yml")

    assert workflow["on"]["workflow_call"]["inputs"]["ref"] == {
        "required": "false",
        "type": "string",
    }
    for job_name in ("python", "frontend"):
        checkout = next(
            step
            for step in workflow["jobs"][job_name]["steps"]
            if step.get("uses") == "actions/checkout@v6"
        )
        assert checkout["with"]["ref"] == "${{ inputs.ref || github.sha }}"


def test_ci_serializes_main_and_releases_only_after_all_checks():
    workflow = load_workflow("ci.yml")
    release = workflow["jobs"]["release"]

    assert workflow["concurrency"]["cancel-in-progress"] == (
        "${{ github.event_name == 'pull_request' }}"
    )
    assert release["needs"] == ["quality", "container"]
    assert release["if"] == (
        "${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}"
    )
    assert release["permissions"] == {
        "contents": "write",
        "packages": "write",
    }
    assert release["concurrency"] == {
        "group": PUBLICATION_CONCURRENCY_GROUP,
        "cancel-in-progress": "false",
    }


def test_ci_release_uses_locked_tooling_full_history_and_builtin_token():
    release = load_workflow("ci.yml")["jobs"]["release"]
    steps = release["steps"]

    checkout = next(step for step in steps if step.get("uses") == "actions/checkout@v6")
    assert checkout["with"]["fetch-depth"] == "0"
    setup_node = next(step for step in steps if step.get("uses") == "actions/setup-node@v6")
    assert setup_node["with"]["node-version"] == "24"
    commands = job_commands(release)
    assert "npm ci" in commands
    assert "npm run release" in commands
    assert "npx " not in commands
    release_step = next(step for step in steps if step.get("name") == "Semantic release")
    assert release_step["env"]["GITHUB_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}"
    assert release_step["env"]["IMAGE"] == CANONICAL_IMAGE


def test_ci_release_prepares_multi_platform_ghcr_publication():
    release = load_workflow("ci.yml")["jobs"]["release"]
    actions = {step["uses"] for step in release["steps"] if "uses" in step}

    assert {
        "docker/login-action@v4",
        "docker/setup-qemu-action@v4",
        "docker/setup-buildx-action@v4",
    }.issubset(actions)
    login = next(step for step in release["steps"] if step.get("uses") == "docker/login-action@v4")
    assert login["with"]["registry"] == "ghcr.io"
    assert login["with"]["password"] == "${{ secrets.GITHUB_TOKEN }}"


def test_recovery_is_manual_stable_tag_only_and_read_only_by_default():
    workflow = load_workflow("release.yml")

    assert set(workflow["on"]) == {"workflow_dispatch"}
    tag_input = workflow["on"]["workflow_dispatch"]["inputs"]["tag"]
    assert tag_input["required"] == "true"
    assert tag_input["type"] == "string"
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"] == {
        "group": PUBLICATION_CONCURRENCY_GROUP,
        "cancel-in-progress": "false",
    }

    validate_commands = job_commands(workflow["jobs"]["validate"])
    assert "vMAJOR.MINOR.PATCH" in validate_commands
    assert "git merge-base --is-ancestor" in validate_commands
    assert "origin/main" in validate_commands
    assert "gh api --include --silent" in validate_commands
    assert "HTTP/[0-9.]+ 404" in validate_commands
    assert "Unable to verify whether a GitHub Release already exists" in validate_commands
    assert workflow["jobs"]["validate"]["steps"][0]["name"] == "Require workflow branch main"
    assert '"$GITHUB_REF" != "refs/heads/main"' in validate_commands
    assert "Recovery workflow must be run from main" in validate_commands


def test_recovery_validates_tagged_source_before_publishing():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert jobs["quality"]["needs"] == ["validate"]
    assert jobs["quality"]["uses"] == "./.github/workflows/_quality.yml"
    assert jobs["quality"]["with"]["ref"] == "${{ needs.validate.outputs.commit }}"
    assert jobs["image"]["needs"] == ["validate", "quality"]
    assert jobs["image"]["permissions"] == {
        "contents": "read",
        "packages": "write",
    }
    image_checkout = next(
        step for step in jobs["image"]["steps"] if step.get("uses") == "actions/checkout@v6"
    )
    assert image_checkout["with"]["ref"] == "${{ needs.validate.outputs.commit }}"
    assert jobs["github-release"]["needs"] == ["validate", "image"]
    assert jobs["github-release"]["permissions"] == {"contents": "write"}


def test_superseded_recovery_preserves_moving_image_aliases():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]
    validate_commands = job_commands(jobs["validate"])
    image_commands = job_commands(jobs["image"])

    assert jobs["validate"]["outputs"]["immutable_only"] == (
        "${{ steps.tag.outputs.immutable_only }}"
    )
    assert "git tag --merged origin/main --sort=-version:refname" in validate_commands
    assert '"$newest_stable_tag" != "$TAG"' in validate_commands
    assert "immutable_only=true" in validate_commands
    assert "immutable_only=false" in validate_commands
    assert jobs["image"]["env"]["IMMUTABLE_ONLY"] == (
        "${{ needs.validate.outputs.immutable_only }}"
    )
    assert '"$IMMUTABLE_ONLY" == "true"' in image_commands
    assert "--immutable-only" in image_commands


def test_recovery_calls_shared_publisher_and_creates_release_last():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]
    image_commands = job_commands(jobs["image"])
    release_commands = job_commands(jobs["github-release"])

    assert "npm ci" in image_commands
    assert "node scripts/publish_container.mjs" in image_commands
    assert "needs.validate.outputs.version" in image_commands
    assert "needs.validate.outputs.commit" in image_commands
    assert jobs["image"]["outputs"]["digest"] == "${{ steps.publish.outputs.digest }}"
    assert "gh release create" in release_commands
    assert "--verify-tag" in release_commands
    assert "--generate-notes" in release_commands
    assert "git fetch --force origin" in release_commands
    assert 'git rev-list -n 1 "$TAG"' in release_commands
    assert '"$remote_commit" != "$COMMIT"' in release_commands
    assert "needs.image.outputs.digest" in str(jobs["github-release"])
    assert jobs["github-release"]["env"]["GH_REPO"] == "${{ github.repository }}"


def test_release_actions_use_stable_major_versions():
    workflows = (load_workflow("ci.yml"), load_workflow("release.yml"))
    actions = set().union(*(used_actions(workflow) for workflow in workflows))

    assert actions
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in actions)
