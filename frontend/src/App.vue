<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, watch } from "vue";
import { useRoute } from "vue-router";
import { language, translateDom } from "@/i18n";

const route = useRoute();
let observer: MutationObserver | null = null;
let scheduled = false;

function scheduleTranslate() {
  if (scheduled) return;
  scheduled = true;
  void nextTick(() => {
    scheduled = false;
    translateDom();
  });
}

watch(language, scheduleTranslate);
watch(() => route.fullPath, scheduleTranslate);

onMounted(() => {
  scheduleTranslate();
  observer = new MutationObserver(scheduleTranslate);
  observer.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true,
    attributes: true,
    attributeFilter: ["placeholder", "aria-label", "title"],
  });
});

onUnmounted(() => {
  observer?.disconnect();
});
</script>

<template>
  <router-view />
</template>
