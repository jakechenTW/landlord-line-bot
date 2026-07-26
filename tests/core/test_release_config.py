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
    assert all(plugin[0] != "@semantic-release/git" for plugin in plugins)
    assert all("@semantic-release/changelog" not in str(plugin) for plugin in plugins)


def test_release_tooling_is_local_and_does_not_define_a_package_version():
    package = json.loads((PROJECT_ROOT / "package.json").read_text())
    lockfile = json.loads((PROJECT_ROOT / "package-lock.json").read_text())
    dev_dependencies = package["devDependencies"]

    assert package["private"] is True
    assert "version" not in package
    assert lockfile["name"] == "landlord-line-bot-mvp"
    assert package["scripts"]["release"] == "semantic-release"
    assert "semantic-release" in dev_dependencies
    assert "@semantic-release/exec" in dev_dependencies
    assert "conventional-changelog-conventionalcommits" in dev_dependencies
    assert "@semantic-release/npm" not in dev_dependencies
    assert "@semantic-release/git" not in dev_dependencies
    assert "@semantic-release/changelog" not in dev_dependencies
