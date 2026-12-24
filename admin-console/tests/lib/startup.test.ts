import { spawnSync } from "node:child_process";
import { expect, test } from "vitest";
import { readConfig } from "@/lib/config";

const valid = {
  ADMIN_API_URL: "http://fake.test",
  ADMIN_CONSOLE_ORIGIN: "https://console.test",
  ADMIN_CONSOLE_SESSION_SECRET: "obviously-fake-startup-test-at-least-32-bytes",
};

test("console configuration rejects invalid secrets, origins and proxy counts", () => {
  expect(() => readConfig(valid)).not.toThrow();
  for (const invalid of [
    { ADMIN_CONSOLE_SESSION_SECRET: undefined },
    { ADMIN_CONSOLE_SESSION_SECRET: "short" },
    { ADMIN_API_URL: "ftp://fake.test" },
    { ADMIN_API_URL: "http://user:password@fake.test" },
    { ADMIN_CONSOLE_ORIGIN: "https://user:fake@console.test" },
    { ADMIN_CONSOLE_TRUSTED_PROXY_HOPS: "-1" },
    { ADMIN_CONSOLE_TRUSTED_PROXY_HOPS: "1.5" },
  ]) {
    expect(() => readConfig({ ...valid, ...invalid })).toThrow("Invalid console configuration");
  }
});

for (const script of ["scripts/start.mjs", "scripts/docker-start.mjs"]) {
  test(`${script} exits before startup without printing the invalid secret`, () => {
    const result = spawnSync(process.execPath, [script], {
      env: { ...valid, NODE_ENV: "production", ADMIN_CONSOLE_SESSION_SECRET: "short" },
      encoding: "utf8",
      timeout: 10000,
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toMatch(/^Invalid console configuration:/);
    expect(result.stdout).not.toContain("Ready");
    expect(result.stderr).not.toContain("short");
  });
}
