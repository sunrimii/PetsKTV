<script setup lang="ts">
import type { Song } from '../../api/contracts';

defineProps<{ song?: Song; active?: boolean; disabled?: boolean }>();
const emit = defineEmits<{ select: [] }>();
</script>

<template>
  <li :class="{ 'queue-active': active }">
    <slot name="before" />
    <button class="queue-song" type="button" :disabled="disabled || !song" :aria-current="active ? 'true' : undefined"
            @click="emit('select')">
      <img v-if="song" :src="song.poster" alt="" loading="lazy">
      <span><strong>{{ song?.title || t('songUnavailable') }}</strong><small>{{ song?.artist }}</small></span>
    </button>
    <slot />
  </li>
</template>
