# GitHub CI and Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add GitHub Actions CI for pull requests and `main`, plus tag-driven multi-architecture GHCR and GitHub releases.

**Architecture:** Keep read-only CI and privileged release automation in separate workflow files. Exercise both workflows through repository-level YAML contract tests, run Python and frontend validation in parallel, and allow image publication and GitHub Release creation only through explicit job dependencies.

**Tech Stack:** GitHub Actions, Python 3.13, uv 0.9.17, Django 5.2, pytest, Ruff, mypy, Node.js 24, npm, Vitest, TypeScript, Docker Buildx, QEMU, GHCR, GitHub CLI.

## Global Constraints

- CI runs for pull requests and pushes to `main`.
- Releases run only for pushed tags matching `v*.*.*` and reject tags that are not valid `vMAJOR.MINOR.PATCH` or `vMAJOR.MINOR.PATCH-prerelease`.
- CI uses only `contents: read`; only the image job receives `packages: write`, and only the GitHub Release job receives `contents: write`.
- Python dependency installation uses `uv sync --frozen` with Python 3.13 and uv 0.9.17.
- Frontend dependency installation uses `npm ci` with Node.js 24.
- Stable releases publish exact, major/minor, major, full-SHA, and `latest` tags.
- Prereleases publish only exact and full-SHA tags and create a prerelease GitHub Release.
- Production images target `linux/amd64` and `linux/arm64`.
- No production application secret or custom registry secret is used.
- GitHub Actions are referenced by current stable major versions: `actions/checkout@v6`, `actions/setup-python@v6`, `actions/setup-node@v6`, `astral-sh/setup-uv@v8`, `docker/login-action@v4`, `docker/setup-qemu-action@v4`, `docker/setup-buildx-action@v4`, `docker/metadata-action@v6`, and `docker/build-push-action@v7`.

---

### Task 1: CI workflow contract and implementation

**Files:**
- Create: `tests/core/test_github_workflows.py`
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Produces: `load_workflow(name: str) -> dict[str, object]`, a test helper that preserves the literal YAML key `on`.
- Produces: the required GitHub status jobs `Python`, `Frontend`, and `Container`.

- [ ] **Step 1: Write the failing CI contract tests**

Create `tests/core/test_github_workflows.py` with:

```python
from pathlib import Path
import re

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = PROJECT_ROOT / ".github" / "workflows"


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
    workflow = load_workflow("ci.yml")
    jobs = workflow["jobs"]

    python_commands = job_commands(jobs["python"])
    assert "uv sync --frozen" in python_commands
    assert "uv run ruff check ." in python_commands
    assert "uv run mypy ." in python_commands
    assert "uv run pytest" in python_commands

    frontend_commands = job_commands(jobs["frontend"])
    assert "npm ci" in frontend_commands
    assert "npm test" in frontend_commands
    assert "npm run typecheck" in frontend_commands
    assert "npm run build" in frontend_commands
    assert "git diff --exit-code -- static/dist/liff.js" in frontend_commands

    assert jobs["container"]["needs"] == ["python", "frontend"]
    build_step = next(
        step
        for step in jobs["container"]["steps"]
        if step.get("uses") == "docker/build-push-action@v7"
    )
    assert build_step["with"]["push"] == "false"


def test_ci_actions_use_stable_major_versions():
    workflow = load_workflow("ci.yml")

    assert used_actions(workflow)
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in used_actions(workflow))
```

- [ ] **Step 2: Run the CI contract tests to verify they fail**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py -q
```

Expected: FAIL with `FileNotFoundError` for `.github/workflows/ci.yml`.

- [ ] **Step 3: Create the read-only CI workflow**

Create `.github/workflows/ci.yml` with:

```yaml
name: CI

on:
  pull_request: {}
  push:
    branches:
      - main

permissions:
  contents: read

concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true

jobs:
  python:
    name: Python
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - uses: astral-sh/setup-uv@v8
        with:
          version: "0.9.17"
          enable-cache: true
      - run: uv sync --frozen
      - run: uv run ruff check .
      - run: uv run mypy .
      - run: uv run pytest

  frontend:
    name: Frontend
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-node@v6
        with:
          node-version: "24"
          cache: npm
      - run: npm ci
      - run: npm test
      - run: npm run typecheck
      - run: npm run build
      - run: git diff --exit-code -- static/dist/liff.js

  container:
    name: Container
    needs:
      - python
      - frontend
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: docker/setup-buildx-action@v4
      - uses: docker/build-push-action@v7
        env:
          DOCKER_BUILD_RECORD_UPLOAD: "false"
        with:
          context: .
          push: false
          cache-from: type=gha
          cache-to: type=gha,mode=max
