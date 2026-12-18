<script setup lang="ts">
import { Maximize, Minimize } from '../../vendor/lucide-vue.mjs';
import type { Song } from '../../api/contracts';

defineProps<{ fullscreen: boolean; song: Song | null; editing?: boolean }>();
const emit = defineEmits<{ videoClick: [] }>();
const handles = [
  { edge: 'n', position: 'north', label: 'resizeTop' },
  { edge: 'e', position: 'east', label: 'resizeRight' },
  { edge: 's', position: 'south', label: 'resizeBottom' },
  { edge: 'w', position: 'west', label: 'resizeLeft' },
  { edge: 'ne', position: 'corner ne', label: 'resizeTopRight' },
  { edge: 'se', position: 'corner se', label: 'resizeBottomRight' },
  { edge: 'sw', position: 'corner sw', label: 'resizeBottomLeft' },
  { edge: 'nw', position: 'corner nw', label: 'resizeTopLeft' },
] as const;
</script>

<template>
  <div class="stage">
    <video id="video" controls playsinline disablepictureinpicture disableremoteplayback preload="metadata" @click.self="emit('videoClick')"></video>
    <div v-show="song && !editing" class="song-intro-layer">
      <div id="song-intro" class="song-intro" hidden>
        <h2 dir="auto">{{ song?.title }}</h2>
        <p v-if="song?.artist" class="song-intro-artist" dir="auto">{{ song.artist }}</p>
        <p id="song-credits" class="song-intro-credits" hidden></p>
      </div>
    </div>
    <media-fullscreen-button class="icon-button stage-fullscreen" :title="fullscreen ? t('exitFullscreen') : t('fullscreen')">
      <minimize v-if="fullscreen" aria-hidden="true" :size="17"></minimize>
      <maximize v-else aria-hidden="true" :size="17"></maximize>
    </media-fullscreen-button>
    <div id="lyrics-window" class="lyrics-window" hidden>
      <button class="lyrics-grip" type="button" data-edge="move" :aria-label="t('moveSubtitles')"></button>
      <div id="lyrics" class="lyrics" aria-hidden="true">
        <div id="sing-cue" class="sing-cue" hidden>
          {{ t('getReady') }}
          <span class="sing-cue-lights"><span></span><span></span><span></span><span></span></span>
        </div>
        <div class="lyric-line" id="upper"></div>
        <div class="lyric-line" id="lower"></div>
      </div>
      <button v-for="handle in handles" :key="handle.edge" type="button" class="lyrics-edge"
              :class="handle.position" :data-edge="handle.edge" :aria-label="t(handle.label)" />
    </div>
    <p id="status" class="status" role="status" hidden></p>
  </div>
</template>
