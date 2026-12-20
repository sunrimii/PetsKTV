<script setup lang="ts">
defineProps<{ busy: boolean }>();
</script>

<template>
  <span class="processing-icon" aria-hidden="true">
    <slot />
    <span v-if="busy" class="processing-dots">
      <span></span><span></span><span></span>
    </span>
  </span>
</template>

<style scoped>
.processing-icon {
  position: relative;
  display: inline-grid;
  place-items: center;
  width: 1.5rem;
  height: 1.5rem;
}
.processing-dots {
  position: absolute;
  inset-inline: 0;
  bottom: 0;
  display: flex;
  justify-content: center;
  gap: 3px;
}
.processing-dots > span {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: currentColor;
  animation: processing-pulse 1.2s ease-in-out infinite;
}
.processing-dots > span:nth-child(2) { animation-delay: .15s; }
.processing-dots > span:nth-child(3) { animation-delay: .3s; }
@keyframes processing-pulse {
  0%, 60%, 100% { opacity: .35; transform: scale(.85); }
  30% { opacity: 1; transform: scale(1.15); }
}
@media (prefers-reduced-motion: reduce) {
  .processing-dots > span { animation: none; }
}
</style>