```

- [ ] **Step 4: Run the CI contract and existing packaging tests**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py tests/core/test_packaging.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit the CI workflow**

```bash
git add .github/workflows/ci.yml tests/core/test_github_workflows.py
git commit -m "ci: add pull request quality gates"
```

### Task 2: Release workflow contract and implementation

**Files:**
- Modify: `tests/core/test_github_workflows.py`
- Create: `.github/workflows/release.yml`

**Interfaces:**
- Consumes: the same Python and frontend commands enforced for CI.
- Produces: `image.outputs.digest`, the immutable GHCR manifest digest used by the final release job.
- Produces: GHCR tags for exact SemVer, stable moving versions, full Git SHA, and stable `latest`.

- [ ] **Step 1: Add failing release contract tests**

Append to `tests/core/test_github_workflows.py`:

```python
def test_release_trigger_permissions_and_dependency_chain():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert workflow["on"] == {"push": {"tags": ["v*.*.*"]}}
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    assert jobs["image"]["needs"] == ["validate-tag", "python", "frontend"]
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
    for command in (
        "uv sync --frozen",
        "uv run ruff check .",
        "uv run mypy .",
        "uv run pytest",
    ):
        assert command in job_commands(jobs["python"])
    for command in (
        "npm ci",
        "npm test",
        "npm run typecheck",
        "npm run build",
        "git diff --exit-code -- static/dist/liff.js",
    ):
        assert command in job_commands(jobs["frontend"])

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
    assert "ghcr.io/${{ github.repository }}" in metadata["with"]["images"]


def test_release_is_created_last_with_generated_notes_and_digest():
    workflow = load_workflow("release.yml")
    command = job_commands(workflow["jobs"]["github-release"])

    assert "gh release create" in command
    assert "--verify-tag" in command
    assert "--generate-notes" in command
    assert "--prerelease" in command
    assert "needs.image.outputs.digest" in str(workflow["jobs"]["github-release"])


def test_release_actions_use_stable_major_versions():
    workflow = load_workflow("release.yml")

    assert used_actions(workflow)
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in used_actions(workflow))
```

- [ ] **Step 2: Run the release contract tests to verify they fail**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py -q
```

Expected: CI tests pass and release tests fail with `FileNotFoundError` for `.github/workflows/release.yml`.

- [ ] **Step 3: Create the tag-driven release workflow**

Create `.github/workflows/release.yml` with:

```yaml
name: Release

on:
  push:
    tags:
      - "v*.*.*"

permissions:
  contents: read

concurrency:
  group: release-${{ github.ref }}
  cancel-in-progress: false

jobs:
  validate-tag:
    name: Validate tag
    runs-on: ubuntu-latest
    steps:
      - name: Require semantic version tag
        shell: bash
        run: |
          semver_pattern='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-((0|[1-9][0-9]*)|[0-9]*[A-Za-z-][0-9A-Za-z-]*)(\.((0|[1-9][0-9]*)|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?$'
          if [[ ! "$GITHUB_REF_NAME" =~ $semver_pattern ]]; then
            echo "::error::Release tag must be vMAJOR.MINOR.PATCH or vMAJOR.MINOR.PATCH-prerelease"
            exit 1
          fi

  python:
    name: Python
    needs:
      - validate-tag
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - uses: astral-sh/setup-uv@v8
        with:
          version: "0.9.17"
          enable-cache: true
      - run: uv sync --frozen
      - run: uv run ruff check .
      - run: uv run mypy .
      - run: uv run pytest

  frontend:
    name: Frontend
    needs:
      - validate-tag
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-node@v6
        with:
          node-version: "24"
          cache: npm
      - run: npm ci
      - run: npm test
      - run: npm run typecheck
      - run: npm run build
      - run: git diff --exit-code -- static/dist/liff.js

  image:
    name: Publish image
    needs:
      - validate-tag
      - python
      - frontend
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    outputs:
      digest: ${{ steps.build.outputs.digest }}
    steps:
      - uses: actions/checkout@v6
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - uses: docker/setup-qemu-action@v4
      - uses: docker/setup-buildx-action@v4
      - id: meta
        uses: docker/metadata-action@v6
        with:
          images: ghcr.io/${{ github.repository }}
          flavor: latest=false
          tags: |
            type=semver,pattern={{version}}
            type=semver,pattern={{major}}.{{minor}},enable=${{ !contains(github.ref_name, '-') }}
            type=semver,pattern={{major}},enable=${{ !contains(github.ref_name, '-') }}
            type=sha,format=long
            type=raw,value=latest,enable=${{ !contains(github.ref_name, '-') }}
      - id: build
        uses: docker/build-push-action@v7
        env:
          DOCKER_BUILD_RECORD_UPLOAD: "false"
        with:
          context: .
          platforms: linux/amd64,linux/arm64
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
          cache-from: type=gha,scope=release
          cache-to: type=gha,mode=max,scope=release
      - name: Record immutable image
        run: |
          echo "### Container image" >> "$GITHUB_STEP_SUMMARY"
          echo "\`ghcr.io/${{ github.repository }}@${{ steps.build.outputs.digest }}\`" >> "$GITHUB_STEP_SUMMARY"

  github-release:
    name: Create GitHub Release
    needs:
      - image
    runs-on: ubuntu-latest
    permissions:
      contents: write
    env:
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      TAG: ${{ github.ref_name }}
      IMAGE: ghcr.io/${{ github.repository }}
      DIGEST: ${{ needs.image.outputs.digest }}
    steps:
      - name: Create release
        shell: bash
        run: |
          release_notes="Container image: ${IMAGE}@${DIGEST}"
          release_args=(
            release create "$TAG"
            --verify-tag
            --generate-notes
            --notes "$release_notes"
          )
          if [[ "$TAG" == *-* ]]; then
            release_args+=(--prerelease --latest=false)
          fi
          gh "${release_args[@]}"
```

