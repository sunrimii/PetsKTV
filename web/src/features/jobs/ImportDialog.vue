<script setup lang="ts">
import { computed, ref, useTemplateRef } from 'vue';
import { api } from '../../api/client';
import type { Job } from '../../api/contracts';
import { errorMessage } from '../../api/errors';
import { t } from '../../locales/i18n';

const emit = defineEmits<{ imported: [job: Job] }>();
const importDialog = useTemplateRef<HTMLDialogElement>('importDialog');
const sourceUrl = ref('');
const urlError = ref('');
const generateSubtitles = ref(true);
const sending = ref(false);

function youtubeInput(text: string): { url: string; playlist: boolean } | null {
  if (!/^(?:https?:\/\/)?(?:(?:www\.|m\.|music\.)?youtube\.com|youtu\.be)(?:[/?#:]|$)/i.test(text)) return null;
  try {
    const url = new URL(/^https?:\/\//i.test(text) ? text : 'https://' + text);
    const playlist = Boolean(url.searchParams.get('list')) &&
      (url.pathname === '/playlist' || (url.pathname === '/watch' && !url.searchParams.get('v')));
    return { url: url.href, playlist };
  } catch {
    return null;
  }
}

const entryLabel = computed(() => {
  if (sending.value) return t('adding');
  return youtubeInput(sourceUrl.value)?.playlist ? t('importPlaylist') : t('importVideo');
});

function open(): void {
  sourceUrl.value = '';
  urlError.value = '';
  generateSubtitles.value = true;
  importDialog.value?.showModal();
}

function dismissImport(event: MouseEvent): void {
  if (sending.value || !(event.currentTarget instanceof HTMLDialogElement)) return;
  const bounds = event.currentTarget.getBoundingClientRect();
  if (event.clientX < bounds.left || event.clientX >= bounds.right ||
      event.clientY < bounds.top || event.clientY >= bounds.bottom) event.currentTarget.close();
}

async function submitSource(): Promise<void> {
  if (sending.value) return;
  const source = youtubeInput(sourceUrl.value);
  if (!source) {
    urlError.value = t('invalidYoutubeUrl');
    return;
  }
  urlError.value = '';
  sending.value = true;
  try {
    const job = await api.importSource(source.url, generateSubtitles.value);
    importDialog.value?.close();
    emit('imported', job);
  } catch (error) {
    urlError.value = errorMessage(error);
  } finally {
    sending.value = false;
  }
}

defineExpose({ open });
</script>

<template>
    <dialog ref="importDialog" aria-labelledby="import-dialog-title" @click.self="dismissImport"
            @cancel="sending && $event.preventDefault()">
      <form class="song-dialog-form" @submit.prevent="submitSource">
        <h2 id="import-dialog-title">{{ t('addSong') }}</h2>
        <label>{{ t('youtubeUrl') }}
          <input v-model.trim="sourceUrl" type="text" inputmode="url" autocomplete="off" autofocus
                 placeholder="https://www.youtube.com/…" :disabled="sending" @input="urlError = ''">
        </label>
        <label class="subtitle-option">
          <input v-model="generateSubtitles" type="checkbox" :disabled="sending">
          <span>{{ t('generateSubtitles') }}<small>{{ t('subtitlesHelp') }}</small></span>
        </label>
        <p v-if="urlError" class="page-error" role="status">{{ urlError }}</p>
        <div class="song-dialog-actions">
          <button class="button" type="button" :disabled="sending" @click="importDialog?.close()">{{ t('cancel') }}</button>
          <button class="button primary" type="submit" :disabled="sending || !sourceUrl">{{ entryLabel }}</button>
        </div>
      </form>
    </dialog>
</template>
