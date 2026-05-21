<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

const route = useRoute();
const isEntry = computed(() => route.path === "/collect");
</script>

<template>
  <div class="atlas-shell collect-shell" :class="{ 'atlas-shell--entry': isEntry }">
    <div class="collect-shell__inner">
      <router-view />
    </div>
  </div>
</template>

<style scoped>
.collect-shell {
  padding: 16px 20px;
}

.atlas-shell--entry {
  padding: 0 20px !important;
}

.collect-shell__inner {
  width: min(1760px, calc(100vw - 40px));
  margin: 0 auto;
}

.atlas-shell--entry .collect-shell__inner {
  max-width: 1180px !important;
}
</style>
