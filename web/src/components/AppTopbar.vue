<script setup lang="ts">
import PlayerSettings from './PlayerSettings.vue';
import { BunnyMark } from '../vendor/lucide-vue.mjs';

defineProps<{ watching: boolean }>();
defineEmits<{ collapse: [] }>();
</script>

<template>
  <header class="topbar">
    <button class="brand" type="button" :disabled="!watching"
            :aria-label="watching ? 'PetsKTV — ' + t('collapsePlayer') : undefined" @click="$emit('collapse')">
      <span class="brand-mark"><BunnyMark aria-hidden="true" :size="21" /></span> PetsKTV
    </button>
    <div class="topbar-actions"><slot /><PlayerSettings /></div>
  </header>
</template>
