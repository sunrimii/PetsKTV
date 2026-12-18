<script setup lang="ts">
import { Music2 } from '../../vendor/lucide-vue.mjs';
import JobProgress from './JobProgress.vue';
import type { Job } from '../../api/contracts';

defineProps<{ job: Job; retrying?: boolean }>();
const emit = defineEmits<{ lyrics: []; retry: [] }>();
</script>

<template>
  <article class="card job-card">
    <div class="card-image">
      <img v-if="job.poster" :src="job.poster" alt="" loading="lazy">
      <span v-else class="card-placeholder"><Music2 aria-hidden="true" :size="29" /></span>
    </div>
    <strong>{{ job.title }}</strong>
    <div v-if="job.artist" class="card-artist">{{ job.artist }}</div>
    <JobProgress :job="job" :retrying="retrying" @lyrics="emit('lyrics')" @retry="emit('retry')" />
  </article>
</template>
