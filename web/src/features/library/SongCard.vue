<script setup lang="ts">
import type { Song } from '../../api/contracts';
import SongCover from './SongCover.vue';

defineProps<{ song: Song; disabled?: boolean }>();
const emit = defineEmits<{ select: [] }>();
</script>

<template>
  <article class="card">
    <SongCover :song="song" :disabled="disabled" @click="emit('select')" />
    <div class="card-title-row">
      <button class="card-title" type="button" :disabled="disabled" :title="song.title" @click="emit('select')">{{ song.title }}</button>
      <slot name="actions" />
    </div>
    <div class="card-artist">{{ song.artist }}</div>
    <slot name="progress" />
  </article>
</template>
