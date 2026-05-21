import { flushPromises, mount } from "@vue/test-utils";
import { pathToFileURL } from "node:url";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CollectSessionPage from "./CollectSessionPage.vue";
import { setLanguage } from "@/i18n";

const routeState = {
  params: { sessionId: "session_1" } as Record<string, string>,
};

const pushMock = vi.fn();

vi.mock("vue-router", () => ({
  useRoute: () => routeState,
  useRouter: () => ({ push: pushMock }),
}));

vi.mock("@/api/client", () => ({
  api: vi.fn(),
  collectTokenHeader: () => ({ "X-Collect-Token": "token_1" }),
}));

vi.mock("@/collect/localPackage", () => ({
  saveLocalCrossEvaluation: vi.fn(),
  saveLocalRecord: vi.fn(),
  saveLocalSession: vi.fn(),
}));

vi.mock("@/collect/sessionLanguage", () => ({
  applySessionLanguage: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    success: vi.fn(),
    warning: vi.fn(),
  },
}));

vi.mock("element-plus/es/components/message-box/index", () => ({
  ElMessageBox: {
    confirm: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const { saveLocalRecord } = await import("@/collect/localPackage");
const { ElMessage } = await import("element-plus/es/components/message/index");
const { ElMessageBox } = await import("element-plus/es/components/message-box/index");
const apiMock = vi.mocked(api);
const saveLocalRecordMock = vi.mocked(saveLocalRecord);
const successMock = vi.mocked(ElMessage.success);
const warningMock = vi.mocked(ElMessage.warning);
const messageBoxConfirmMock = vi.mocked(ElMessageBox.confirm);
const detectForVideoMock = vi.fn(() => ({ landmarks: [[{ x: 0.5, y: 0.5 }, { x: 0.55, y: 0.55 }]] }));
const mediapipeModuleUrl = pathToFileURL(`${process.cwd()}/src/pages/collect/__fixtures__/mockMediapipe.ts`).href;
let rafCallbacks: Array<{ handle: number; callback: FrameRequestCallback }> = [];
let rafHandle = 0;
let cancelledRafHandles = new Set<number>();

describe("CollectSessionPage", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    detectForVideoMock.mockClear();
    detectForVideoMock.mockImplementation(() => ({ landmarks: [[{ x: 0.5, y: 0.5 }, { x: 0.55, y: 0.55 }]] }));
    vi.stubGlobal("__collectSessionDetectForVideo", detectForVideoMock);
    rafCallbacks = [];
    rafHandle = 0;
    cancelledRafHandles = new Set();
    routeState.params = { sessionId: "session_1" };
    apiMock.mockReset();
    vi.stubGlobal("fetch", vi.fn());
    vi.stubGlobal("URL", {
      createObjectURL: vi.fn(() => "blob:recorded"),
      revokeObjectURL: vi.fn(),
    });
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
    FakeMediaRecorder.instances = [];
    Object.defineProperty(HTMLCanvasElement.prototype, "captureStream", {
      configurable: true,
      value: vi.fn(() => fakeStream()),
    });
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      configurable: true,
      value: vi.fn(() => ({
        arc: vi.fn(),
        beginPath: vi.fn(),
        clearRect: vi.fn(),
        drawImage: vi.fn(),
        fill: vi.fn(),
        lineTo: vi.fn(),
        moveTo: vi.fn(),
        restore: vi.fn(),
        save: vi.fn(),
        scale: vi.fn(),
        stroke: vi.fn(),
        translate: vi.fn(),
      })),
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    Object.defineProperty(HTMLMediaElement.prototype, "videoWidth", { configurable: true, value: 640 });
    Object.defineProperty(HTMLMediaElement.prototype, "videoHeight", { configurable: true, value: 480 });
    Object.defineProperty(HTMLMediaElement.prototype, "readyState", { configurable: true, value: 2 });
    let mediaTime = 0;
    Object.defineProperty(HTMLMediaElement.prototype, "currentTime", {
      configurable: true,
      get() {
        mediaTime += 0.033;
        return mediaTime;
      },
    });
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      const handle = ++rafHandle;
      rafCallbacks.push({ handle, callback });
      return handle;
    });
    vi.stubGlobal("cancelAnimationFrame", (handle: number) => {
      cancelledRafHandles.add(handle);
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(fakeStream()) },
    });
    setLanguage("en");
    saveLocalRecordMock.mockResolvedValue(undefined);
    messageBoxConfirmMock.mockResolvedValue("confirm" as never);
  });

  it("clears the recorded state and schedules the next item after submit", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        const itemId = apiMock.mock.calls.filter((call) => call[0] === "/api/collect/sessions/session_1").length === 1 ? "item_1" : "item_2";
        return collectPayload(itemId) as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "session", session_id: "session_1", record_id: "record_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);
    expect(wrapper.text()).toContain("Video recorded. Ready to submit.");
    expect(wrapper.text()).toContain("Confirm Video and Continue");
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(true);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/collect/sessions/session_1");
    expect(wrapper.text()).not.toContain("Video recorded. Ready to submit.");
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);
    expect(wrapper.text()).toContain("Press start when you are ready.");
    expect(wrapper.html()).toContain("/api/collect/media/screenshots/screen_item_2");
    expect(wrapper.find(".recording-cue").exists()).toBe(false);
    expect(wrapper.find(".collect-camera .recording-cue").exists()).toBe(false);
  });

  it("waits for manual start before the 3-second countdown and 4-second recording", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Press start when you are ready.");
    expect(wrapper.find(".recording-cue").exists()).toBe(false);
    vi.advanceTimersByTime(10000);
    await flushPromises();
    expect(FakeMediaRecorder.instances).toHaveLength(0);
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);

    await wrapper.findAll("button").find((button) => button.text().includes("Record 4 Seconds"))?.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Countdown 3");
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);
    vi.advanceTimersByTime(3000);
    await flushPromises();
    expect(wrapper.text()).toContain("Recording 4 seconds");
    expect(FakeMediaRecorder.instances).toHaveLength(1);
    runAnimationFrames(2);
    vi.advanceTimersByTime(3999);
    await flushPromises();
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);
    vi.advanceTimersByTime(1);
    await flushPromises();
    expect(wrapper.text()).toContain("Video recorded. Ready to submit.");
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(true);
  });

  it("keeps running MediaPipe detection when camera currentTime is stuck", async () => {
    Object.defineProperty(HTMLMediaElement.prototype, "currentTime", {
      configurable: true,
      get() {
        return 0;
      },
    });
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();
    await flushPromises();
    runAnimationFrames(3);
    await flushPromises();

    expect(detectForVideoMock.mock.calls.length).toBeGreaterThan(1);
  });

  it("continues MediaPipe detection after a detection error", async () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    detectForVideoMock
      .mockImplementationOnce(() => {
        throw new Error("mock detection error");
      })
      .mockImplementation(() => ({ landmarks: [[{ x: 0.5, y: 0.5 }, { x: 0.55, y: 0.55 }]] }));
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();
    await flushPromises();
    runAnimationFrames(3);
    await flushPromises();

    expect(warnSpy).toHaveBeenCalledWith(expect.any(Error));
    expect(detectForVideoMock.mock.calls.length).toBeGreaterThan(1);
    warnSpy.mockRestore();
  });

  it("only shows region and description controls after the recorded video is confirmed", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Record 4 Seconds");
    expect(wrapper.findAll(".collect-grid-cell")).toHaveLength(0);
    expect(wrapper.find(".collect-grid-row-button").exists()).toBe(false);
    expect(wrapper.find(".collect-grid-column-button").exists()).toBe(false);
    expect(wrapper.findAll("input")).toHaveLength(0);

    await wrapper.findAll("button").find((button) => button.text().includes("Record 4 Seconds"))?.trigger("click");
    await flushPromises();
    vi.advanceTimersByTime(6900);
    await flushPromises();
    runAnimationFrames(2);

    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);
    expect(wrapper.findAll(".collect-grid-cell")).toHaveLength(0);

    vi.advanceTimersByTime(100);
    await flushPromises();

    expect(wrapper.find(".recorded-inline-video").exists()).toBe(true);
    expect(wrapper.findAll(".collect-grid-cell")).toHaveLength(0);
    expect(wrapper.findAll("input")).toHaveLength(0);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await flushPromises();

    expect(wrapper.findAll(".collect-grid-cell")).toHaveLength(16);
    expect(wrapper.findAll(".collect-grid-cell").every((cell) => cell.attributes("disabled") === undefined)).toBe(true);
    expect(wrapper.findAll("input").every((input) => input.attributes("disabled") === undefined)).toBe(true);
  });

  it("selects 16-grid rows and columns and stores metadata for the full 4-second recording window", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "review", session_id: "session_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.findAll(".collect-grid-row-button")[1].trigger("click");
    await wrapper.findAll(".collect-grid-column-button")[2].trigger("click");
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();

    expect(saveLocalRecordMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_bbox: { x: 0, y: 0, width: 1, height: 1 },
        video_metadata: expect.objectContaining({
          capture_window_ms: 4000,
          persisted_window_ms: 4000,
          persisted_offset_ms: 0,
          target_grid_cells: [3, 5, 6, 7, 8, 11, 15],
        }),
      }),
    );
  });

  it("surfaces progress, local backup status, and step guidance while recording", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return { ...collectPayload("item_1"), progress: { completed_count: 1, total_count: 3, skipped_count: 1 } } as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Record 2 of 3");
    expect(wrapper.text()).toContain("Skipped 1");
    expect(wrapper.text()).toContain("Local backup ready");
    expect(wrapper.text()).toContain("1. Record");
    expect(wrapper.text()).toContain("2. Describe");
    expect(wrapper.text()).toContain("3. Submit");
  });

  it("skips the current screenshot without a reason and loads the next item", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        const itemId = apiMock.mock.calls.filter((call) => call[0] === "/api/collect/sessions/session_1").length === 1 ? "item_1" : "item_2";
        return collectPayload(itemId) as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "session", session_id: "session_1", skipped_item_id: "item_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Skip Current Screenshot"))?.trigger("click");
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith("/api/collect/sessions/session_1/items/item_1/skip", {
      method: "POST",
      headers: { "X-Collect-Token": "token_1" },
    });
    expect(wrapper.html()).toContain("/api/collect/media/screenshots/screen_item_2");
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(false);
    expect(wrapper.text()).toContain("Press start when you are ready.");
  });

  it("does not stop collection when the participant cancels the confirmation", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch);
    messageBoxConfirmMock.mockReset();
    messageBoxConfirmMock.mockRejectedValueOnce(new Error("cancel"));

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(true);

    await wrapper.findAll("button").find((button) => button.text().includes("Stop Collection"))?.trigger("click");
    await flushPromises();

    expect(messageBoxConfirmMock).toHaveBeenCalledWith(
      expect.stringContaining("Current unsubmitted video and text will be discarded"),
      "Stop Collection?",
      expect.objectContaining({
        confirmButtonText: "Stop and discard current item",
        cancelButtonText: "Cancel",
        type: "warning",
      }),
    );
    expect(fetchMock).not.toHaveBeenCalledWith("/api/collect/sessions/session_1/stop", expect.anything());
    expect(wrapper.find(".recorded-inline-video").exists()).toBe(true);
  });

  it("confirms before stopping collection and moves directly to the questionnaire", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "questionnaire", user_id: "user_1", progress: { skipped_count: 2 } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Stop Collection"))?.trigger("click");
    await flushPromises();

    expect(wrapper.findAll("button").find((button) => button.text().includes("Stop Collection"))?.attributes("data-type")).toBe("danger");
    expect(messageBoxConfirmMock).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledWith("/api/collect/sessions/session_1/stop", {
      method: "POST",
      headers: { "X-Collect-Token": "token_1" },
    });
    expect(successMock).toHaveBeenCalledWith("Collection stopped. Remaining screenshots were skipped.");
    expect(pushMock).toHaveBeenCalledWith("/collect/questionnaire/user_1?session=session_1");
  });

  it("keeps a pending local record when server upload fails", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ detail: "server unavailable" }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();
    await flushPromises();

    expect(saveLocalRecordMock).toHaveBeenCalledWith(
      expect.objectContaining({
        item_id: "item_1",
        uploaded: false,
        self_gesture_description: "points",
        self_intent_description: "selects",
      }),
    );
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("uploads the saved local record immediately when the session uses per-record uploads", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1", { session: { upload_timing: "per_record" } }) as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "review", session_id: "session_1", record_id: "record_server_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();
    await flushPromises();

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/collect/sessions/session_1/items/item_1/submit",
      expect.objectContaining({ method: "POST", body: expect.any(FormData) }),
    );
    expect(saveLocalRecordMock).toHaveBeenCalledWith(expect.objectContaining({ uploaded: false }));
    expect(saveLocalRecordMock).toHaveBeenCalledWith(expect.objectContaining({ record_id: "record_server_1", uploaded: true }));
    expect(pushMock).toHaveBeenCalledWith("/collect/review/session_1");
  });

  it("continues per-record server upload when the local backup write fails", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1", { session: { upload_timing: "per_record" } }) as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "review", session_id: "session_1", record_id: "record_server_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    saveLocalRecordMock.mockRejectedValueOnce(new Error("quota exceeded"));

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();
    await flushPromises();

    expect(warningMock).toHaveBeenCalledWith("Local backup failed. This submission will still be uploaded.");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/collect/sessions/session_1/items/item_1/submit",
      expect.objectContaining({ method: "POST", body: expect.any(FormData) }),
    );
    expect(pushMock).toHaveBeenCalledWith("/collect/review/session_1");
  });

  it("falls back to direct server upload when final-review local backup cannot be written", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    const fetchMock = vi.mocked(fetch).mockResolvedValue(
      new Response(JSON.stringify({ next: "review", session_id: "session_1" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    saveLocalRecordMock.mockRejectedValueOnce(new Error("quota exceeded"));

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();

    expect(warningMock).toHaveBeenCalledWith("Local backup failed. This submission will still be uploaded.");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/collect/sessions/session_1/items/item_1/submit",
      expect.objectContaining({ method: "POST", body: expect.any(FormData) }),
    );
    expect(pushMock).toHaveBeenCalledWith("/collect/review/session_1");
  });

  it("records the full 4-second window with MediaRecorder timeslices and a final data request", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Record 4 Seconds"))?.trigger("click");
    await flushPromises();
    vi.advanceTimersByTime(3500);
    await flushPromises();
    runAnimationFrames(2);

    const recorder = FakeMediaRecorder.instances[0];
    expect(recorder.startTimeslice).toBe(250);
    expect(recorder.state).toBe("recording");

    vi.advanceTimersByTime(4000);
    await flushPromises();
    expect(recorder.requestData).toHaveBeenCalled();
    expect(recorder.stopCalls).toBe(1);
  });

  it("keeps a pending local record when the upload request cannot reach the server", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return collectPayload("item_1") as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });
    vi.mocked(fetch).mockRejectedValue(new TypeError("failed to fetch"));

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await recordClip(wrapper);

    await wrapper.findAll("button").find((button) => button.text().includes("Confirm Video"))?.trigger("click");
    await flushPromises();
    await wrapper.find("input").setValue("points");
    await wrapper.findAll("input")[1].setValue("selects");
    await wrapper.find(".collect-grid-cell").trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Submit Record"))?.trigger("click");
    await flushPromises();

    expect(saveLocalRecordMock).toHaveBeenCalledWith(
      expect.objectContaining({
        item_id: "item_1",
        uploaded: false,
        self_gesture_description: "points",
        self_intent_description: "selects",
      }),
    );
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("routes to review when the server reports no inserted cross-evaluation task", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/collect/mediapipe-config") {
        return {
          module_url: mediapipeModuleUrl,
          wasmRoot: "/mock-wasm",
          modelPath: "/mock-model.task",
        } as never;
      }
      if (path === "/api/collect/sessions/session_1") {
        return {
          session: { session_id: "session_1", user_id: "user_1", display_name: "participant", target_count: 1 },
          item: null,
          next_task: { type: "none" },
          progress: { completed_count: 1, total_count: 1 },
        } as never;
      }
      throw new Error(`unexpected api call: ${path}`);
    });

    const wrapper = mount(CollectSessionPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).not.toContain("Cross Evaluation");
    expect(pushMock).toHaveBeenCalledWith("/collect/review/session_1");
  });
});

