<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { ElMessageBox } from "element-plus/es/components/message-box/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

type Screenshot = Record<string, any>;
type ScreenshotDetail = Screenshot & { records: Array<Record<string, any>> };

const screenshots = ref<Screenshot[]>([]);
const detail = ref<ScreenshotDetail | null>(null);
const loading = ref(false);
const query = ref("");
const deletingRecordId = ref<string | null>(null);
const pageState = useAdminLoadState();
const detailVisible = computed({
  get: () => detail.value !== null,
  set: (value: boolean) => {
    if (!value) detail.value = null;
  },
});

const filtered = computed(() => {
  const keyword = query.value.trim().toLowerCase();
  if (!keyword) return screenshots.value;
  return screenshots.value.filter((item) =>
    [item.screenshot_id, item.system_os, item.screen_source, item.core_intent, item.notes].some((value) =>
      String(value || "").toLowerCase().includes(keyword),
    ),
  );
});

async function load() {
  await pageState.run(async () => {
    const data = await api<Screenshot[]>("/api/admin/screenshots");
    screenshots.value = data.filter((item) => Number(item.record_count || 0) > 0);
  }, "加载采集记录失败");
}

async function openScreenshot(row: Screenshot) {
  loading.value = true;
  try {
    detail.value = await api<ScreenshotDetail>(`/api/admin/screenshots/${row.screenshot_id}`);
  } catch (error) {
    pageState.error.value = errorMessage(error, "加载截图详情失败");
  } finally {
    loading.value = false;
  }
}

async function deleteRecord(row: Record<string, any>) {
  if (!detail.value || deletingRecordId.value) return;
  try {
    await ElMessageBox.confirm(
      `${row.record_id}: ${t("deleteRecordConfirm")}`,
      t("deleteRecord"),
      {
        confirmButtonText: t("deleteRecord"),
        cancelButtonText: t("cancel"),
        type: "warning",
        confirmButtonClass: "el-button--danger",
      },
    );
  } catch {
    return;
  }

  deletingRecordId.value = row.record_id;
  try {
    await api(`/api/admin/records/${row.record_id}`, { method: "DELETE" });
    ElMessage.success(t("recordDeleted"));
    if (detail.value) {
      const screenshotId = detail.value.screenshot_id;
      const updated = await api<ScreenshotDetail>(`/api/admin/screenshots/${screenshotId}`);
      if (updated.records.length) {
        detail.value = updated;
      } else {
        detail.value = null;
      }
    }
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("deleteRecordFailed")));
  } finally {
    deletingRecordId.value = null;
  }
}

onMounted(() => {
  void load();
});
</script>

<template>
  <div class="atlas-grid" style="gap: 18px;">
    <AdminStateBlock
      :loading="pageState.loading.value"
      :error="pageState.error.value"
      loading-text="正在加载采集记录..."
      @retry="load"
    />
    <el-card v-if="!pageState.error.value" shadow="never" style="border-radius: 8px;">
      <template #header>
        <div style="display:flex; justify-content:space-between; align-items:center; gap:16px;">
          <span>采集记录</span>
          <el-input v-model="query" placeholder="搜索截图 ID、系统、来源或备注" style="width: 300px;" clearable />
        </div>
      </template>
      <el-table :data="filtered" stripe @row-click="openScreenshot">
        <el-table-column label="截图" width="220">
          <template #default="{ row }">
            <div class="atlas-media-preview">
              <img :src="`/api/admin/media/screenshots/${row.screenshot_id}`" alt="screenshot" />
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="screenshot_id" label="截图 ID" min-width="190" />
        <el-table-column prop="system_os" label="系统" width="100" />
        <el-table-column prop="screen_source" label="来源" width="130" />
        <el-table-column prop="core_intent" label="核心意图" min-width="180">
          <template #default="{ row }">{{ row.core_intent || "-" }}</template>
        </el-table-column>
        <el-table-column prop="collection_enabled" label="开放采集" width="110">
          <template #default="{ row }">
            <el-tag :type="row.collection_enabled ? 'success' : 'info'">
              {{ row.collection_enabled ? "是" : "否" }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="record_count" label="手势数" width="100" />
      </el-table>
    </el-card>

    <el-drawer v-model="detailVisible" title="截图详情" size="70%">
      <div v-if="detail" class="atlas-grid" style="gap: 18px;">
        <div class="atlas-media-preview" style="max-width: none;">
          <img :src="`/api/admin/media/screenshots/${detail.screenshot_id}`" alt="screenshot detail" />
        </div>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="截图 ID">{{ detail.screenshot_id }}</el-descriptions-item>
          <el-descriptions-item label="核心意图">{{ detail.core_intent || "-" }}</el-descriptions-item>
          <el-descriptions-item label="系统">{{ detail.system_os }}</el-descriptions-item>
          <el-descriptions-item label="来源">{{ detail.screen_source }}</el-descriptions-item>
          <el-descriptions-item label="生成器">{{ detail.screen_generator_version || "-" }}</el-descriptions-item>
          <el-descriptions-item label="开放采集">{{ detail.collection_enabled ? "是" : "否" }}</el-descriptions-item>
          <el-descriptions-item label="手势数">{{ detail.records.length }}</el-descriptions-item>
          <el-descriptions-item label="UI 分类" :span="2">{{ (detail.ui_categories || []).join(", ") || "-" }}</el-descriptions-item>
          <el-descriptions-item label="人物分类" :span="2">{{ (detail.person_categories || []).join(", ") || "-" }}</el-descriptions-item>
          <el-descriptions-item label="备注" :span="2">{{ detail.notes || "-" }}</el-descriptions-item>
        </el-descriptions>
        <el-table v-loading="loading" :data="detail.records" stripe>
          <el-table-column label="视频" width="220">
            <template #default="{ row }">
              <div class="atlas-media-preview">
                <video :src="`/api/admin/media/records/${row.record_id}`" controls preload="metadata" />
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="display_name" label="用户" min-width="150" />
          <el-table-column prop="self_gesture_description" label="手势描述" min-width="220" />
          <el-table-column prop="self_intent_description" label="意图描述" min-width="220" />
          <el-table-column prop="created_at" label="创建时间" min-width="160" />
          <el-table-column :label="t('action')" width="110" fixed="right">
            <template #default="{ row }">
              <el-button
                size="small"
                type="danger"
                plain
                :loading="deletingRecordId === row.record_id"
                @click.stop="deleteRecord(row)"
              >
                {{ t("delete") }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>
