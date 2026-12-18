<script setup lang="ts">
defineProps<{ label: string; disabled?: boolean }>();
</script>

<template>
  <button class="icon-button" type="button" :aria-label="label" :title="label" :disabled="disabled">
    <slot />
  </button>
</template>