class FakeMediaRecorder extends EventTarget {
  static isTypeSupported = vi.fn(() => true);
  static instances: FakeMediaRecorder[] = [];
  state: "inactive" | "recording" = "inactive";
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  startTimeslice?: number;
  stopCalls = 0;
  requestData = vi.fn(() => {
    if (this.state === "recording") {
      this.ondataavailable?.({ data: new Blob(["chunk"], { type: "video/webm" }) });
    }
  });

  constructor(readonly stream: MediaStream, readonly options?: MediaRecorderOptions) {
    super();
    FakeMediaRecorder.instances.push(this);
  }

  start(timeslice?: number) {
    this.state = "recording";
    this.startTimeslice = timeslice;
  }

  stop() {
    if (this.state === "inactive") return;
    this.stopCalls += 1;
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["video"], { type: "video/webm" }) });
    this.onstop?.();
  }
}

function collectPayload(itemId: string, overrides: { session?: Record<string, unknown>; item?: Record<string, unknown>; progress?: Record<string, number> } = {}) {
  return {
    session: {
      session_id: "session_1",
      user_id: "user_1",
      display_name: "participant",
      sampling_mode: "coverage_gap",
      target_count: 2,
      status: "active",
      created_at: "2026-05-13T00:00:00Z",
      ...overrides.session,
    },
    item: {
      item_id: itemId,
      item_order: itemId === "item_1" ? 1 : 2,
      screenshot_id: `screen_${itemId}`,
      system_os: "mac",
      ...overrides.item,
    },
    ...(overrides.progress ? { progress: overrides.progress } : {}),
  };
}

