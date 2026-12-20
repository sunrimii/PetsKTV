<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, useTemplateRef } from 'vue';
import { api } from '../../api/client';
import type { Job, LyricCandidate } from '../../api/contracts';
import { errorMessage } from '../../api/errors';
import { X } from '../../vendor/lucide-vue.mjs';

const emit = defineEmits<{ saved: []; aligning: [pending: boolean] }>();
const dialog = useTemplateRef<HTMLDialogElement>('lyricsDialog');
const formId = useId();
const song = ref<Pick<Job, 'id' | 'title'> | null>(null);
const realign = ref(false);
const candidates = ref<LyricCandidate[]>([]);
const selected = ref<number | 'paste' | null>(null);
const pasted = ref('');
const loading = ref(false);
const sending = ref(false);
const searchError = ref('');
const submitError = ref('');
const query = ref('');
const preview = computed(() => candidates.value.find(candidate => candidate.id === selected.value)?.text ?? '');
let search: AbortController | undefined;

function cancelSearch(): void {
  search?.abort();
}

async function open(target: Pick<Job, 'id' | 'title'>, forAlignment = false): Promise<void> {
  song.value = target;
  realign.value = forAlignment;
  selected.value = null;
  query.value = '';
  pasted.value = '';
  submitError.value = '';
  dialog.value?.showModal();
  await findCandidates();
}

async function findCandidates(): Promise<void> {
  const target = song.value;
  if (!target || sending.value) return;
  cancelSearch();
  const request = new AbortController();
  search = request;
  candidates.value = [];
  if (selected.value !== 'paste') selected.value = null;
  searchError.value = '';
  loading.value = true;
  const keywords = query.value.trim();
  try {
    const result = await (realign.value
      ? api.alignmentCandidates(target.id, request.signal, keywords)
      : api.lyricCandidates(target.id, request.signal, keywords));
    if (!request.signal.aborted) candidates.value = result;
  } catch (error) {
    if (!request.signal.aborted) searchError.value = errorMessage(error);
  } finally {
    if (search === request) loading.value = false;
  }
}

function close(): void {
  cancelSearch();
  selected.value = null;
}

async function submit(): Promise<void> {
  if (!song.value || sending.value) return;
  const id = song.value.id;
  const choice = selected.value;
  const text = (choice === 'paste' ? pasted.value : preview.value).trim();
  if (choice === null || !text) return;
  sending.value = true;
  submitError.value = '';
  try {
    if (realign.value) {
      emit('aligning', true);
      await api.realign(id, text);
    } else await api.submitLyrics(id, text);
    dialog.value?.close();
    emit('saved');
  } catch (error) {
    if (realign.value) emit('aligning', false);
    submitError.value = errorMessage(error);
  } finally {
    sending.value = false;
  }
}

function formatDuration(duration: number): string {
  const seconds = Math.round(duration);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

onBeforeUnmount(cancelSearch);
defineExpose({ open });
</script>

<template>
  <dialog ref="lyricsDialog" :aria-labelledby="formId + '-title'" @close="close"
          @cancel="sending && $event.preventDefault()">
    <form class="dialog-close" method="dialog">
      <button class="icon-button" type="submit" :disabled="sending" :aria-label="t('close')">
        <X aria-hidden="true" :size="18" />
      </button>
    </form>
    <h2 :id="formId + '-title'">{{ t('chooseLyrics') }}</h2>
    <p>{{ song?.title }}</p>
    <p v-if="realign">{{ t('confirmRealign') }}</p>

    <form class="lyric-search" @submit.prevent="findCandidates">
      <input v-model="query" class="text-field" type="search" maxlength="200" :aria-label="t('lyricSearchKeywords')"
             :placeholder="t('lyricSearchKeywords')" :disabled="sending">
      <button class="button" type="submit" :disabled="sending">{{ t('searchLyrics') }}</button>
    </form>

    <form class="lyrics-form" @submit.prevent="submit">
      <fieldset class="lyric-results">
        <legend>{{ t('lyricCandidates') }}</legend>
        <p v-if="loading" role="status">{{ t('searchingLyrics') }}</p>
        <p v-else-if="searchError" class="page-error" role="status">{{ searchError }}</p>
        <p v-else-if="!candidates.length">{{ t('noLyricCandidates') }}</p>
        <label v-for="candidate in candidates" :key="candidate.id" class="lyric-result">
          <input v-model="selected" type="radio" name="lyric-candidate" :value="candidate.id" :disabled="sending">
          <span><strong>{{ candidate.title }}</strong><span v-if="candidate.artist"> — {{ candidate.artist }}</span></span>
          <span v-if="candidate.duration !== null">{{ formatDuration(candidate.duration) }}</span>
        </label>
        <label class="lyric-result">
          <input v-model="selected" type="radio" name="lyric-candidate" value="paste" :disabled="sending">
          <strong>{{ t('pasteLyrics') }}</strong>
        </label>
      </fieldset>

      <template v-if="selected === 'paste'">
        <label :for="formId + '-paste'">{{ t('pastedLyricsHelp') }}</label>
        <textarea :id="formId + '-paste'" v-model="pasted" rows="6" maxlength="30000" required :disabled="sending"></textarea>
        <details v-if="pasted.trim()">
          <summary>{{ t('lyricsPreview') }}</summary>
          <pre class="lyric-preview">{{ pasted }}</pre>
        </details>
      </template>
      <section v-else-if="selected !== null" :aria-labelledby="formId + '-preview'">
        <h3 :id="formId + '-preview'">{{ t('lyricsPreview') }}</h3>
        <pre class="lyric-preview">{{ preview }}</pre>
      </section>

      <button class="button primary" type="submit" :disabled="sending || selected === null ||
              (selected === 'paste' ? !pasted.trim() : !preview)">
        {{ sending ? t('sending') : realign ? t('realign') : selected === 'paste' ? t('continueJob') : t('useSelectedLyrics') }}
      </button>
    </form>
    <p v-if="submitError" class="page-error" role="alert">{{ submitError }}</p>
  </dialog>
</template>

<style scoped>
.lyric-search { display: flex; gap: .5rem; margin-block: .75rem; }
.lyric-search input { flex: 1; min-width: 0; }
</style>
