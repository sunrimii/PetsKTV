<script lang="ts">
import options from './editor';

export default options;
</script>

<template>
    <section id="lyrics-editor" class="lyrics-editor" :aria-label="t('wordTimeline')">
      <choose-lyrics-dialog ref="alignmentDialog" @aligning="realignRequested = $event" />
      <header class="editor-toolbar">
        <div class="editor-transport" role="group" :aria-label="t('editorTransport')">
          <time ref="currentTime" class="editor-current-time" :aria-label="t('playheadPosition')">0:00.000</time>
          <template v-for="direction in [-1, 1]" :key="direction">
            <button v-if="direction > 0" type="button" class="button"
                    :aria-label="playing ? t('pause') : t('play')" :title="playing ? t('pause') : t('play')" @click="togglePlayback">
              <pause v-if="playing" aria-hidden="true" :size="18"></pause>
              <play v-else aria-hidden="true" :size="18"></play>
            </button>
            <button type="button" class="button editor-step"
                    :aria-label="direction < 0 ? t('stepBackward') : t('stepForward')"
                    :title="direction < 0 ? t('stepBackwardHint') : t('stepForwardHint')"
                    :disabled="!revision" @pointerdown="startStep($event, direction)"
                    @pointerup="stopStep" @pointercancel="stopStep" @lostpointercapture="stopStep"
                    @click="$event.detail === 0 && step(direction)">
              <skip-back v-if="direction < 0" aria-hidden="true" :size="16"></skip-back>
              <skip-forward v-else aria-hidden="true" :size="16"></skip-forward>
            </button>
          </template>
          <button type="button" class="button editor-fit"
                  :disabled="!source.length" @click="fitLineAtPlayhead">
            {{ t('loopLine') }}
          </button>
          <button v-if="!autoFollow" type="button" class="button primary editor-follow"
                  :disabled="!revision" @click="returnToPlayhead">
            {{ t('resumePlayheadFollow') }}
          </button>
        </div>
        <div v-if="problem" class="editor-notice page-error" role="alert">{{ problem }}
          <button v-if="!dirty" type="button" class="button" @click="load">{{ t('reload') }}</button>
        </div>
        <div class="editor-controls">
          <p v-if="song.alignment_state === 'failed' && !aligning" class="editor-notice page-error" role="status">
            {{ t('alignmentFailed') }}
          </p>
          <button v-if="song.can_realign" class="button" type="button" :disabled="aligning || loading || saving || Boolean(drag)" @click="realign">
            {{ aligning ? t('realigning') : t('realign') }}
          </button>
          <button v-if="dirty" class="button" type="button" :disabled="saving"
                  @click="discard">{{ t('discardChanges') }}</button>
          <button class="button primary" type="button" :disabled="!dirty || saving || aligning || Boolean(drag)" @click="save">
            <save aria-hidden="true" :size="16"></save>
            {{ saving ? t('saving') : t('saveSubtitles') }}
          </button>
        </div>
      </header>
      <div class="editor-timeline" @wheel.prevent="wheelPan">
        <div class="editor-lane-labels" aria-hidden="true"><span></span><span>{{ t('upperLine') }}</span><span>{{ t('lowerLine') }}</span><span></span></div>
        <div ref="scroller" class="editor-scroll" tabindex="0"
             :aria-label="t('timelineScrollHelp')" @scroll.passive="onTimelineScroll">
          <div ref="canvas" class="editor-canvas" :style="{ width: width + 'px', '--second-width': scale + 'px', '--tick-width': minorTick * scale + 'px' }">
            <div class="editor-ruler" role="group" :aria-label="t('scrubHelp')" tabindex="0"
                 :title="t('scrubHelp')" @pointerdown="startScrub" @pointermove="moveScrub"
                 @pointerup="finishScrub" @pointercancel="finishScrub" @lostpointercapture="finishScrub"
                 @keydown.esc.stop="clearLoop">
              <div v-if="loop" class="editor-range"
                   :style="{ left: loop.start * scale + 'px', width: (loop.end - loop.start) * scale + 'px' }"></div>
              <canvas ref="waveform" class="editor-waveform" aria-hidden="true"></canvas>
              <span v-for="tick in ruler" :key="tick" class="editor-tick" :style="{ left: tick * scale + 'px' }" aria-hidden="true">{{ clock(tick, rulerInterval < 1 ? 1 : 0) }}</span>
            </div>
            <div v-for="(indices, lane) in lanes" :key="lane" class="editor-lane"
                 :title="t('boxHelp')" @pointerdown.self="startBox" @pointermove.self="moveBox"
                 @pointerup.self="finishBox" @pointercancel.self="finishBox" @lostpointercapture.self="finishBox">
              <button v-for="index in indices" :key="index" type="button" class="editor-clip"
                      :class="{ 'editor-selected': selected.has(index), 'editor-grouped': selected.size > 1 && selected.has(index), 'editor-edited': edits.has(index) }"
                      :style="clipStyle(index)" :data-clip="index" :tabindex="focusIndex === index ? 0 : -1"
                      :aria-label="word(index).text + ' ' + seconds(word(index).start_ms).toFixed(3) + t('seconds')"
                      :aria-pressed="selected.has(index)" :title="word(index).text"
                      @pointerdown="startDrag($event, index)" @pointermove="moveDrag"
                      @pointerup="finishDrag" @pointercancel="finishDrag" @lostpointercapture="finishDrag"
                      @dblclick="beginText(index)" @keydown.f2.prevent="beginText(index)"
                      @keydown.enter.prevent="seekToPosition(seconds(word(index).start_ms))">
                <span>{{ word(index).text }}</span><i data-edge="start"></i><i data-edge="end"></i>
              </button>
              <input v-if="textEdit && indices.includes(textEdit.index)" type="text" class="editor-word-text"
                     :aria-label="t('wordText')" v-model="draftText" maxlength="120" :style="clipStyle(textEdit.index)"
                     @pointerdown.stop @blur="finishText" @keydown.enter.stop="finishText"
                     @keydown.esc.stop="finishText($event, true)">
            </div>
            <div v-if="box" class="editor-box" :style="{ left: box.left + 'px', top: box.top + 'px',
                 width: box.width + 'px', height: box.height + 'px' }" aria-hidden="true"></div>
            <div ref="playhead" class="editor-playhead" aria-hidden="true"></div>
          </div>
        </div>
        <div class="editor-overview" role="group" :aria-label="t('timelineOverview')"
             @pointerdown="startOverview" @pointermove="moveOverview" @pointerup="finishOverview"
             @pointercancel="finishOverview" @lostpointercapture="finishOverview">
          <div class="editor-overview-window" :style="overviewStyle" :title="t('panOverview')">
            <span data-edge="start" :title="t('zoomLeft')"></span>
            <span data-edge="end" :title="t('zoomRight')"></span>
          </div>
        </div>
      </div>
    </section>
</template>
