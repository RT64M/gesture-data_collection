import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminUsersPage from "./AdminUsersPage.vue";
import { setLanguage } from "@/i18n";

vi.mock("@/api/client", () => ({
  api: vi.fn(),
}));

vi.mock("element-plus/es/components/message/index", () => ({
  ElMessage: {
    error: vi.fn(),
    success: vi.fn(),
  },
}));

vi.mock("element-plus/es/components/message-box/index", () => ({
  ElMessageBox: {
    confirm: vi.fn(),
  },
}));

const { api } = await import("@/api/client");
const apiMock = vi.mocked(api);

describe("AdminUsersPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/admin/users") {
        return [userSummary()] as never;
      }
      if (path === "/api/admin/users/user_1") {
        return { ...userSummary(), records: [], questionnaire_responses: [] } as never;
      }
      return {} as never;
    });
  });

  it("shows registration time in the user list and detail drawer", async () => {
    const wrapper = mount(AdminUsersPage, {
      global: {
        stubs: adminStubs(),
        directives: {
          loading: {},
        },
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("2026-05-20T01:02:03Z");

    await wrapper.find('[data-testid="user-row"]').trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/admin/users/user_1");
    expect(wrapper.text()).toContain("注册时间");
    expect(wrapper.text()).toContain("2026-05-20T01:02:03Z");
  });
});

function userSummary() {
  return {
    user_id: "user_1",
    display_name: "collector one",
    created_at: "2026-05-20T01:02:03Z",
    screenshot_count: 2,
    record_count: 3,
    response_count: 1,
    source_note: "local collect",
  };
}

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-descriptions": {
      template: "<dl><slot /></dl>",
    },
    "el-descriptions-item": {
      props: ["label"],
      template: "<div><dt>{{ label }}</dt><dd><slot /></dd></div>",
    },
    "el-drawer": {
      template: "<aside><slot name=\"header\" /><slot /></aside>",
    },
    "el-table": {
      props: ["data"],
      template: "<table><tbody><tr v-for=\"row in data\" :key=\"row.user_id || row.screenshot_id\" data-testid=\"user-row\" @click=\"$emit('row-click', row)\"><td>{{ row.display_name }}</td><td>{{ row.user_id }}</td><td>{{ row.created_at }}</td><td>{{ row.screenshot_count }}</td><td>{{ row.record_count }}</td><td>{{ row.response_count }}</td><td>{{ row.source_note }}</td></tr></tbody><slot /></table>",
    },
    "el-table-column": {
      template: "<td />",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
  };
}
