# Semantic Release Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically turn qualifying Conventional Commits on `main` into stable GHCR images, `vMAJOR.MINOR.PATCH` tags, and GitHub Releases while preserving an exact-tag recovery path.

**Architecture:** Extend the existing CI workflow with a least-privilege semantic-release job after all quality and container checks. semantic-release owns version calculation, tags, and GitHub Release notes; an `@semantic-release/exec` publisher invokes one tested Node script that owns stable multi-platform GHCR tagging. Convert the former tag-triggered workflow into a manually dispatched, exact-tag recovery workflow that calls the same publisher.

**Tech Stack:** GitHub Actions, Node.js 24, npm, semantic-release, Conventional Commits, Vitest, Python 3.13, pytest, PyYAML, Docker Buildx, QEMU, GHCR, GitHub CLI.

## Global Constraints

- Only `main` is a release branch; prerelease branches and distribution channels are out of scope.
- `fix` produces patch, `feat` produces minor, and `BREAKING CHANGE` or a breaking `!` marker produces major.
- `docs`, `test`, `ci`, `build`, and `chore` do not release by default.
- Tags use `v${version}` and the existing `v0.1.0` tag is the initial release boundary.
- Stable images publish exact, major/minor, major, full-SHA, and `latest` tags for `linux/amd64` and `linux/arm64`.
- Git tags and GitHub Releases are the sole version history.
- Do not publish npm or Python packages, update `pyproject.toml`, create `CHANGELOG.md`, or push release commits.
- Normal publication uses only the repository-provided `GITHUB_TOKEN`.
- Read-only CI retains `contents: read`; only the automatic release job receives `contents: write` and `packages: write`.
- GitHub issue and pull-request release comments stay disabled.
- The canonical image is `ghcr.io/jakechentw/landlord-line-bot`.
- The recovery workflow accepts only an existing exact stable tag whose commit is on `main`.

---

## File structure

- `scripts/publish_container.mjs`: validate release inputs, calculate stable image tags, invoke Buildx, and report the immutable digest.
- `scripts/publish_container.test.mjs`: exercise publisher behavior without contacting Docker or GHCR.
- `release.config.cjs`: declare the sole release branch, tag format, Conventional Commit plugins, container publisher, and GitHub publisher.
- `package.json` / `package-lock.json`: lock semantic-release, the exec plugin, and the Conventional Commits preset as development tooling.
- `tests/core/test_release_config.py`: machine-readable contract tests for semantic-release configuration and dependency scope.
- `.github/workflows/_quality.yml`: accept an optional source ref so recovery validates the tagged source.
- `.github/workflows/ci.yml`: run automatic semantic release after successful `main` validation.
- `.github/workflows/release.yml`: provide exact-tag manual recovery only.
- `tests/core/test_github_workflows.py`: verify workflow triggers, permissions, source refs, dependencies, and publication ordering.
- `tests/core/test_packaging.py`: verify the operator guide describes automatic release and recovery contracts.
- `docs/operations/deployment.md`: replace manual normal-release instructions with the automatic policy and recovery runbook.

### Task 1: Tested container publisher

**Files:**
- Create: `scripts/publish_container.test.mjs`
- Create: `scripts/publish_container.mjs`

**Interfaces:**
- Produces: `releaseTags(version: string, gitHead: string, image?: string) -> string[]`.
- Produces: `buildArguments(version: string, gitHead: string, metadataFile: string, image?: string) -> string[]`.
- Produces: `publishContainer(options: {version: string, gitHead: string, image?: string, run?: Function, temporaryRoot?: string, summaryPath?: string, outputPath?: string}) -> string`.
- Consumes: `IMAGE`, `GITHUB_STEP_SUMMARY`, and `GITHUB_OUTPUT` when invoked as a CLI.
- CLI: `node scripts/publish_container.mjs VERSION FULL_GIT_SHA`.

- [ ] **Step 1: Write failing publisher tests**

Create `scripts/publish_container.test.mjs`:

