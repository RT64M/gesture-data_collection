<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus/es/components/message/index";
import { ElMessageBox } from "element-plus/es/components/message-box/index";
import { api } from "@/api/client";
import { t } from "@/i18n";
import AdminStateBlock from "./AdminStateBlock.vue";
import { errorMessage, useAdminLoadState } from "./adminState";

type User = Record<string, any>;
type UserDetail = User & {
  records: Array<Record<string, any>>;
  questionnaire_responses: Array<Record<string, any>>;
};

const users = ref<User[]>([]);
const detail = ref<UserDetail | null>(null);
const pageState = useAdminLoadState();
const detailLoading = ref(false);
const deleting = ref(false);
const detailVisible = computed({
  get: () => detail.value !== null,
  set: (value: boolean) => {
    if (!value) detail.value = null;
  },
});

async function load() {
  await pageState.run(async () => {
    users.value = await api<User[]>("/api/admin/users");
  }, t("usersLoadFailed"));
}

async function openUser(row: User) {
  detailLoading.value = true;
  try {
    detail.value = await api<UserDetail>(`/api/admin/users/${row.user_id}`);
  } catch (error) {
    pageState.error.value = errorMessage(error, t("userDetailLoadFailed"));
  } finally {
    detailLoading.value = false;
  }
}

function answerText(response: Record<string, any>) {
  return JSON.stringify(response.answers || {}, null, 2);
}

async function deleteCurrentUser() {
  if (!detail.value || deleting.value) return;
  const current = detail.value;
  try {
    await ElMessageBox.confirm(
      `${current.display_name || current.user_id}: ${t("deleteUserConfirm")}`,
      t("deleteUser"),
      {
        confirmButtonText: t("deleteUser"),
        cancelButtonText: t("cancel"),
        type: "warning",
        confirmButtonClass: "el-button--danger",
      },
    );
  } catch {
    return;
  }

  deleting.value = true;
  try {
    await api(`/api/admin/users/${current.user_id}`, { method: "DELETE" });
    ElMessage.success(t("userDeleted"));
    detail.value = null;
    await load();
  } catch (error) {
    ElMessage.error(errorMessage(error, t("deleteUserFailed")));
  } finally {
    deleting.value = false;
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
    :loading-text="t('loadingUsers')"
    @retry="load"
  />
  <el-card v-if="!pageState.error.value" shadow="never" style="border-radius: 8px;">
    <template #header><span>{{ t("userManagement") }}</span></template>
    <el-table :data="users" stripe @row-click="openUser">
      <el-table-column prop="display_name" :label="t('name')" min-width="180" />
      <el-table-column prop="user_id" :label="t('userId')" min-width="180" />
      <el-table-column prop="created_at" :label="t('registeredAt')" min-width="170" />
      <el-table-column prop="screenshot_count" :label="t('screenshotCount')" width="100" />
      <el-table-column prop="record_count" :label="t('gestureCount')" width="100" />
      <el-table-column prop="response_count" :label="t('questionnaireCount')" width="100" />
      <el-table-column prop="source_note" :label="t('sourceNote')" min-width="220" />
    </el-table>

    <el-drawer v-model="detailVisible" size="76%">
      <template #header>
        <div style="display:flex; align-items:center; justify-content:space-between; gap: 16px; width: 100%;">
          <span>{{ t("userDetail") }}</span>
          <el-button
            v-if="detail"
            type="danger"
            plain
            :loading="deleting"
            @click.stop="deleteCurrentUser"
          >
            {{ t("deleteUser") }}
          </el-button>
        </div>
      </template>
      <div v-if="detail" v-loading="detailLoading" class="atlas-grid" style="gap: 18px;">
        <el-descriptions :column="2" border>
          <el-descriptions-item :label="t('name')">{{ detail.display_name }}</el-descriptions-item>
          <el-descriptions-item :label="t('userId')">{{ detail.user_id }}</el-descriptions-item>
          <el-descriptions-item :label="t('registeredAt')">{{ detail.created_at || "-" }}</el-descriptions-item>
          <el-descriptions-item :label="t('screenshotCount')">{{ detail.screenshot_count }}</el-descriptions-item>
          <el-descriptions-item :label="t('gestureCount')">{{ detail.record_count }}</el-descriptions-item>
          <el-descriptions-item :label="t('sourceNote')" :span="2">{{ detail.source_note || "-" }}</el-descriptions-item>
        </el-descriptions>

        <el-card v-for="group in detail.records" :key="group.screenshot_id" shadow="never" style="border-radius: 8px;">
          <template #header>
            <div style="display:flex; align-items:center; justify-content:space-between; gap: 12px;">
              <span>{{ group.screenshot_id }}</span>
              <el-tag>{{ group.system_os }}</el-tag>
            </div>
          </template>
          <div class="atlas-grid" style="grid-template-columns: 260px minmax(0, 1fr); gap: 16px;">
            <div class="atlas-media-preview">
              <img :src="`/api/admin/media/screenshots/${group.screenshot_id}`" alt="screenshot" />
            </div>
            <el-table :data="group.records" stripe>
              <el-table-column label="视频" width="200">
                <template #default="{ row }">
                  <div class="atlas-media-preview">
                    <video :src="`/api/admin/media/records/${row.record_id}`" controls preload="metadata" />
                  </div>
                </template>
              </el-table-column>
              <el-table-column prop="self_gesture_description" label="手势描述" min-width="200" />
              <el-table-column prop="self_intent_description" label="意图描述" min-width="200" />
              <el-table-column prop="created_at" label="创建时间" min-width="150" />
            </el-table>
          </div>
        </el-card>

        <el-card shadow="never" style="border-radius: 8px;">
          <template #header><span>问卷回答</span></template>
          <el-table :data="detail.questionnaire_responses" stripe>
            <el-table-column prop="response_id" label="回答 ID" min-width="180" />
            <el-table-column prop="template_name" label="问卷" min-width="140" />
            <el-table-column prop="updated_at" label="更新时间" min-width="160" />
            <el-table-column label="答案" min-width="280">
              <template #default="{ row }">
                <pre style="white-space: pre-wrap; margin: 0;">{{ answerText(row) }}</pre>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </div>
    </el-drawer>
  </el-card>
</template>
