<script setup lang="ts">
import { currentLocale, setLocale, t } from '../locales/i18n';
function changeLanguage(event: Event): void {
  if (event.target instanceof HTMLSelectElement) setLocale(event.target.value);
}
</script>

<template>
  <label class="language-select">
    <span>{{ t('language') }}</span>
    <select class="button" :aria-label="t('language')" :value="currentLocale"
            @change="changeLanguage">
      <option value="en">English</option>
      <option value="zh-Hant" lang="zh-Hant">{{ t('traditionalChinese') }}</option>
      <option value="zh-Hans" lang="zh-Hans">简体中文</option>
    </select>
  </label>
</template>
