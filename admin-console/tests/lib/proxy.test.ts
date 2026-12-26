import { NextRequest } from "next/server";
import { expect, test, vi } from "vitest";
import { proxy } from "@/proxy";

const mocks = vi.hoisted(() => ({ origin: "https://console.example.test" }));
vi.mock("@/lib/config", () => ({
  readConfig: () => ({ ADMIN_CONSOLE_ORIGIN: mocks.origin }),
}));

test("proxy sends HSTS for an HTTPS console origin", async () => {
  mocks.origin = "https://console.example.test";

  const response = await proxy(new NextRequest("https://console.example.test/api/health"));

  expect(response.headers.get("Strict-Transport-Security")).toBe("max-age=31536000");
});

test("proxy omits HSTS for a local HTTP console origin", async () => {
  mocks.origin = "http://localhost:3100";

  const response = await proxy(new NextRequest("http://localhost:3100/api/health"));

  expect(response.headers.has("Strict-Transport-Security")).toBe(false);
});

vi.mock("iron-session", () => ({
  nextProxyCookies: vi.fn(),
  getIronSession: async () => ({
    adminKey: "fake",
    identity: {},
    issuedAt: Date.now(),
    lastSeen: Date.now(),
    save: vi.fn(),
  }),
}));
vi.mock("@/lib/identity", () => ({
  fetchIdentity: async () => ({ name: "李 🚀", organization: { name: "東京" } }),
}));
test("proxy forwards Unicode identity names as valid JSON headers", async () => {
  const response = await proxy(new NextRequest("https://console.example.test/overview"));
  expect(response.status).toBe(200);
  expect(JSON.parse(response.headers.get("x-middleware-request-x-console-identity")!)).toEqual({
    name: "李 🚀",
    organization: { name: "東京" },
  });
});
