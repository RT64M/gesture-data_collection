import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import CollectReviewPage from "./CollectReviewPage.vue";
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
  collectTokenFor: () => "token_1",
}));

vi.mock("@/collect/localPackage", () => ({
  buildLocalCollectionZip: vi.fn(),
  deleteLocalRecordForReview: vi.fn(),
  downloadBlob: vi.fn(),
  finalSubmitLocalSession: vi.fn(),
  downloadServerCollectionZip: vi.fn(),
  getLocalReviewPreview: vi.fn(),
  syncLocalSessionUploads: vi.fn(),
}));

vi.mock("@/collect/sessionLanguage", () => ({
  applySessionLanguage: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const { buildLocalCollectionZip, deleteLocalRecordForReview, downloadBlob, finalSubmitLocalSession, downloadServerCollectionZip, getLocalReviewPreview, syncLocalSessionUploads } = await import("@/collect/localPackage");
const apiMock = vi.mocked(api);
const buildLocalCollectionZipMock = vi.mocked(buildLocalCollectionZip);
const deleteLocalRecordForReviewMock = vi.mocked(deleteLocalRecordForReview);
const downloadBlobMock = vi.mocked(downloadBlob);
const finalSubmitLocalSessionMock = vi.mocked(finalSubmitLocalSession);
const downloadServerCollectionZipMock = vi.mocked(downloadServerCollectionZip);
const getLocalReviewPreviewMock = vi.mocked(getLocalReviewPreview);
const syncLocalSessionUploadsMock = vi.mocked(syncLocalSessionUploads);

describe("CollectReviewPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMock.mockReset();
    buildLocalCollectionZipMock.mockResolvedValue(new Blob(["local zip"]) as never);
    finalSubmitLocalSessionMock.mockResolvedValue({ imported: 1, skipped: 0 });
    deleteLocalRecordForReviewMock.mockResolvedValue(undefined as never);
    downloadServerCollectionZipMock.mockResolvedValue(new Blob(["server zip"]) as never);
    getLocalReviewPreviewMock.mockResolvedValue(null as never);
    syncLocalSessionUploadsMock.mockResolvedValue({ synced: 0, skipped: 0 });
    routeState.params = { sessionId: "session_1" };
    setLanguage("en");
  });

  it("presents review as a submission receipt with sync and backup status", async () => {
    apiMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [
        reviewRecord("record_1", true),
        reviewRecord("record_2", false),
      ],
      questionnaire: { response_id: "response_1" },
    } as never);

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Submission Receipt");
    expect(wrapper.text()).toContain("2 submitted");
    expect(wrapper.text()).toContain("1 pending upload");
    expect(wrapper.text()).toContain("Zip backup available");
    expect(wrapper.text()).toContain("Synced");
    expect(wrapper.text()).toContain("Pending upload");
  });

  it("merges local pending records and exports local zip when uploads remain pending", async () => {
    apiMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [reviewRecord("record_1", true)],
      questionnaire: { response_id: "response_1" },
    } as never);
    getLocalReviewPreviewMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [reviewRecord("local_record_2", false)],
      questionnaire: null,
    });
    syncLocalSessionUploadsMock.mockResolvedValue({ synced: 0, skipped: 1 });

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(syncLocalSessionUploadsMock).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("1 pending upload");

    await wrapper.findAll("button").find((button) => button.text().includes("Download Zip Backup"))?.trigger("click");
    await flushPromises();

    expect(buildLocalCollectionZipMock).toHaveBeenCalledWith("session_1");
    expect(downloadServerCollectionZipMock).not.toHaveBeenCalled();
    expect(downloadBlobMock).toHaveBeenCalled();
  });

  it("lets the participant choose one representation and final-submit all local records", async () => {
    apiMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [],
      questionnaire: { response_id: "response_1" },
    } as never);
    getLocalReviewPreviewMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [reviewRecord("local_record_1", false)],
      questionnaire: null,
    });

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Upload Original Video");
    expect(wrapper.text()).toContain("Upload Hand Crop Video");
    expect(wrapper.text()).toContain("Upload 21 Points JSON");

    await wrapper.findAll("button").find((button) => button.text().includes("Upload Hand Crop Video"))?.trigger("click");
    await wrapper.findAll("button").find((button) => button.text().includes("Confirm and Upload"))?.trigger("click");
    await flushPromises();

    expect(finalSubmitLocalSessionMock).toHaveBeenCalledWith("session_1", "hand_crop_video");
  });

  it("only offers upload representations allowed by the collection session", async () => {
    apiMock.mockResolvedValue({
      session: {
        session_id: "session_1",
        target_count: 3,
        status: "completed",
        allowed_representations: ["original_video"],
      },
      records: [],
      questionnaire: { response_id: "response_1" },
    } as never);
    getLocalReviewPreviewMock.mockResolvedValue({
      session: {
        session_id: "session_1",
        target_count: 3,
        status: "completed",
        allowed_representations: ["original_video"],
      },
      records: [reviewRecord("local_record_1", false)],
      questionnaire: null,
    });

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Upload Original Video");
    expect(wrapper.text()).not.toContain("Upload Hand Crop Video");
    expect(wrapper.text()).not.toContain("Upload 21 Points JSON");
  });

  it("shows an empty review state when neither server nor local preview has records", async () => {
    apiMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [],
      questionnaire: { response_id: "response_1" },
    } as never);
    getLocalReviewPreviewMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 3, status: "completed" },
      records: [],
      questionnaire: null,
    });

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("No submitted records are available for this session.");
  });

  it("does not delete a record when review deletion confirmation is closed", async () => {
    apiMock.mockResolvedValue({
      session: { session_id: "session_1", target_count: 1, status: "completed" },
      records: [reviewRecord("record_1", true)],
      questionnaire: null,
    } as never);
    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Delete"))?.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Cancel"))?.trigger("click");
    await flushPromises();

    expect(deleteLocalRecordForReviewMock).not.toHaveBeenCalled();
    expect(apiMock).not.toHaveBeenCalledWith(expect.stringContaining("/delete-record"), expect.anything());
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("deletes a server record and stays on review when the participant chooses delete only", async () => {
    apiMock
      .mockResolvedValueOnce({
        session: { session_id: "session_1", target_count: 1, status: "completed" },
        records: [reviewRecord("record_1", true)],
        questionnaire: null,
      } as never)
      .mockResolvedValueOnce({ next: "review" } as never)
      .mockResolvedValueOnce({
        session: { session_id: "session_1", target_count: 1, status: "completed" },
        records: [],
        questionnaire: null,
      } as never);

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Delete"))?.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Delete Only"))?.trigger("click");
    await flushPromises();

    expect(deleteLocalRecordForReviewMock).toHaveBeenCalledWith("session_1", expect.objectContaining({ record_id: "record_1" }));
    expect(apiMock).toHaveBeenCalledWith("/api/collect/sessions/session_1/items/item_record_1/delete-record", { method: "POST" });
    expect(pushMock).not.toHaveBeenCalled();
  });

  it("deletes a server record and routes to retake when the participant chooses replacement", async () => {
    apiMock
      .mockResolvedValueOnce({
        session: { session_id: "session_1", target_count: 1, status: "completed" },
        records: [reviewRecord("record_1", true)],
        questionnaire: null,
      } as never)
      .mockResolvedValueOnce({ next: "review" } as never);

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Delete"))?.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Delete and Retake"))?.trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/collect/sessions/session_1/items/item_record_1/delete-record", { method: "POST" });
    expect(pushMock).toHaveBeenCalledWith("/collect/retake/session_1/item_record_1");
  });

  it("deletes a local pending record without calling the server", async () => {
    apiMock.mockRejectedValueOnce(new Error("network unavailable"));
    getLocalReviewPreviewMock.mockResolvedValueOnce({
      session: { session_id: "session_1", target_count: 1, status: "completed" },
      records: [reviewRecord("local_record_1", false)],
      questionnaire: null,
    }).mockResolvedValueOnce({
      session: { session_id: "session_1", target_count: 1, status: "completed" },
      records: [],
      questionnaire: null,
    });

    const wrapper = mount(CollectReviewPage, {
      global: {
        stubs: elementPlusStubs(),
      },
    });
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Delete"))?.trigger("click");
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Delete Only"))?.trigger("click");
    await flushPromises();

    expect(deleteLocalRecordForReviewMock).toHaveBeenCalledWith("session_1", expect.objectContaining({ record_id: "local_record_1" }));
    expect(apiMock).not.toHaveBeenCalledWith(expect.stringContaining("/delete-record"), expect.anything());
    expect(pushMock).not.toHaveBeenCalled();
  });
});

function reviewRecord(recordId: string, uploaded: boolean) {
  return {
    record_id: recordId,
    item_id: `item_${recordId}`,
    item_order: 1,
    screenshot_id: `screen_${recordId}`,
    self_gesture_description: "points",
    self_intent_description: "selects",
    target_bbox: { x: 0.1, y: 0.2, width: 0.3, height: 0.4 },
    quality_flags: [],
    uploaded,
  };
}

function elementPlusStubs() {
  return {
    "el-button": {
      props: ["loading"],
      template: "<button :disabled=\"loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-table": {
      props: ["data"],
      template: "<div><slot /><div v-for=\"row in data\" :key=\"row.record_id\"><slot name=\"default\" :row=\"row\" /></div></div>",
    },
    "el-table-column": {
      props: ["label", "prop"],
      template: "<div><span>{{ label }}</span><slot name=\"default\" :row=\"$parent?.row || {}\" /></div>",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
    "el-dialog": {
      props: ["modelValue", "title"],
      emits: ["update:modelValue"],
      template: "<section v-if=\"modelValue\"><h2>{{ title }}</h2><slot /><slot name=\"footer\" /></section>",
    },
  };
}
