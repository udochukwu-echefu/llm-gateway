import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { Settings } from "@/components/settings";
import { ABSOLUTE_MS, DEMO_ABSOLUTE_MS } from "@/lib/session-policy";

vi.mock("@/components/preferences", () => ({
  usePreferences: () => ({ value: { theme: "system", timeDisplay: "local" }, update: vi.fn() }),
}));
vi.mock("@/components/record-time", () => ({
  RecordTime: ({ value }: { value: string }) => <span>{value}</span>,
}));
const resource = vi.hoisted(() => ({ data: { git_commit: "a".repeat(40) } }));
vi.mock("@/components/use-resource", () => ({
  useResource: () => resource,
}));
for (const demo of [false, true]) {
  test(`viewer Settings shows actual ${demo ? "demo" : "ordinary"} session lifetime`, () => {
    const issuedAt = 100000;
    render(
      <Settings
        identity={{
          key_id: "fake",
          name: "Viewer",
          role: "viewer",
          organization: { id: "fake", name: "Northwind Health" },
        }}
        issuedAt={issuedAt}
        lastSeen={issuedAt}
        demo={demo}
      />,
    );
    expect(
      screen.getByText(new Date(issuedAt + (demo ? DEMO_ABSOLUTE_MS : ABSOLUTE_MS)).toISOString()),
    ).toBeTruthy();
  });
}

test("platform Settings shows the deployed commit from the API", () => {
  render(
    <Settings
      identity={{ key_id: "fake", name: "Viewer", role: "viewer", organization: null }}
      issuedAt={100000}
      lastSeen={100000}
      demo
    />,
  );

  expect(screen.getByText("Deployed commit")).toBeTruthy();
  expect(screen.getByText("a".repeat(40))).toBeTruthy();
});

vi.mock("@/components/profile-session", () => ({
  signOutProfile: vi.fn(),
  navigateProfileDocument: vi.fn(),
}));
test("Settings waits for session shutdown before leaving the document", async () => {
  const { signOutProfile, navigateProfileDocument } = await import("@/components/profile-session");
  let resolve!: (value: void) => void;
  const pending = new Promise<void>((done) => {
    resolve = done;
  });
  vi.mocked(signOutProfile).mockReturnValueOnce(pending);
  render(
    <Settings
      identity={{ key_id: "fake", name: "Viewer", role: "viewer", organization: null }}
      issuedAt={1}
      lastSeen={1}
    />,
  );
  fireEvent.click(screen.getByText("Sign out of this session"));
  expect(signOutProfile).toHaveBeenCalledOnce();
  expect(navigateProfileDocument).not.toHaveBeenCalled();
  resolve();
  await waitFor(() => expect(navigateProfileDocument).toHaveBeenCalledWith("/login"));
});