```javascript
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { describe, expect, it, vi } from "vitest";

import {
  buildArguments,
  publishContainer,
  releaseTags,
} from "./publish_container.mjs";

const IMAGE = "ghcr.io/jakechentw/landlord-line-bot";
const SHA = "a".repeat(40);

describe("releaseTags", () => {
  it("returns stable, moving, full-SHA, and latest tags", () => {
    expect(releaseTags("1.2.3", SHA)).toEqual([
      `${IMAGE}:1.2.3`,
      `${IMAGE}:1.2`,
      `${IMAGE}:1`,
      `${IMAGE}:sha-${SHA}`,
      `${IMAGE}:latest`,
    ]);
  });

  it.each(["1.2", "01.2.3", "1.2.3-rc.1", "v1.2.3"])(
    "rejects non-stable version %s",
    (version) => {
      expect(() => releaseTags(version, SHA)).toThrow("stable semantic version");
    },
  );

  it.each(["abc", "A".repeat(40), "a".repeat(39), "a".repeat(41)])(
    "rejects malformed full commit %s",
    (gitHead) => {
      expect(() => releaseTags("1.2.3", gitHead)).toThrow("40-character lowercase Git SHA");
    },
  );
});

describe("buildArguments", () => {
  it("builds and pushes one multi-platform image with every release tag", () => {
    expect(buildArguments("1.2.3", SHA, "/tmp/metadata.json")).toEqual([
      "buildx",
      "build",
      "--platform",
      "linux/amd64,linux/arm64",
      "--push",
      "--metadata-file",
      "/tmp/metadata.json",
      "--label",
      "org.opencontainers.image.version=1.2.3",
      "--label",
      `org.opencontainers.image.revision=${SHA}`,
      "--tag",
      `${IMAGE}:1.2.3`,
      "--tag",
      `${IMAGE}:1.2`,
      "--tag",
      `${IMAGE}:1`,
      "--tag",
      `${IMAGE}:sha-${SHA}`,
      "--tag",
      `${IMAGE}:latest`,
      ".",
    ]);
  });
});

describe("publishContainer", () => {
  it("reports the immutable digest without contacting a registry", () => {
    const root = mkdtempSync(join(tmpdir(), "publisher-test-"));
    const summaryPath = join(root, "summary.md");
    const outputPath = join(root, "output.txt");
    const run = vi.fn((_command, args) => {
      const metadataPath = args[args.indexOf("--metadata-file") + 1];
      writeFileSync(
        metadataPath,
        JSON.stringify({ "containerimage.digest": `sha256:${"b".repeat(64)}` }),
      );
      return { status: 0 };
    });

    const digest = publishContainer({
      version: "1.2.3",
      gitHead: SHA,
      run,
      temporaryRoot: root,
      summaryPath,
      outputPath,
    });

    expect(run).toHaveBeenCalledOnce();
    expect(run.mock.calls[0][0]).toBe("docker");
    expect(digest).toBe(`sha256:${"b".repeat(64)}`);
    expect(readFileSync(summaryPath, "utf8")).toContain(`${IMAGE}@${digest}`);
    expect(readFileSync(outputPath, "utf8")).toBe(`digest=${digest}\n`);
  });

  it("fails when Docker fails", () => {
    const root = mkdtempSync(join(tmpdir(), "publisher-test-"));
    expect(() =>
      publishContainer({
        version: "1.2.3",
        gitHead: SHA,
        run: () => ({ status: 1 }),
        temporaryRoot: root,
      }),
    ).toThrow("Docker image publication failed");
  });
});
```

- [ ] **Step 2: Run the publisher tests and verify the RED state**

Run:

```bash
npm test -- scripts/publish_container.test.mjs
```

Expected: FAIL because `scripts/publish_container.mjs` does not exist.

- [ ] **Step 3: Implement the minimal publisher**

Create `scripts/publish_container.mjs`:

