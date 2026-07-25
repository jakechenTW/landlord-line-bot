# GitHub CI and Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add GitHub Actions CI for pull requests and `main`, plus tag-driven multi-architecture GHCR and GitHub releases.

**Architecture:** Keep read-only CI and privileged release automation in separate entry workflows, with a reusable quality workflow that runs Python and frontend validation in parallel for both callers. Exercise the machine-readable workflows through repository-level YAML contract tests, and allow image publication and GitHub Release creation only through explicit job dependencies.

**Tech Stack:** GitHub Actions, Python 3.13, uv 0.9.17, Django 5.2, pytest, Ruff, mypy, Node.js 24, npm, Vitest, TypeScript, Docker Buildx, QEMU, GHCR, GitHub CLI.

## Global Constraints

- CI runs for pull requests and pushes to `main`.
- Releases run only for pushed tags matching `v*.*.*` and reject tags that are not valid `vMAJOR.MINOR.PATCH` or `vMAJOR.MINOR.PATCH-prerelease`.
- CI uses only `contents: read`; only the image job receives `packages: write`, and only the GitHub Release job receives `contents: write`.
- Python dependency installation uses `uv sync --frozen` with Python 3.13 and uv 0.9.17.
- CI installs Chromium and its hosted-runner system dependencies with
  `uv run playwright install --with-deps chromium` before running pytest.
- Frontend dependency installation uses `npm ci` with Node.js 24.
- Stable releases publish exact, major/minor, major, full-SHA, and `latest` tags.
- Prereleases publish only exact and full-SHA tags and create a prerelease GitHub Release.
- Production images target `linux/amd64` and `linux/arm64`.
- The canonical image repository is `ghcr.io/jakechentw/landlord-line-bot`;
  workflow metadata, summaries, and release notes all consume that lowercase
  value.
- The checkout-free GitHub Release job sets `GH_REPO` to
  `${{ github.repository }}` so GitHub CLI targets the triggering repository.
- No production application secret or custom registry secret is used.
- GitHub and Docker Actions are referenced by current stable major versions:
  `actions/checkout@v6`, `actions/setup-python@v6`,
  `actions/setup-node@v6`, `docker/login-action@v4`,
  `docker/setup-qemu-action@v4`, `docker/setup-buildx-action@v4`,
  `docker/metadata-action@v6`, and `docker/build-push-action@v7`.
- `astral-sh/setup-uv` is pinned to
  `08807647e7069bb48b6ef5acd8ec9567f424441b` (v8.1.0) because the action
  does not publish a movable `v8` major tag.
- Python and frontend validation logic is defined once in `.github/workflows/_quality.yml` and called by both entry workflows.
- Human-facing deployment prose is reviewed directly; automated tests cover machine-readable workflow behavior rather than exact documentation wording.

---

### Task 1: CI workflow contract and implementation

**Files:**
- Create: `tests/core/test_github_workflows.py`
- Create: `.github/workflows/_quality.yml`
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Produces: `load_workflow(name: str) -> dict[str, object]`, a test helper that preserves the literal YAML key `on`.
- Produces: reusable `Python` and `Frontend` quality jobs plus the CI-only `Container` job.

- [ ] **Step 1: Write the failing CI contract tests**

Create `tests/core/test_github_workflows.py` with:

```python
from pathlib import Path
import re

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = PROJECT_ROOT / ".github" / "workflows"
CANONICAL_IMAGE = "ghcr.io/jakechentw/landlord-line-bot"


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


def test_ci_actions_use_stable_major_versions():
    workflows = (load_workflow("_quality.yml"), load_workflow("ci.yml"))
    actions = set().union(*(used_actions(workflow) for workflow in workflows))

    assert actions
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in actions)
```

- [ ] **Step 2: Run the CI contract tests to verify they fail**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py -q
```

Expected: FAIL with `FileNotFoundError` for `.github/workflows/_quality.yml`.

- [ ] **Step 3: Create the reusable quality workflow and read-only CI entry workflow**

Create `.github/workflows/_quality.yml` with:

```yaml
name: Quality

on:
  workflow_call: {}

permissions:
  contents: read

jobs:
  python:
    name: Python
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - uses: astral-sh/setup-uv@08807647e7069bb48b6ef5acd8ec9567f424441b # v8.1.0
        with:
          version: "0.9.17"
          enable-cache: true
      - run: uv sync --frozen
      - run: uv run playwright install --with-deps chromium
      - run: uv run ruff check .
      - run: uv run mypy apps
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
```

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
  quality:
    name: Quality
    uses: ./.github/workflows/_quality.yml

  container:
    name: Container
    needs:
      - quality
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
git add .github/workflows/_quality.yml .github/workflows/ci.yml tests/core/test_github_workflows.py
git commit -m "ci: add pull request quality gates"
```

### Task 2: Release workflow contract and implementation

**Files:**
- Modify: `tests/core/test_github_workflows.py`
- Create: `.github/workflows/release.yml`

**Interfaces:**
- Consumes: `.github/workflows/_quality.yml`, the same Python and frontend validation used by CI.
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

env:
  IMAGE: ghcr.io/jakechentw/landlord-line-bot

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

  quality:
    name: Quality
    needs:
      - validate-tag
    uses: ./.github/workflows/_quality.yml

  image:
    name: Publish image
    needs:
      - validate-tag
      - quality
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
          images: ${{ env.IMAGE }}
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
          echo "\`${IMAGE}@${{ steps.build.outputs.digest }}\`" >> "$GITHUB_STEP_SUMMARY"

  github-release:
    name: Create GitHub Release
    needs:
      - image
    runs-on: ubuntu-latest
    permissions:
      contents: write
    env:
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GH_REPO: ${{ github.repository }}
      TAG: ${{ github.ref_name }}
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
- Modify: `docs/operations/deployment.md`

**Interfaces:**
- Consumes: the release workflow’s `vMAJOR.MINOR.PATCH` tag interface and GHCR digest output.
- Produces: an operator procedure for initiating, locating, and deploying a release.

- [ ] **Step 1: Document CI, release, and repository setup**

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
  `ghcr.io/jakechentw/landlord-line-bot`.
- Operators copy the digest from the release workflow summary or GitHub Release
  notes and deploy by digest through `APP_IMAGE`.
- Clean deployment hosts can pull anonymously when the package is public; if it
  remains private, operators authenticate before pulling with an
  operator-controlled credential limited to `read:packages`.
- Failed validation or image publication does not create a GitHub Release.

- [ ] **Step 2: Run the complete local release gate**

Run:

```bash
uv run ruff check .
uv run mypy apps
uv run pytest
npm test
npm run typecheck
npm run build
git diff --exit-code -- static/dist/liff.js
docker build -t landlord-line-bot:ci-test .
```

Expected: every command exits 0, the frontend bundle remains unchanged, and the
container image builds successfully.

- [ ] **Step 3: Inspect workflow syntax and the final diff**

Run:

```bash
uv run python -c 'from pathlib import Path; import yaml; [yaml.safe_load(path.read_text()) for path in Path(".github/workflows").glob("*.yml")]'
git diff --check
git status --short
```

Expected: YAML parsing and diff checks exit 0; status lists only the intended
workflow, workflow-test, documentation, and plan changes.

- [ ] **Step 4: Commit the operator documentation**

```bash
git add docs/operations/deployment.md
git commit -m "docs: document tagged release operations"
```
