<script setup lang="ts">
import type { Song } from '../../api/contracts';
import SongCover from './SongCover.vue';

defineProps<{ song: Song; disabled?: boolean; selecting?: boolean; selected?: boolean }>();
const emit = defineEmits<{ select: [] }>();
</script>

<template>
  <article class="card" :class="{ 'card-selecting': selecting, 'card-selected': selected }">
    <SongCover :song="song" :disabled="disabled" @click="emit('select')"
               v-bind="selecting ? { 'aria-label': song.title, 'aria-pressed': selected } : {}" />
    <div class="card-title-row">
      <button class="card-title" type="button" :disabled="disabled" :title="song.title" @click="emit('select')">{{ song.title }}</button>
      <slot name="actions" />
    </div>
    <div class="card-artist">{{ song.artist }}</div>
    <slot name="progress" />
  </article>
</template>
