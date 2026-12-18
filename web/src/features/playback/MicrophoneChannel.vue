<script setup lang="ts">
defineProps<{ label: string; volume: number; muted: boolean }>();
const emit = defineEmits<{ volume: [value: number]; mute: [] }>();

function changeVolume(event: Event): void {
  if (event.target instanceof HTMLInputElement) emit('volume', event.target.valueAsNumber);
}
</script>

<template>
  <fieldset class="mic-channel">
    <legend>{{ label }}</legend>
    <div class="mic-channel-controls">
      <label class="mic-gain">{{ t('volume') }} {{ volume }}%
        <input type="range" min="0" max="100" :value="volume" :aria-label="label + t('volumeSuffix')" @input="changeVolume">
      </label>
      <button class="button mic-toggle" type="button" :aria-label="label + t('muteSuffix')" :aria-pressed="muted"
              @click="emit('mute')">{{ t('mute') }}</button>
      <slot name="actions" />
    </div>
    <slot />
  </fieldset>
</template>
