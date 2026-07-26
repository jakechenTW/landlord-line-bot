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

function immutableReleaseTags(version, gitHead, image = DEFAULT_IMAGE) {
  validated(version, gitHead);
  return [
    `${image}:${version}`,
    `${image}:sha-${gitHead}`,
  ];
}

function buildArgumentsForTags(version, gitHead, metadataFile, tags) {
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

export function buildArguments(version, gitHead, metadataFile, image = DEFAULT_IMAGE) {
  const tags = releaseTags(version, gitHead, image);
  return buildArgumentsForTags(version, gitHead, metadataFile, tags);
}

export function publishContainer({
  version,
  gitHead,
  image = DEFAULT_IMAGE,
  run = spawnSync,
  temporaryRoot = tmpdir(),
  summaryPath = process.env.GITHUB_STEP_SUMMARY,
  outputPath = process.env.GITHUB_OUTPUT,
  immutableOnly = false,
}) {
  const directory = mkdtempSync(join(temporaryRoot, "landlord-release-"));
  const metadataFile = join(directory, "metadata.json");
  try {
    const tags = immutableOnly
      ? immutableReleaseTags(version, gitHead, image)
      : releaseTags(version, gitHead, image);
    const result = run(
      "docker",
      buildArgumentsForTags(version, gitHead, metadataFile, tags),
      { stdio: "inherit" },
    );
    if (result.status !== 0) {
      throw new Error("Docker image publication failed");
    }
    const metadata = JSON.parse(readFileSync(metadataFile, "utf8"));
    const digest = metadata["containerimage.digest"];
    if (typeof digest !== "string" || !DIGEST_PATTERN.test(digest)) {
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
    const mode = process.argv[4] ?? "";
    if (mode !== "" && mode !== "--immutable-only") {
      throw new Error(`Unknown container publication option: ${mode}`);
    }
    publishContainer({
      version: process.argv[2] ?? "",
      gitHead: process.argv[3] ?? "",
      image: process.env.IMAGE ?? DEFAULT_IMAGE,
      immutableOnly: mode === "--immutable-only",
    });
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}