```javascript
import { appendFileSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { spawnSync } from "node:child_process";

const DEFAULT_IMAGE = "ghcr.io/jakechentw/landlord-line-bot";
const VERSION_PATTERN = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;
const SHA_PATTERN = /^[0-9a-f]{40}$/;
const DIGEST_PATTERN = /^sha256:[0-9a-f]{64}$/;

function validated(version, gitHead) {
  const match = VERSION_PATTERN.exec(version);
  if (!match) {
    throw new Error(`Expected a stable semantic version, received: ${version}`);
  }
  if (!SHA_PATTERN.test(gitHead)) {
    throw new Error(`Expected a 40-character lowercase Git SHA, received: ${gitHead}`);
  }
  return { major: match[1], minor: match[2] };
}

export function releaseTags(version, gitHead, image = DEFAULT_IMAGE) {
  const { major, minor } = validated(version, gitHead);
  return [
    `${image}:${version}`,
    `${image}:${major}.${minor}`,
    `${image}:${major}`,
    `${image}:sha-${gitHead}`,
    `${image}:latest`,
  ];
}

export function buildArguments(version, gitHead, metadataFile, image = DEFAULT_IMAGE) {
  const tags = releaseTags(version, gitHead, image);
  return [
    "buildx",
    "build",
    "--platform",
    "linux/amd64,linux/arm64",
    "--push",
    "--metadata-file",
    metadataFile,
    "--label",
    `org.opencontainers.image.version=${version}`,
    "--label",
    `org.opencontainers.image.revision=${gitHead}`,
    ...tags.flatMap((tag) => ["--tag", tag]),
    ".",
  ];
}

export function publishContainer({
  version,
  gitHead,
  image = DEFAULT_IMAGE,
  run = spawnSync,
  temporaryRoot = tmpdir(),
  summaryPath = process.env.GITHUB_STEP_SUMMARY,
  outputPath = process.env.GITHUB_OUTPUT,
}) {
  const directory = mkdtempSync(join(temporaryRoot, "landlord-release-"));
  const metadataFile = join(directory, "metadata.json");
  try {
    const result = run(
      "docker",
      buildArguments(version, gitHead, metadataFile, image),
      { stdio: "inherit" },
    );
    if (result.status !== 0) {
      throw new Error("Docker image publication failed");
    }
    const metadata = JSON.parse(readFileSync(metadataFile, "utf8"));
    const digest = metadata["containerimage.digest"];
    if (!DIGEST_PATTERN.test(digest)) {
      throw new Error("Docker did not return a valid immutable image digest");
    }
    if (summaryPath) {
      appendFileSync(summaryPath, `### Container image\n\n\`${image}@${digest}\`\n`);
    }
    if (outputPath) {
      appendFileSync(outputPath, `digest=${digest}\n`);
    }
    return digest;
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

