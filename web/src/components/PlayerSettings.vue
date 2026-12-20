<script setup lang="ts">
import { useTemplateRef } from 'vue';
import { Settings } from '../vendor/lucide-vue.mjs';
import IconButton from './IconButton.vue';
import LanguageSelect from './LanguageSelect.vue';

const dialog = useTemplateRef<HTMLDialogElement>('settingsDialog');
</script>

<template>
  <IconButton :label="t('settings')" aria-haspopup="dialog" @click="dialog?.showModal()">
    <Settings aria-hidden="true" :size="21" />
  </IconButton>

  <dialog ref="settingsDialog" aria-labelledby="settings-title">
    <h2 id="settings-title">{{ t('settings') }}</h2>
    <LanguageSelect />
    <form class="song-dialog-actions" method="dialog">
      <button class="button" type="submit">{{ t('close') }}</button>
    </form>
  </dialog>
</template>
