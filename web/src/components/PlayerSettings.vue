<script setup lang="ts">
import { ref, useTemplateRef } from 'vue';
import { api } from '../api/client';
import { Settings } from '../vendor/lucide-vue.mjs';
import IconButton from './IconButton.vue';
import LanguageSelect from './LanguageSelect.vue';

const dialog = useTemplateRef<HTMLDialogElement>('settingsDialog');
const checking = ref(false);
const failed = ref(false);
const update = ref<Awaited<ReturnType<typeof api.checkUpdate>>>();

async function checkUpdate(): Promise<void> {
  checking.value = true;
  failed.value = false;
  update.value = undefined;
  try {
    update.value = await api.checkUpdate();
  } catch {
    failed.value = true;
  } finally {
    checking.value = false;
  }
}
</script>

<template>
  <IconButton :label="t('settings')" aria-haspopup="dialog" @click="dialog?.showModal()">
    <Settings aria-hidden="true" :size="21" />
  </IconButton>

  <dialog ref="settingsDialog" aria-labelledby="settings-title">
    <h2 id="settings-title">{{ t('settings') }}</h2>
    <LanguageSelect />
    <p><button class="button" type="button" :disabled="checking" @click="checkUpdate">
      {{ t(checking ? 'checkingUpdates' : 'checkUpdates') }}
    </button></p>
    <div role="status">
      <p v-if="failed">{{ t('updateCheckFailed') }}</p>
      <p v-else-if="update?.status === 'unconfigured'">{{ t('updateSourceMissing') }}</p>
      <p v-else-if="update?.status === 'none'">{{ t('noPublishedUpdate') }}</p>
      <p v-else-if="update?.status === 'current'">{{ t('upToDate', { version: update.current }) }}</p>
      <p v-else-if="update?.status === 'available'">
        <a :href="update.url" target="_blank" rel="noopener noreferrer">
          {{ t('viewUpdate', { version: update.latest }) }}
        </a>
      </p>
    </div>
    <form class="song-dialog-actions" method="dialog">
      <button class="button" type="submit">{{ t('close') }}</button>
    </form>
  </dialog>
</template>