function fakeStream() {
  return {
    getTracks: () => [{ stop: vi.fn(), readyState: "live" }],
  } as unknown as MediaStream;
}

async function recordClip(wrapper: ReturnType<typeof mount>) {
  await flushPromises();
  runAnimationFrames(3);
  await flushPromises();
  runAnimationFrames(3);
  await flushPromises();
  await waitForMediaPipeReady(wrapper);
  await wrapper.findAll("button").find((button) => button.text().includes("Record 4 Seconds"))?.trigger("click");
  await flushPromises();
  vi.advanceTimersByTime(3000);
  await flushPromises();
  runAnimationFrames(5);
  await flushPromises();
  vi.advanceTimersByTime(4000);
  await flushPromises();
}

async function waitForMediaPipeReady(wrapper: ReturnType<typeof mount>) {
  for (let attempt = 0; attempt < 8; attempt += 1) {
    if (wrapper.text().includes("MediaPipe hand tracking is ready")) return;
    await flushPromises();
    runAnimationFrames(1);
  }
}

function runAnimationFrames(count: number) {
  for (let index = 0; index < count; index += 1) {
    const pending = rafCallbacks.splice(0);
    for (const { handle, callback } of pending) {
      if (!cancelledRafHandles.has(handle)) callback(performance.now());
    }
  }
}

function elementPlusStubs() {
  return {
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-alert": {
      props: ["title"],
      template: "<div>{{ title }}</div>",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
    "el-button": {
      props: ["disabled", "loading", "type", "size"],
      emits: ["click"],
      template: "<button :data-type=\"type\" :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-input": {
      props: ["modelValue", "placeholder", "disabled"],
      emits: ["update:modelValue"],
      template: "<input :disabled=\"disabled\" :value=\"modelValue\" :placeholder=\"placeholder\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
  };
}
