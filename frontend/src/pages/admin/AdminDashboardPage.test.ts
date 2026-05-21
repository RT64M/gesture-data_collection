import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminDashboardPage from "./AdminDashboardPage.vue";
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

const { api } = await import("@/api/client");
const apiMock = vi.mocked(api);

describe("AdminDashboardPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setLanguage("zh");
    apiMock.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path === "/api/admin/dashboard") {
        return { users: 2, screenshots: 3, records: 4, responses: 5, collection: {} } as never;
      }
      if (path === "/api/admin/cloudflare/status") return cloudflareStatus(false) as never;
      if (path === "/api/admin/cloudflare/start" && init?.method === "POST") return cloudflareStatus(true) as never;
      if (path === "/api/admin/cloudflare/stop" && init?.method === "POST") return cloudflareStatus(false) as never;
      return {} as never;
    });
  });

  it("shows Cloudflare tunnel controls and removes the current questionnaire card", async () => {
    const wrapper = mount(AdminDashboardPage, {
      global: {
        stubs: adminStubs(),
        directives: {
          loading: {},
        },
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("Cloudflare Tunnel");
    expect(wrapper.text()).not.toContain("当前问卷");

    await wrapper.find('[data-testid="cloudflare-start"]').trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/admin/cloudflare/start", { method: "POST" });
    expect(wrapper.text()).toContain("https://unit-test.trycloudflare.com/collect");

    await wrapper.find('[data-testid="cloudflare-stop"]').trigger("click");
    await flushPromises();

    expect(apiMock).toHaveBeenCalledWith("/api/admin/cloudflare/stop", { method: "POST" });
  });
});

function cloudflareStatus(running: boolean) {
  return {
    installed: true,
    version: "cloudflared version test",
    running,
    managed: running,
    pid: running ? 4321 : null,
    public_url: running ? "https://unit-test.trycloudflare.com" : "",
    collect_url: running ? "https://unit-test.trycloudflare.com/collect" : "",
    admin_url: running ? "https://unit-test.trycloudflare.com/admin" : "",
    local_url: "http://127.0.0.1:8765",
    started_at: running ? "2026-05-20T00:00:00Z" : "",
    log_path: "/tmp/cloudflared.log",
    recent_logs: [],
    last_error: "",
    can_stop: running,
  };
}

function adminStubs() {
  return {
    AdminStateBlock: {
      template: "<div />",
    },
    "el-button": {
      props: ["disabled", "loading"],
      template: "<button v-bind=\"$attrs\" :disabled=\"disabled || loading\" @click=\"$emit('click', $event)\"><slot /></button>",
    },
    "el-card": {
      template: "<section><slot name=\"header\" /><slot /></section>",
    },
    "el-dialog": {
      template: "<div><slot /><slot name=\"footer\" /></div>",
    },
    "el-form": {
      template: "<form><slot /></form>",
    },
    "el-form-item": {
      props: ["label"],
      template: "<label><span>{{ label }}</span><slot /></label>",
    },
    "el-input": {
      props: ["modelValue", "placeholder"],
      emits: ["update:modelValue"],
      template: "<input :value=\"modelValue\" :placeholder=\"placeholder\" @input=\"$emit('update:modelValue', $event.target.value)\" />",
    },
    "el-segmented": {
      props: ["modelValue", "options"],
      emits: ["update:modelValue"],
      template: "<div><button v-for=\"option in options\" :key=\"option.value\" type=\"button\" @click=\"$emit('update:modelValue', option.value)\">{{ option.label }}</button></div>",
    },
    "el-tag": {
      template: "<span><slot /></span>",
    },
    "el-tooltip": {
      template: "<span><slot /></span>",
    },
  };
}
