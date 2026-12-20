<script lang="ts">
import options from './playerPage';

export default options;
</script>

<template>
  <div class="shell" v-cloak>
    <app-topbar :watching="watching" @collapse="toggleWatch">
        <button class="icon-button" type="button" @click="openImport" :aria-label="t('addSong')" :title="t('addSong')">
          <music-plus aria-hidden="true" :size="21"></music-plus>
        </button>
        <button class="icon-button" :class="{ 'local-mic-active': localMics.some(mic => mic.on) }"
                type="button" @click="openLocalMic" :aria-label="t('audioInputs')" :title="t('audioInputs')" aria-haspopup="dialog">
          <mic aria-hidden="true" :size="21"></mic>
        </button>
        <button class="icon-button" type="button" @click="logsOpen ? closeLogs() : openLogs(null, $event.currentTarget)"
                :aria-label="t('systemLog')" :title="t('systemLog')" aria-controls="logs-drawer" :aria-expanded="logsOpen">
          <scroll-text aria-hidden="true" :size="19"></scroll-text>
        </button>
    </app-topbar>

    <main class="content">
      <div :inert="watching" :aria-hidden="watching">
        <p v-if="libraryError" class="page-error" role="status">{{ libraryError }}</p>
        <section class="library" aria-labelledby="library-title">
          <header class="library-heading">
            <h1 id="library-title">{{ t('library') }}</h1>
            <button v-if="selecting" class="button" type="button" @click="setSelection()">{{ t('cancel') }}</button>
            <library-search v-model="search"></library-search>
          </header>
          <p v-if="!songs.length && !jobs.length && !libraryError" class="empty">{{ t('emptyLibrary') }}</p>
          <p v-else-if="searchTerms.length && !filteredSongCards.length && !filteredJobs.length" class="empty" role="status">{{ t('noMatches') }}</p>
          <div v-if="selecting" class="selection-actions">
            <button class="button danger-button" type="button" :disabled="!selectedSongs.length"
                    @click="confirmDelete(selectedSongs)">{{ t('deleteSelected', { count: selectedSongs.length }) }}</button>
          </div>
          <div class="song-grid">
            <job-card v-for="job in filteredJobs" :key="job.id" :job="job" :retrying="retryingJobs[job.id]"
                      @lyrics="openLyrics(job)"
                      @retry="retryJob(job)" />
            <song-card v-for="{ song, job } in filteredSongCards" :key="song.id" :song="song"
                       :selecting="selecting" :selected="selectedIds.has(song.id)" :disabled="selecting && song.preview"
                       @select="chooseCard(song)">
              <template #actions>
                <input v-if="selecting && !song.preview" type="checkbox" class="song-checkbox"
                       :checked="selectedIds.has(song.id)" :aria-label="song.title" @change="chooseCard(song)">
                <div v-else-if="!song.preview" class="song-menu" :class="{ 'song-menu-open': openMenu === song.id }"
                     @keydown.esc.stop="closeMenuFromKeyboard">
                  <button class="icon-button song-menu-trigger" type="button" :aria-label="t('songOptions') + song.title"
                          :aria-expanded="openMenu === song.id" @click="openMenu = openMenu === song.id ? null : song.id">
                    <ellipsis aria-hidden="true" :size="20"></ellipsis>
                  </button>
                  <div v-if="openMenu === song.id" class="song-menu-options" role="group" :aria-label="t('songActions')">
                    <button type="button" @click="setSelection(song)">
                      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="3" y="3" width="18" height="18" rx="3" /><path d="m7 12 3 3 7-7" />
                      </svg>
                      {{ t('multiSelect') }}
                    </button>
                    <button type="button" @click="openSongAction(song)"><pencil aria-hidden="true" :size="16"></pencil> {{ t('edit') }}</button>
                    <button class="danger-text" type="button" @click="confirmDelete([song])"><trash2 aria-hidden="true" :size="16"></trash2> {{ t('delete') }}</button>
                  </div>
                </div>

              </template>
              <template #progress>
                <job-progress v-if="job" :job="job" :retrying="retryingJobs[song.id]"
                              @lyrics="openLyrics(job)" @retry="retryJob(job)" />
              </template>
            </song-card>
          </div>
        </section>
      </div>
    </main>

    <video-player class="player-session">
      <media-container ref="mediaContainer" class="media-session" :aria-label="t('player')">
        <section ref="watch" class="watch" :class="{ 'watch-expanded': watching }" :inert="!watching" tabindex="-1"
                 :aria-hidden="!watching" :aria-label="t('videoDisplay')">
          <div class="watch-inner" :class="{ 'watch-editing': editingLyrics }">
            <div class="watch-main">
              <video-stage :fullscreen="fullscreen" :song="current" :editing="editingLyrics" @video-click="clickVideo" />
            </div>
            <aside ref="queueScroller" class="watch-queue" aria-labelledby="queue-title">
              <h2 id="queue-title">{{ t('queue') }}</h2>
              <ol class="queue-list">
                <queue-row :song="song" :active="current?.id === song.id" @select="selectSong(song)" v-for="song in queue" :key="song.id" :data-queue-id="song.id"
                    :class="{ 'queue-dragging': queueDrag?.id === song.id,
                              'queue-before': queueTarget?.id === song.id && !queueTarget.after,
                              'queue-after': queueTarget?.id === song.id && queueTarget.after }">
                  <template #before><button v-if="queue.length > 1" class="queue-grip icon-button" type="button"
                          :aria-label="t('reorderSong') + song.title" :title="t('reorderHelp')"
                          @keydown="moveQueueByKey($event, song.id)" @pointerdown="startQueueDrag($event, song.id)"
                          @pointermove="updateQueueDrag" @pointerup="endQueueDrag"
                          @pointercancel="endQueueDrag" @lostpointercapture="endQueueDrag">
                    <grip-vertical aria-hidden="true" :size="18"></grip-vertical>
                  </button>
                  </template>
                </queue-row>
              </ol>
            </aside>
            <lyrics-editor v-if="current?.lyrics" v-show="editingLyrics" ref="lyricsEditor" :key="current.id"
                           :song="current" :visible="watching && editingLyrics" @preview="previewSubtitles"></lyrics-editor>
          </div>
        </section>

        <footer v-if="current" class="player-bar" :aria-label="t('transport')">
          <button ref="playerToggle" class="bar-hitarea" type="button" @click="toggleWatch"
                  :aria-label="watching ? t('collapsePlayer') : t('expandPlayer')" :aria-expanded="watching"></button>
          <media-time-slider class="bar-slider bar-timeline" :label="t('playbackProgress')" thumb-alignment="edge">
            <media-slider-track>
              <media-slider-buffer></media-slider-buffer>
              <media-slider-fill></media-slider-fill>
            </media-slider-track>
            <media-slider-thumb></media-slider-thumb>
            <media-slider-preview class="timeline-preview" aria-hidden="true">
              <media-slider-value type="pointer"></media-slider-value>
            </media-slider-preview>
          </media-time-slider>
          <transport-controls :playing="playing" :previous-disabled="!canStep(-1)" :next-disabled="!canStep(1)"
                              @previous="step(-1)" @toggle="togglePlayback" @next="step(1)">
            <div class="bar-time">
              <media-time type="current"></media-time><span aria-hidden="true">/</span><media-time type="duration"></media-time>
            </div>
          </transport-controls>
          <div class="bar-track">
            <img v-if="current.poster" :src="current.poster" alt="">
            <span><strong>{{ current.title }}</strong><small>{{ current.artist }}</small></span>
          </div>
          <div class="bar-tools">
            <div class="bar-control" role="group" :aria-label="t('masterVolume')">
              <button class="icon-button bar-icon" type="button" :aria-label="t('masterVolume')"
                      :aria-pressed="!masterMuted" aria-controls="master-volume"
                      :title="masterMuted ? t('unmuteMaster') : t('muteMaster')" @click="toggleMasterMute">
                <volume-x v-if="masterMuted" aria-hidden="true" :size="17"></volume-x>
                <volume2 v-else aria-hidden="true" :size="17"></volume2>
              </button>
              <input id="master-volume" type="range" class="bar-volume" min="0" max="100" :value="masterVolume" :disabled="masterMuted"
                     :style="{ '--volume-fill': masterVolume + '%' }"
                     :aria-label="t('masterVolume')" :aria-valuetext="masterVolume + '%'" @input="changeMasterVolume">
            </div>
            <div v-if="current.guide || currentJob?.separate_vocals" class="bar-control" role="group" :aria-label="t('guide')">
              <button class="icon-button bar-icon" type="button" :aria-label="guideButtonLabel"
                      :aria-pressed="Boolean(current.guide) && effectiveGuideEnabled"
                      :aria-controls="current.guide ? 'guide-volume' : undefined"
                      :disabled="!current.guide" :title="guideButtonLabel" @click="toggleGuide">
                <processing-icon :busy="!current.guide && currentJobPending">
                  <speech-icon :size="18"></speech-icon>
                </processing-icon>
              </button>
              <input v-if="current.guide" id="guide-volume" type="range" class="bar-volume" min="0" max="100" :value="effectiveGuideVolume"
                     :disabled="!effectiveGuideEnabled"
                     :style="{ '--volume-fill': effectiveGuideVolume + '%' }"
                     :aria-label="t('guideVolume')" :aria-valuetext="effectiveGuideVolume + '%'" @input="changeGuideVolume">
            </div>
            <div class="bar-control" role="group" :aria-label="t('backingVolume')">
              <button class="icon-button bar-icon" type="button" :aria-label="t('backingVolume')"
                      :aria-pressed="effectiveBackingEnabled" aria-controls="backing-volume"
                      :title="t('backingVolume')" @click="toggleBacking">
                <music2 aria-hidden="true" :size="18"></music2>
              </button>
              <input id="backing-volume" type="range" class="bar-volume" :disabled="!effectiveBackingEnabled"
                     min="0" max="100" :value="effectiveBackingVolume" :style="{ '--volume-fill': effectiveBackingVolume + '%' }"
                     :aria-label="t('backingVolume')" :aria-valuetext="effectiveBackingVolume + '%'" @input="changeBackingVolume">
            </div>
            <div class="bar-control" role="group" :aria-label="t('pitch')">
              <button class="icon-button bar-icon" type="button" :aria-label="t('pitch')"
                      :aria-pressed="pitchEnabled" aria-controls="pitch-adjustment"
                      :title="t('pitch')" @click="togglePitch">
                <music-pitch aria-hidden="true" :size="18"></music-pitch>
              </button>
              <input id="pitch-adjustment" type="range" class="bar-volume pitch-slider" min="-6" max="6" step="1" :value="pitch" :disabled="!pitchEnabled"
                     :style="{ '--volume-fill': (pitch + 6) / 12 * 100 + '%' }"
                     :aria-label="t('pitchAdjustment')" :aria-valuetext="pitchLabel" :title="pitchLabel"
                     @input="changePitchFromInput">
            </div>
            <div v-if="current.lyrics || currentJob?.generate_subtitles" class="bar-control">
              <button class="icon-button bar-icon" type="button"
                      :aria-label="lyricsButtonLabel" :title="lyricsButtonLabel" :disabled="!canOpenLyrics"
                      :aria-pressed="current.lyrics ? watching && editingLyrics : undefined"
                      :aria-controls="current.lyrics ? 'lyrics-editor' : undefined" @click="openCurrentLyrics">
                <processing-icon :busy="subtitlesProcessing">
                  <captions-icon :size="18"></captions-icon>
                </processing-icon>
              </button>
            </div>
            <span class="bar-chevron"><chevron-up aria-hidden="true" :size="20"></chevron-up></span>
          </div>
        </footer>
        <media-hotkey keys="m" action="toggleMuted"></media-hotkey>
        <media-hotkey keys="f" action="toggleFullscreen"></media-hotkey>
        <media-status-announcer class="visually-hidden"></media-status-announcer>
      </media-container>
    </video-player>
    <audio id="guide-audio" preload="metadata" hidden></audio>
    <audio id="backing-audio" preload="metadata" hidden></audio>
    <div ref="micInputs" hidden></div>
    <dialog ref="localMicDialog" class="local-mic-dialog" aria-labelledby="local-mic-title">
      <div class="song-dialog-form">
        <h2 id="local-mic-title">{{ t('audioInputs') }}</h2>
          <section class="mic-channel-list" aria-labelledby="local-input-title">
            <h3 id="local-input-title">{{ t('localInputs') }}</h3>
            <p v-if="!localMicSupported">{{ t('localSecureHelp') }}</p>
            <microphone-channel v-for="mic in localMics.filter(m => m.on || m.busy || m.error)" :key="mic.id"
                                :label="mic.label" :volume="mic.volume" :muted="mic.muted"
                                @volume="setMicLevel(mic, { volume: $event })"
                                @mute="setMicLevel(mic, { muted: !mic.muted })">
              <template #actions>
                <button v-if="mic.on || mic.busy" class="button" type="button" @click="stopLocalMic(mic); mic.error = ''; refreshLocalMicDevices()">
                  {{ mic.on ? t('stop') : t('cancel') }}
                </button>
                <button v-else class="button" type="button" @click="startLocalMic(mic)">{{ t('retry') }}</button>
              </template>
              <p v-if="mic.error" class="page-error" role="status">{{ mic.error }}</p>
            </microphone-channel>
            <button class="button" type="button" :disabled="!localMicSupported" @click="openLocalPicker" :aria-label="t('addLocalInput')">+</button>
          </section>
        <form class="local-mic-actions" method="dialog">
          <button class="button" type="submit">{{ t('close') }}</button>
        </form>
      </div>
    </dialog>

    <dialog ref="localPicker" class="local-mic-dialog" aria-labelledby="local-picker-title">
      <div class="song-dialog-form">
        <h2 id="local-picker-title">{{ t('chooseLocalInput') }}</h2>
        <p>{{ t('localBroadcastHelp') }}</p>
        <button class="button" type="button" v-for="mic in availableLocalMics" :key="mic.id"
                @click="dom.localPicker.close(); startLocalMic(mic)">{{ mic.label }}</button>
        <p v-if="!availableLocalMics.length">{{ t('noLocalInputs') }}</p>
        <form method="dialog"><button class="button" type="submit">{{ t('cancel') }}</button></form>
      </div>
    </dialog>

    <p class="toast" v-if="notice" role="status">{{ notice }}</p>

    <import-dialog ref="importDialog" @imported="sourceImported" />

    <dialog ref="songDialog" aria-labelledby="song-dialog-title" @close="resetCover(); songAction = null"
            @cancel="savingSong && $event.preventDefault()">
      <form v-if="songAction" class="song-dialog-form" @submit.prevent="submitSongAction">
        <h2 id="song-dialog-title">{{ songAction.mode === 'edit' ? t('editSong') : t('deleteQuestion') }}</h2>
        <template v-if="songAction.mode === 'edit'">
          <label>{{ t('songTitle') }}
            <input ref="editTitle" v-model.trim="editTitle" class="text-field" type="text"
                   maxlength="150" required :disabled="savingSong">
          </label>
          <label>{{ t('artist') }}
            <input v-model.trim="editArtist" class="text-field" type="text" maxlength="150" :disabled="savingSong">
          </label>
          <div class="cover-controls">
            <img class="cover-preview" :src="coverPreview || (useOriginalCover ? songAction.song.original_poster : songAction.song.poster)" :alt="t('coverPreview')">
            <button class="button" type="button" :aria-pressed="useOriginalCover" :disabled="savingSong"
                    @click="restoreOriginalCover">{{ t('useYoutubeCover') }}</button>
          </div>
          <label>{{ t('uploadCover') }}
            <input ref="coverUpload" type="file" accept="image/jpeg,image/png,image/webp" :disabled="savingSong" @change="chooseCover">
          </label>
        </template>
        <p v-else-if="songAction.songs.length === 1">{{ t('deleteHelp', { title: songAction.songs[0]?.title ?? '' }) }}</p>
        <template v-else>
          <p>{{ t('deleteManyHelp', { count: songAction.songs.length }) }}</p>
          <ul class="delete-list">
            <li v-for="song in songAction.songs" :key="song.id">{{ song.artist ? song.artist + ' — ' : '' }}{{ song.title }}</li>
          </ul>
        </template>
        <p v-if="actionError" class="page-error" role="status">{{ actionError }}</p>
        <div class="song-dialog-actions">
          <button ref="cancelSongAction" class="button" type="button" :disabled="savingSong" @click="dom.songDialog.close()">{{ t('cancel') }}</button>
          <button class="button" :class="songAction.mode === 'edit' ? 'primary' : 'danger-button'" type="submit"
                  :disabled="savingSong || (songAction.mode === 'edit' && !editTitle)">
            {{ savingSong ? t('working') : songAction.mode === 'edit' ? t('save') : t('deleteSong') }}
          </button>
        </div>
      </form>
    </dialog>

    <logs-drawer ref="logsDrawer" :open="logsOpen" :job="logsJob" @close="closeLogs" />

    <choose-lyrics-dialog ref="lyricsDialog" @saved="lyricsSubmitted" />
  </div>
</template>