- [ ] **Step 4: Run all workflow contract tests**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py -q
```

Expected: all workflow contract tests pass.

- [ ] **Step 5: Commit the release workflow**

```bash
git add .github/workflows/release.yml tests/core/test_github_workflows.py
git commit -m "ci: publish tagged container releases"
```

### Task 3: Operator documentation and release verification

**Files:**
- Modify: `tests/core/test_packaging.py`
- Modify: `docs/operations/deployment.md`

**Interfaces:**
- Consumes: the release workflow’s `vMAJOR.MINOR.PATCH` tag interface and GHCR digest output.
- Produces: an operator procedure for initiating, locating, and deploying a release.

- [ ] **Step 1: Add a failing deployment-guide contract**

Append to `test_operations_guide_covers_required_runbook_sections` in
`tests/core/test_packaging.py`:

```python
    assert "## CI and release automation" in guide
    assert "git push origin v1.2.3" in guide
    assert "ghcr.io/jakechenTW/landlord-line-bot" in guide
    assert "packages: write" in guide
    assert "contents: write" in guide
    assert "protected tag" in guide
    assert "deploy by digest" in guide
```

- [ ] **Step 2: Run the documentation contract to verify it fails**

Run:

```bash
uv run pytest tests/core/test_packaging.py::test_operations_guide_covers_required_runbook_sections -q
```

Expected: FAIL because the deployment guide has no `CI and release automation` section.

- [ ] **Step 3: Document CI, release, and repository setup**

Add `## CI and release automation` before the existing `## Deploy` section in
`docs/operations/deployment.md`. State all of the following explicitly:

- Pull requests and pushes to `main` run Python checks, frontend checks, and a
  non-publishing container build.
- The repository’s Actions settings must permit workflows to request
  `packages: write` and `contents: write`; no custom registry secret is needed.
- Production release authority should be restricted with a protected tag rule
  for `v*`.
- Show `git tag -a v1.2.3 -m "Release v1.2.3"` followed by
  `git push origin v1.2.3`.
- Stable and prerelease GHCR tag behavior matches the design spec.
- The published repository is
  `ghcr.io/jakechenTW/landlord-line-bot`.
- Operators copy the digest from the release workflow summary or GitHub Release
  notes and deploy by digest through `APP_IMAGE`.
- Failed validation or image publication does not create a GitHub Release.

- [ ] **Step 4: Run the complete local release gate**

Run:

```bash
uv run ruff check .
uv run mypy .
uv run pytest
npm test
npm run typecheck
npm run build
git diff --exit-code -- static/dist/liff.js
docker build -t landlord-line-bot:ci-test .
```

Expected: every command exits 0, the frontend bundle remains unchanged, and the
container image builds successfully.

- [ ] **Step 5: Inspect workflow syntax and the final diff**

Run:

```bash
uv run python -c 'from pathlib import Path; import yaml; [yaml.safe_load(path.read_text()) for path in Path(".github/workflows").glob("*.yml")]'
git diff --check
git status --short
```

Expected: YAML parsing and diff checks exit 0; status lists only the intended
workflow, test, documentation, spec, and plan changes.

- [ ] **Step 6: Commit the operator documentation**

```bash
git add docs/operations/deployment.md tests/core/test_packaging.py
git commit -m "docs: document tagged release operations"
```
