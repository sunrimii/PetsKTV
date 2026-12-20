<script setup lang="ts">
import type { Job } from '../../api/contracts';

defineProps<{ job: Job; retrying?: boolean }>();
const emit = defineEmits<{ lyrics: []; retry: [] }>();
const labels = {
  queued: 'queued', running: 'running', awaiting_lyrics: 'awaitingLyrics',
  failed: 'failed', ready: 'complete', deleted: 'delete',
} as const;
</script>

<template>
  <div class="job-progress">
    <small class="job-stage">{{ t(labels[job.state]) }} · {{ job.step ? job.step + '/' + job.total + ' · ' : '' }}{{ job.stage }}</small>
    <progress v-if="job.state === 'running'" :max="job.total" :value="Math.max(0, job.step - 1)" :aria-label="t('processingStep')" />
    <div v-if="job.state === 'failed' || job.state === 'awaiting_lyrics'" class="job-actions">
      <button v-if="job.state === 'awaiting_lyrics'" class="button" type="button" @click="emit('lyrics')">
        {{ t('chooseLyrics') }}
      </button>
      <button v-else class="button" type="button" :disabled="retrying" @click="emit('retry')">{{ t('retry') }}</button>
    </div>
  </div>
</template>
