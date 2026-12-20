<script setup lang="ts">
import { Search } from '../../vendor/lucide-vue.mjs';

const search = defineModel<string>({ required: true });
</script>

<template>
  <form class="library-search" role="search" :aria-label="t('searchLibrary')" @submit.prevent>
    <Search class="library-search-icon" aria-hidden="true" :size="16" />
    <input v-model="search" class="text-field" type="search" autocomplete="off" :aria-label="t('searchLibrary')"
           :placeholder="t('searchPlaceholder')">
  </form>
</template>
