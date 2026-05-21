<script setup lang="ts">
defineProps<{
  loading?: boolean;
  error?: string;
  loadingText?: string;
  retryText?: string;
}>();

defineEmits<{
  retry: [];
}>();
</script>

<template>
  <el-card v-if="loading || error" shadow="never" class="admin-state-card">
    <p class="atlas-subtle">{{ loading ? (loadingText || "正在加载...") : error }}</p>
    <el-button v-if="error" size="small" type="primary" plain @click="$emit('retry')">
      {{ retryText || "重试" }}
    </el-button>
  </el-card>
</template>

<style scoped>
.admin-state-card {
  border-radius: 8px;
}
</style>
