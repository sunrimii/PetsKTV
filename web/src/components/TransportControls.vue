<script setup lang="ts">
import { Pause, Play, SkipBack, SkipForward } from '../vendor/lucide-vue.mjs';

defineProps<{ playing?: boolean; previousDisabled?: boolean; nextDisabled?: boolean; playDisabled?: boolean }>();
const emit = defineEmits<{ previous: []; toggle: []; next: [] }>();
</script>

<template>
  <div class="transport-buttons">
    <button class="icon-button bar-icon" type="button" :aria-label="t('previous')" :disabled="previousDisabled" @click="emit('previous')">
      <SkipBack aria-hidden="true" :size="16" />
    </button>
    <button class="icon-button transport-play" type="button" :aria-label="playing ? t('pause') : t('play')"
            :title="playing ? t('pause') : t('play')" :disabled="playDisabled" @click="emit('toggle')">
      <Pause v-if="playing" aria-hidden="true" :size="19" fill="currentColor" />
      <Play v-else aria-hidden="true" :size="19" fill="currentColor" />
    </button>
    <button class="icon-button bar-icon" type="button" :aria-label="t('next')" :disabled="nextDisabled" @click="emit('next')">
      <SkipForward aria-hidden="true" :size="16" />
    </button>
    <slot />
  </div>
</template>
