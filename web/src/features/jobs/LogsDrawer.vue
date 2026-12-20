<script setup lang="ts">
import { onBeforeUnmount, ref, useTemplateRef, watch } from 'vue';
import { api } from '../../api/client';
import type { Job } from '../../api/contracts';
import { errorMessage } from '../../api/errors';
import { currentLocale, t } from '../../locales/i18n';
import { X } from '../../vendor/lucide-vue.mjs';

const props = defineProps<{ open: boolean; job: Job | null }>();
const emit = defineEmits<{ close: [] }>();
const logs = ref<Awaited<ReturnType<typeof api.logs>>['entries']>([]);
const logsError = ref('');
const moreLogs = ref(false);
const logsRequest = ref<AbortController | null>(null);
const logsClose = useTemplateRef<HTMLButtonElement>('logsClose');
const clearing = ref(false);
let pending = false;

async function clearLogs() {
  if (clearing.value || !window.confirm(props.job ? t('clearJobConfirm') : t('clearAllConfirm'))) return;
  stop();
  clearing.value = true;
  try {
    await api.clearLogs(props.job?.id);
  } catch (error) {
    logsError.value = errorMessage(error);
    return;
  } finally {
    clearing.value = false;
  }
  reloadLogs();
}

function stop(): void {
  logsRequest.value?.abort();
  logsRequest.value = null;
  pending = false;
}

async function refreshLogs(before: number | null = null): Promise<void> {
  if (!props.open || clearing.value) return;
  if (logsRequest.value) {
    if (before === null) pending = true;
    return;
  }
  const request = new AbortController();
  logsRequest.value = request;
  const query = new URLSearchParams();
  if (props.job) query.set('job_id', props.job.id);
  if (before !== null) query.set('before', String(before));
  let after = before === null ? logs.value[0]?.id : undefined;
  try {
    while (true) {
      if (after !== undefined) query.set('after', String(after));
      const { entries } = await api.logs(query, request.signal);
      if (request.signal.aborted) return;
      if (before !== null || after === undefined) moreLogs.value = entries.length === 100;
      logs.value = after === undefined ? [...logs.value, ...entries] : [...entries.reverse(), ...logs.value];
      logsError.value = '';
      if (after === undefined || entries.length < 100) break;
      after = logs.value[0]?.id;
    }
  } catch (error) {
    if (!request.signal.aborted) logsError.value = errorMessage(error);
  } finally {
    if (logsRequest.value === request) {
      logsRequest.value = null;
      if (pending) {
        pending = false;
        void refreshLogs();
      }
    }
  }
}

function reloadLogs() {
  stop();
  logs.value = [];
  logsError.value = '';
  moreLogs.value = false;
  void refreshLogs();
}

watch(() => [props.open, props.job?.id], () => {
  reloadLogs();
  if (props.open) logsClose.value?.focus({ preventScroll: true });
}, { flush: 'post' });
onBeforeUnmount(stop);

const logTime = new Intl.DateTimeFormat(currentLocale, {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

function formatLogTime(at: string): string {
  return logTime.format(new Date(at));
}

function formatElapsed(ms: number): string {
  const unit = (value: number, name: Intl.NumberFormatOptions['unit']) =>
    new Intl.NumberFormat(currentLocale, { style: 'unit', unit: name, maximumFractionDigits: 1 }).format(value);
  if (ms < 1000) return unit(ms, 'millisecond');
  if (ms < 60_000) return unit(ms / 1000, 'second');
  return `${unit(Math.floor(ms / 60_000), 'minute')} ${unit((ms % 60_000) / 1000, 'second')}`;
}

defineExpose({ refreshLogs, reloadLogs });
</script>

<template>
    <aside id="logs-drawer" class="logs-drawer" :class="{ 'logs-expanded': open }"
           aria-labelledby="logs-title" :inert="!open" :aria-hidden="!open">
      <header class="logs-heading">
        <div>
          <h2 id="logs-title">{{ t('systemLog') }}</h2>
          <p v-if="job">{{ job.title }}</p>
        </div>
        <button type="button" class="button" :disabled="clearing || !logs.length" @click="clearLogs">{{ t('clearLogs') }}</button>
        <button ref="logsClose" class="icon-button" type="button" :aria-label="t('hideLog')" :title="t('hideLog')" @click="emit('close')">
          <x aria-hidden="true" :size="18"></x>
        </button>
      </header>
      <div class="logs-content">
        <p v-if="logsError" class="page-error" role="status">{{ logsError }}</p>
        <p v-else-if="!logs.length" role="status">{{ logsRequest ? t('loading') : t('noLogs') }}</p>
        <ol v-if="logs.length" class="logs-list">
          <li v-for="entry in logs" :key="entry.id">
            <header>
              <time :datetime="entry.at">{{ formatLogTime(entry.at) }}</time>
              <strong class="log-scope" :title="entry.scope.job_id">
                {{ entry.scope.artist ? entry.scope.artist + ' — ' : '' }}{{ entry.scope.title }}
                <small>#{{ entry.scope.job_id.slice(0, 8) }}</small>
              </strong>
              <span v-if="entry.elapsed_ms !== null" class="log-duration">{{ formatElapsed(entry.elapsed_ms) }}</span>
            </header>
            <div class="log-message">{{ entry.message }}</div>
          </li>
        </ol>
        <button v-if="moreLogs" class="button" type="button" :disabled="Boolean(logsRequest)"
                @click="refreshLogs(logs.at(-1)?.id ?? null)">{{ t('olderLogs') }}</button>
      </div>
    </aside>
</template>
