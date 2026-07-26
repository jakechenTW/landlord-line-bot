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

  it("publishes only immutable tags for a superseded recovery", () => {
    const root = mkdtempSync(join(tmpdir(), "publisher-test-"));
    const run = vi.fn((_command, args) => {
      const metadataPath = args[args.indexOf("--metadata-file") + 1];
      writeFileSync(
        metadataPath,
        JSON.stringify({ "containerimage.digest": `sha256:${"b".repeat(64)}` }),
      );
      return { status: 0 };
    });

    publishContainer({
      version: "1.2.3",
      gitHead: SHA,
      immutableOnly: true,
      run,
      temporaryRoot: root,
    });

    const tags = run.mock.calls[0][1].flatMap((argument, index, arguments_) =>
      arguments_[index - 1] === "--tag" ? [argument] : [],
    );
    expect(tags).toEqual([
      `${IMAGE}:1.2.3`,
      `${IMAGE}:sha-${SHA}`,
    ]);
  });

  it.each([
    ["missing", {}],
    ["malformed", { "containerimage.digest": "sha256:not-a-digest" }],
    ["non-string", { "containerimage.digest": [`sha256:${"b".repeat(64)}`] }],
  ])("rejects %s immutable digest metadata", (_case, metadata) => {
    const root = mkdtempSync(join(tmpdir(), "publisher-test-"));
    const run = vi.fn((_command, args) => {
      const metadataPath = args[args.indexOf("--metadata-file") + 1];
      writeFileSync(metadataPath, JSON.stringify(metadata));
      return { status: 0 };
    });

    expect(() =>
      publishContainer({
        version: "1.2.3",
        gitHead: SHA,
        run,
        temporaryRoot: root,
      }),
    ).toThrow("Docker did not return a valid immutable image digest");
  });
});
