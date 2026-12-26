import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { browserApi } from "@/lib/browser-api";
import { AuditLog } from "@/components/audit-log";
import { usePagedResource } from "@/components/use-paged-resource";
vi.mock("@/lib/browser-api", () => ({ browserApi: vi.fn() }));

test("the audit log requests the latest page first", async () => {
  vi.mocked(browserApi).mockResolvedValueOnce({ data: [], next_cursor: null });
  render(<AuditLog platform={false} />);
  await screen.findByText(/No audit results/);
  const query = new URLSearchParams(vi.mocked(browserApi).mock.lastCall![0].split("?")[1]);
  expect(query.get("order")).toBe("desc");
});

test("a slow next page cannot append outdated rows after a refresh", async () => {
  let resolve!: (value: unknown) => void;
  const stale = new Promise<unknown>((done) => {
    resolve = done;
  });
  vi.mocked(browserApi)
    .mockResolvedValueOnce({ data: [1], next_cursor: 1 })
    .mockReturnValueOnce(stale)
    .mockResolvedValueOnce({ data: [3], next_cursor: null });
  const { result } = renderHook(() => usePagedResource<number>("/api/admin/orgs"));
  await waitFor(() => expect(result.current.data).toEqual([1]));
  act(() => {
    void result.current.more();
  });
  expect(result.current.cursor).toBeNull();
  await act(async () => {
    await result.current.refresh();
  });
  await act(async () => {
    resolve({ data: [2], next_cursor: null });
    await stale;
  });
  expect(result.current.data).toEqual([3]);
});