const invokedPath = process.argv[1] ? pathToFileURL(process.argv[1]).href : "";
if (import.meta.url === invokedPath) {
  try {
    publishContainer({
      version: process.argv[2] ?? "",
      gitHead: process.argv[3] ?? "",
      image: process.env.IMAGE ?? DEFAULT_IMAGE,
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}
```

- [ ] **Step 4: Run targeted and full frontend verification**

Run:

```bash
npm test -- scripts/publish_container.test.mjs
npm test
npm run typecheck
npm run build
```

Expected: all commands PASS; no Docker or registry call occurs during tests.

- [ ] **Step 5: Commit the publisher**

```bash
git add scripts/publish_container.mjs scripts/publish_container.test.mjs
git commit -m "feat: add semantic release container publisher"
```

### Task 2: semantic-release configuration and locked dependencies

**Files:**
- Create: `tests/core/test_release_config.py`
- Create: `release.config.cjs`
- Modify: `package.json`
- Modify: `package-lock.json`

**Interfaces:**
- Consumes: `node scripts/publish_container.mjs ${nextRelease.version} ${nextRelease.gitHead}`.
- Produces: semantic-release configuration for `main`, `v${version}`, Conventional Commits, GHCR publication, and GitHub Releases.
- Produces: npm script `release` executing the locally installed semantic-release binary.

- [ ] **Step 1: Write failing semantic-release contract tests**

Create `tests/core/test_release_config.py`:

```python
import json
from pathlib import Path
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_release_config() -> dict[str, object]:
    result = subprocess.run(
        [
            "node",
            "-e",
            "console.log(JSON.stringify(require('./release.config.cjs')))",
        ],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def test_release_configuration_is_stable_main_only():
    config = load_release_config()

    assert config["branches"] == ["main"]
    assert config["tagFormat"] == "v${version}"


def test_release_plugins_analyze_publish_container_then_create_github_release():
    plugins = load_release_config()["plugins"]

    assert plugins[0] == [
        "@semantic-release/commit-analyzer",
        {"preset": "conventionalcommits"},
    ]
    assert plugins[1] == [
        "@semantic-release/release-notes-generator",
        {"preset": "conventionalcommits"},
    ]
    assert plugins[2] == [
        "@semantic-release/exec",
        {
            "publishCmd": (
                "node scripts/publish_container.mjs "
                "${nextRelease.version} ${nextRelease.gitHead}"
            )
        },
    ]
    assert plugins[3] == [
        "@semantic-release/github",
        {
            "successComment": False,
            "failComment": False,
            "failTitle": False,
            "releasedLabels": False,
        },
    ]
    assert all("@semantic-release/npm" not in str(plugin) for plugin in plugins)
    assert all("@semantic-release/git" not in str(plugin) for plugin in plugins)
    assert all("@semantic-release/changelog" not in str(plugin) for plugin in plugins)


def test_release_tooling_is_local_and_does_not_define_a_package_version():
    package = json.loads((PROJECT_ROOT / "package.json").read_text())
    dev_dependencies = package["devDependencies"]

    assert package["private"] is True
    assert "version" not in package
    assert package["scripts"]["release"] == "semantic-release"
    assert "semantic-release" in dev_dependencies
    assert "@semantic-release/exec" in dev_dependencies
    assert "conventional-changelog-conventionalcommits" in dev_dependencies
    assert "@semantic-release/npm" not in dev_dependencies
    assert "@semantic-release/git" not in dev_dependencies
    assert "@semantic-release/changelog" not in dev_dependencies
```

- [ ] **Step 2: Run the configuration tests and verify the RED state**

Run:

```bash
uv run pytest tests/core/test_release_config.py -q
```

Expected: FAIL because `release.config.cjs` and the release dependencies do not exist.

- [ ] **Step 3: Install and lock the minimum release tooling**

Run:

```bash
npm install --save-dev semantic-release @semantic-release/exec conventional-changelog-conventionalcommits
```

Then add this script to `package.json`:

```json
"release": "semantic-release"
```

Do not add direct dependencies on `@semantic-release/commit-analyzer`,
`@semantic-release/release-notes-generator`, or `@semantic-release/github`;
semantic-release supplies its compatible official plugins. Do not add npm,
Git, or changelog publication plugins.

- [ ] **Step 4: Add the explicit semantic-release configuration**

Create `release.config.cjs`:

```javascript
module.exports = {
  branches: ["main"],
  tagFormat: "v${version}",
  plugins: [
    [
      "@semantic-release/commit-analyzer",
      { preset: "conventionalcommits" },
    ],
    [
      "@semantic-release/release-notes-generator",
      { preset: "conventionalcommits" },
    ],
    [
      "@semantic-release/exec",
      {
        publishCmd:
          "node scripts/publish_container.mjs ${nextRelease.version} ${nextRelease.gitHead}",
      },
    ],
    [
      "@semantic-release/github",
      {
        successComment: false,
        failComment: false,
        failTitle: false,
        releasedLabels: false,
      },
    ],
  ],
};
```

- [ ] **Step 5: Run release configuration and dependency verification**

Run:

```bash
uv run pytest tests/core/test_release_config.py -q
npm test
npm run typecheck
npm run build
npm ls semantic-release @semantic-release/exec conventional-changelog-conventionalcommits
```

Expected: tests and builds PASS; `npm ls` resolves all three packages from the
lockfile without invalid or unmet dependencies.

- [ ] **Step 6: Commit semantic-release configuration**

```bash
git add package.json package-lock.json release.config.cjs tests/core/test_release_config.py
git commit -m "ci: configure semantic release"
```

### Task 3: Automatic release and exact-tag recovery workflows

**Files:**
- Modify: `tests/core/test_github_workflows.py`
- Modify: `.github/workflows/_quality.yml`
- Modify: `.github/workflows/ci.yml`
- Modify: `.github/workflows/release.yml`

**Interfaces:**
- Produces: optional reusable-workflow input `ref: string`.
- Consumes: `npm run release` from Task 2.
- Consumes: `node scripts/publish_container.mjs VERSION FULL_GIT_SHA` from Task 1.
- Recovery input: required `tag` string matching `vMAJOR.MINOR.PATCH`.
- Recovery validate outputs: `version` and `commit`.
- Recovery image output: `digest`.

- [ ] **Step 1: Replace old release contract assertions with failing automatic-release tests**

In `tests/core/test_github_workflows.py`, retain the current helpers and CI
quality assertions, then replace the existing tag-release tests with:

```python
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
    actions = {
        step["uses"]
        for step in release["steps"]
        if "uses" in step
    }

    assert {
        "docker/login-action@v4",
        "docker/setup-qemu-action@v4",
        "docker/setup-buildx-action@v4",
    }.issubset(actions)
    login = next(
        step for step in release["steps"]
        if step.get("uses") == "docker/login-action@v4"
    )
    assert login["with"]["registry"] == "ghcr.io"
    assert login["with"]["password"] == "${{ secrets.GITHUB_TOKEN }}"
```

- [ ] **Step 2: Add failing exact-tag recovery workflow tests**

Append:

```python
def test_recovery_is_manual_stable_tag_only_and_read_only_by_default():
    workflow = load_workflow("release.yml")

    assert set(workflow["on"]) == {"workflow_dispatch"}
    tag_input = workflow["on"]["workflow_dispatch"]["inputs"]["tag"]
    assert tag_input["required"] == "true"
    assert tag_input["type"] == "string"
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] == "false"

    validate_commands = job_commands(workflow["jobs"]["validate"])
    assert "vMAJOR.MINOR.PATCH" in validate_commands
    assert "git merge-base --is-ancestor" in validate_commands
    assert "origin/main" in validate_commands
    assert "gh release view" in validate_commands


def test_recovery_validates_tagged_source_before_publishing():
    workflow = load_workflow("release.yml")
    jobs = workflow["jobs"]

    assert jobs["quality"]["needs"] == ["validate"]
    assert jobs["quality"]["uses"] == "./.github/workflows/_quality.yml"
    assert jobs["quality"]["with"]["ref"] == "${{ inputs.tag }}"
    assert jobs["image"]["needs"] == ["validate", "quality"]
    assert jobs["image"]["permissions"] == {
        "contents": "read",
        "packages": "write",
    }
    assert jobs["github-release"]["needs"] == ["validate", "image"]
    assert jobs["github-release"]["permissions"] == {"contents": "write"}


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
    assert "needs.image.outputs.digest" in str(jobs["github-release"])
    assert jobs["github-release"]["env"]["GH_REPO"] == "${{ github.repository }}"
```

Update `test_release_actions_use_stable_major_versions` to check both automatic
and recovery actions:

```python
def test_release_actions_use_stable_major_versions():
    workflows = (load_workflow("ci.yml"), load_workflow("release.yml"))
    actions = set().union(*(used_actions(workflow) for workflow in workflows))

    assert actions
    assert all(re.fullmatch(r"[^@]+@v[1-9][0-9]*", action) for action in actions)
```

- [ ] **Step 3: Run workflow tests and verify the RED state**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py -q
```

Expected: FAIL because CI has no semantic-release job, quality has no `ref`
input, and recovery is still tag-triggered.

- [ ] **Step 4: Add optional tagged-source checkout to the reusable quality workflow**

Change `.github/workflows/_quality.yml` to declare:

```yaml
on:
  workflow_call:
    inputs:
      ref:
        required: false
        type: string
```

For both `actions/checkout@v6` steps add:

```yaml
with:
  ref: ${{ inputs.ref || github.sha }}
```

Keep all existing quality commands and permissions unchanged.

- [ ] **Step 5: Add the gated semantic-release job to CI**

In `.github/workflows/ci.yml`, change:

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
```

Append:

```yaml
  release:
    name: Release
    needs:
      - quality
      - container
    if: ${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}
    runs-on: ubuntu-latest
    permissions:
      contents: write
      packages: write
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - uses: actions/setup-node@v6
        with:
          node-version: "24"
          cache: npm
      - run: npm ci
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - uses: docker/setup-qemu-action@v4
      - uses: docker/setup-buildx-action@v4
      - name: Semantic release
        run: npm run release
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          IMAGE: ghcr.io/jakechentw/landlord-line-bot
```

- [ ] **Step 6: Convert the release workflow to manual exact-tag recovery**

Replace `.github/workflows/release.yml` with:

```yaml
name: Release recovery

on:
  workflow_dispatch:
    inputs:
      tag:
        description: Existing stable release tag to recover
        required: true
        type: string

permissions:
  contents: read

env:
  IMAGE: ghcr.io/jakechentw/landlord-line-bot

concurrency:
  group: release-recovery-${{ inputs.tag }}
  cancel-in-progress: false

jobs:
  validate:
    name: Validate recovery tag
    runs-on: ubuntu-latest
    outputs:
      version: ${{ steps.tag.outputs.version }}
      commit: ${{ steps.tag.outputs.commit }}
    env:
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GH_REPO: ${{ github.repository }}
      TAG: ${{ inputs.tag }}
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
      - id: tag
        name: Require an unreleased stable tag on main
        shell: bash
        run: |
          semver_pattern='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'
          if [[ ! "$TAG" =~ $semver_pattern ]]; then
            echo "::error::Recovery tag must be vMAJOR.MINOR.PATCH"
            exit 1
          fi
          git fetch --force origin main "refs/tags/${TAG}:refs/tags/${TAG}"
          commit="$(git rev-list -n 1 "$TAG")"
          if [[ ! "$commit" =~ ^[0-9a-f]{40}$ ]]; then
            echo "::error::Recovery tag does not resolve to a full commit"
            exit 1
          fi
          if ! git merge-base --is-ancestor "$commit" origin/main; then
            echo "::error::Recovery tag must point to a commit on main"
            exit 1
          fi
          if gh release view "$TAG" >/dev/null 2>&1; then
            echo "::error::GitHub Release already exists for recovery tag"
            exit 1
          fi
          echo "version=${TAG#v}" >> "$GITHUB_OUTPUT"
          echo "commit=${commit}" >> "$GITHUB_OUTPUT"

  quality:
    name: Quality
    needs:
      - validate
    uses: ./.github/workflows/_quality.yml
    with:
      ref: ${{ inputs.tag }}

  image:
    name: Publish image
    needs:
      - validate
      - quality
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    outputs:
      digest: ${{ steps.publish.outputs.digest }}
    steps:
      - uses: actions/checkout@v6
        with:
          ref: ${{ inputs.tag }}
      - uses: actions/setup-node@v6
        with:
          node-version: "24"
          cache: npm
      - run: npm ci
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - uses: docker/setup-qemu-action@v4
      - uses: docker/setup-buildx-action@v4
      - id: publish
        name: Publish tagged container
        run: >-
          node scripts/publish_container.mjs
          "${{ needs.validate.outputs.version }}"
          "${{ needs.validate.outputs.commit }}"

  github-release:
    name: Create GitHub Release
    needs:
      - validate
      - image
    runs-on: ubuntu-latest
    permissions:
      contents: write
    env:
      GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      GH_REPO: ${{ github.repository }}
      TAG: ${{ inputs.tag }}
      DIGEST: ${{ needs.image.outputs.digest }}
    steps:
      - name: Create release
        shell: bash
        run: |
          gh release create "$TAG" \
            --verify-tag \
            --generate-notes \
            --notes "Container image: ${IMAGE}@${DIGEST}"
```

- [ ] **Step 7: Run workflow and packaging verification**

Run:

```bash
uv run pytest tests/core/test_github_workflows.py tests/core/test_packaging.py -q
```

Expected: all tests PASS.

- [ ] **Step 8: Commit workflow automation**

```bash
git add .github/workflows/_quality.yml .github/workflows/ci.yml .github/workflows/release.yml tests/core/test_github_workflows.py
git commit -m "ci: automate stable releases from main"
```

### Task 4: Operator documentation and full verification

**Files:**
- Modify: `tests/core/test_packaging.py`
- Modify: `docs/operations/deployment.md`

**Interfaces:**
- Documents: release-bearing commit types, non-release behavior, authoritative version history, immutable digest lookup, and exact-tag recovery.

- [ ] **Step 1: Write a failing runbook contract test**

Append to `tests/core/test_packaging.py`:

```python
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
    assert "git tag -a" not in guide
    assert "v1.2.3-rc.1" not in guide
```

- [ ] **Step 2: Run the runbook test and verify the RED state**

Run:

```bash
uv run pytest tests/core/test_packaging.py::test_operations_guide_documents_automatic_release_and_recovery -q
```

Expected: FAIL because the guide still instructs operators to create tags
manually and documents prereleases.

- [ ] **Step 3: Replace the release section in the deployment guide**

Replace the normal release instructions under `## CI and release automation`
with prose that states:

```markdown
Every pull request and every push to `main` runs the Python checks, frontend
checks, and a non-publishing container build. A successful push to `main` then
runs semantic-release. The built-in `GITHUB_TOKEN` requires `contents: write`
and `packages: write`; no custom registry token or personal access token is
used.

semantic-release compares commits with the latest `vMAJOR.MINOR.PATCH` tag.
`fix` creates a patch release, `feat` creates a minor release, and a
`BREAKING CHANGE` footer or breaking `!` marker creates a major release.
Documentation, test, CI, build, and chore-only changes do not create a release.

A release publishes the `linux/amd64` and `linux/arm64` image to
`ghcr.io/jakechentw/landlord-line-bot` with exact version, major/minor, major,
full-SHA, and `latest` tags, then creates the matching GitHub Release with
generated notes. Git tags and GitHub Releases are the authoritative version
history; `pyproject.toml` is not updated by release automation.

Copy the immutable image digest from the release workflow summary and set
`APP_IMAGE` to
`ghcr.io/jakechentw/landlord-line-bot@sha256:...` when deploying.

If semantic-release created a stable tag but image or GitHub Release
publication failed, open Actions, select **Release recovery**, choose **Run
workflow**, select `main` as the workflow branch, and enter the exact existing
`vMAJOR.MINOR.PATCH` tag. Recovery accepts only a tag whose commit is on `main`
and creates the missing GitHub Release after image publication succeeds. For
the newest stable tag, recovery republishes the same complete image tag set. A
superseded recovery repairs only its immutable exact-version and full-SHA tags;
it does not update the major/minor, major, or `latest` aliases. Do not create,
move, or replace a release tag manually.
```

Keep the existing GHCR access-model and deployment instructions after this
replacement.

- [ ] **Step 4: Run the complete project verification suite**

Run:

```bash
uv run ruff check .
uv run mypy apps
uv run pytest
npm test
npm run typecheck
npm run build
git diff --exit-code -- static/dist/liff.js
docker build .
git diff --check
```

Expected: every command PASS, the checked-in frontend bundle is unchanged, the
production image builds, and no whitespace errors are reported.

- [ ] **Step 5: Review the release diff for forbidden artifacts**

Run:

```bash
git diff -- pyproject.toml CHANGELOG.md package.json release.config.cjs .github/workflows scripts docs/operations/deployment.md
git status --short
```

Expected:

- `pyproject.toml` and `CHANGELOG.md` are unchanged.
- `package.json` remains private and has no `version`.
- No npm, Git, or changelog publishing plugin appears.
- Only the planned semantic-release, publisher, workflow, test, lockfile, and
  documentation changes remain.

- [ ] **Step 6: Commit operator documentation**

```bash
git add docs/operations/deployment.md tests/core/test_packaging.py
git commit -m "docs: document automatic release operations"
```

- [ ] **Step 7: Confirm the final commit range and clean worktree**

Run:

```bash
git log --oneline v0.1.0..HEAD
git status --short
```

Expected: the semantic-release implementation commits are present and the
worktree is clean.
