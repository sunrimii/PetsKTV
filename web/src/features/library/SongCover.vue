<script setup lang="ts">
import { Play } from '../../vendor/lucide-vue.mjs';
import type { Song } from '../../api/contracts';

defineProps<{ song: Song }>();
function hideBrokenCover(event: Event): void {
  if (event.target instanceof HTMLImageElement) event.target.hidden = true;
}
</script>

<template>
  <button class="card-select" type="button" :aria-label="t('playSong') + song.title">
    <span class="card-image">
      <img :key="song.poster" :src="song.poster" alt="" loading="lazy"
           @error="hideBrokenCover">
      <span v-if="song.preview" class="job-state job-queued">{{ song.accompaniment ? t('backingReady') : t('originalAudio') }}</span>
      <span class="card-play-icon"><Play aria-hidden="true" :size="23" fill="currentColor" /></span>
    </span>
  </button>
</template>
