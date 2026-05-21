import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, collectTokenHeader, saveCollectToken } from "./client";
import { downloadServerCollectionZip } from "@/collect/localPackage";

describe("api client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    window.history.replaceState({}, "", "/");
  });

  it("keeps JSON content-type when adding an explicit collect token header", async () => {
    vi.stubGlobal("localStorage", storageMock());
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    saveCollectToken("session_1", "token_1");

    await api("/api/collect/questionnaire/responses", {
      method: "POST",
      headers: collectTokenHeader("session_1"),
      body: JSON.stringify({ user_id: "user_1", session_id: "session_1", answers: {} }),
    });

    const headers = fetchMock.mock.calls[0][1]?.headers as Headers;
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("X-Collect-Token")).toBe("token_1");
  });

  it("does not set JSON content-type for FormData uploads", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const body = new FormData();
    body.append("video_file", new Blob(["video"], { type: "video/webm" }), "gesture.webm");

    await api("/api/collect/upload", {
      method: "POST",
      body,
    });

    const headers = fetchMock.mock.calls[0][1]?.headers as Headers;
    expect(headers.has("Content-Type")).toBe(false);
  });

  it("keeps collect tokens in memory when localStorage is unavailable", () => {
    vi.stubGlobal("localStorage", {});

    saveCollectToken("session_memory", "token_memory");

    expect(collectTokenHeader("session_memory")["X-Collect-Token"]).toBe("token_memory");
  });

  it("returns collect token headers for cross-evaluation routes", () => {
    vi.stubGlobal("localStorage", storageMock());
    saveCollectToken("session_1", "token_1");
    window.history.pushState({}, "", "/collect/cross-evaluation/session_1/cross_1");

    expect(collectTokenHeader()).toEqual({ "X-Collect-Token": "token_1" });
  });

  it("downloads server collection zip with collect token", async () => {
    vi.stubGlobal("localStorage", storageMock());
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(new Blob(["zip"], { type: "application/zip" }), {
        status: 200,
        headers: { "Content-Type": "application/zip" },
      }),
    );
    saveCollectToken("session_zip", "token_zip");

    const blob = await downloadServerCollectionZip("session_zip");

    expect(blob.type).toBe("application/zip");
    expect(fetchMock).toHaveBeenCalledWith("/api/collect/sessions/session_zip/package.zip", {
      headers: { "X-Collect-Token": "token_zip" },
      credentials: "same-origin",
    });
  });

  it("uses FastAPI detail text for failed responses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "No active questionnaire template" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(api("/api/admin/questionnaire")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      message: "No active questionnaire template",
    } satisfies Partial<ApiError>);
  });

  it("redirects authenticated admin pages to login after 401 API responses", async () => {
    window.history.replaceState({}, "", "/admin/dashboard");
    const assign = vi.fn();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { pathname: "/admin/dashboard", assign },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Admin authentication required" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(api("/api/admin/dashboard")).rejects.toMatchObject({ status: 401 });

    expect(assign).toHaveBeenCalledWith("/admin/login");
  });
});

function storageMock(): Storage {
  const values = new Map<string, string>();
  return {
    get length() {
      return values.size;
    },
    clear() {
      values.clear();
    },
    getItem(key: string) {
      return values.get(key) || null;
    },
    key(index: number) {
      return Array.from(values.keys())[index] || null;
    },
    removeItem(key: string) {
      values.delete(key);
    },
    setItem(key: string, value: string) {
      values.set(key, value);
    },
  };
}
