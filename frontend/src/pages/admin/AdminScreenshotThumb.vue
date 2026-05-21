<script setup lang="ts">
import { ref, watch } from "vue";
import { t } from "@/i18n";

const props = defineProps<{
  screenshotId: string;
  compact?: boolean;
}>();

const failed = ref(false);

function mediaUrl(screenshotId: string) {
  return `/api/admin/media/screenshots/${encodeURIComponent(screenshotId)}`;
}

watch(
  () => props.screenshotId,
  () => {
    failed.value = false;
  },
);
</script>

<template>
  <div class="evaluation-preview-item" :class="{ 'evaluation-preview-item--compact': compact }">
    <div class="atlas-media-preview evaluation-thumb" :class="{ 'evaluation-preview-strip__thumb': compact }">
      <img
        v-if="screenshotId"
        :data-testid="`screenshot-preview-${screenshotId}`"
        :src="mediaUrl(screenshotId)"
        alt="screenshot"
        loading="lazy"
        @error="failed = true"
      />
    </div>
    <span v-if="failed" class="evaluation-preview-error">{{ t("thumbnailLoadFailed") }}</span>
    <a
      v-if="screenshotId"
      :data-testid="`screenshot-open-${screenshotId}`"
      class="evaluation-preview-link"
      :href="mediaUrl(screenshotId)"
      target="_blank"
      rel="noopener"
    >
      {{ t("openOriginal") }}
    </a>
  </div>
</template>
