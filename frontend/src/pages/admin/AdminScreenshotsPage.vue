<script setup lang="ts">
import { onMounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { ElMessageBox } from "element-plus/es/components/message-box/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

type Screenshot = Record<string, any>;

const screenshots = ref<Screenshot[]>([]);
const savingId = ref<string | null>(null);
const deletingId = ref<string | null>(null);
const pageState = useAdminLoadState();

function normalizeScreenshots(items: Screenshot[]) {
  return items.map((item) => ({
    ...item,
    core_intent: item.core_intent ?? "",
    collection_enabled: Boolean(item.collection_enabled),
  }));
}

async function load() {
  await pageState.run(async () => {
    const data = await api<Screenshot[]>("/api/admin/screenshots");
    screenshots.value = normalizeScreenshots(data);
  }, "加载截图列表失败");
}

async function saveRow(row: Screenshot) {
  savingId.value = row.screenshot_id;
  try {
    const updated = await api<Screenshot>(`/api/admin/screenshots/${row.screenshot_id}`, {
      method: "PUT",
      body: JSON.stringify({
        core_intent: row.core_intent ?? "",
        collection_enabled: Boolean(row.collection_enabled),
      }),
    });
    Object.assign(row, normalizeScreenshots([updated])[0]);
    ElMessage.success("已保存截图信息");
  } catch (error) {
    ElMessage.error(errorMessage(error, "保存截图信息失败"));
  } finally {
    savingId.value = null;
  }
}

async function deleteRow(row: Screenshot) {
  if (deletingId.value) return;
  try {
    await ElMessageBox.confirm(
      `${row.screenshot_id}: ${t("deleteScreenshotConfirm")}`,
      t("deleteScreenshot"),
      {
        confirmButtonText: t("deleteScreenshot"),
        cancelButtonText: t("cancel"),
        type: "warning",
        confirmButtonClass: "el-button--danger",
      },
    );
  } catch {
    return;
  }

  deletingId.value = row.screenshot_id;
  try {
    await api(`/api/admin/screenshots/${row.screenshot_id}`, { method: "DELETE" });
    ElMessage.success(t("screenshotDeleted"));
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("deleteScreenshotFailed")));
  } finally {
    deletingId.value = null;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <AdminStateBlock
    :loading="pageState.loading.value"
    :error="pageState.error.value"
    loading-text="正在加载截图列表..."
    @retry="load"
  />
  <el-card v-if="!pageState.error.value" shadow="never" style="border-radius: 8px;">
    <template #header><span>截图管理</span></template>
    <el-table :data="screenshots" stripe>
      <el-table-column label="预览" width="200">
        <template #default="{ row }">
          <div class="atlas-media-preview">
            <img :src="`/api/admin/media/screenshots/${row.screenshot_id}`" alt="preview" />
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="screenshot_id" label="截图 ID" min-width="180" />
      <el-table-column prop="system_os" label="系统" width="100" />
      <el-table-column prop="screen_source" label="来源" width="130" />
      <el-table-column label="核心意图" min-width="200">
        <template #default="{ row }">
          <el-input v-model="row.core_intent" placeholder="填写截图核心意图" size="small" />
        </template>
      </el-table-column>
      <el-table-column label="开放采集" width="120">
        <template #default="{ row }">
          <el-switch v-model="row.collection_enabled" />
        </template>
      </el-table-column>
      <el-table-column prop="record_count" label="手势数" width="100" />
      <el-table-column :label="t('action')" width="180" fixed="right">
        <template #default="{ row }">
          <div style="display:flex; gap:8px;">
            <el-button
              size="small"
              type="primary"
              :loading="savingId === row.screenshot_id"
              @click="saveRow(row)"
            >
              保存
            </el-button>
            <el-button
              size="small"
              type="danger"
              plain
              :loading="deletingId === row.screenshot_id"
              @click="deleteRow(row)"
            >
              {{ t("delete") }}
            </el-button>
          </div>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
