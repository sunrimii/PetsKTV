import { defineComponent, markRaw, type PropType } from 'vue';
import { api } from '../../api/client';
import type { LyricLine, Song } from '../../api/contracts';
import { errorMessage } from '../../api/errors';
import { audioPeaks } from './waveform';
import { t } from '../../locales/i18n';
import ChooseLyricsDialog from '../jobs/ChooseLyricsDialog.vue';
import { Pause, Play, Save, SkipBack, SkipForward } from '../../vendor/lucide-vue.mjs';

const clamp = (value: number, min: number, max: number) => Math.min(Math.max(value, min), max);
const overviewGripWidth = 28;
const maxScale = 800;
type Word = { line: number; word: number; start_ms: number; end_ms: number; text: string };
type Range = { start: number; end: number };
type SelectionBox = { id: number; x: number; y: number; left: number; top: number; width: number; height: number;
  clips: { index: number; left: number; right: number; top: number; bottom: number }[] };
type WordDrag = { id: number; index: number; edge: string; base: Word; x: number; scroll: number; moved: boolean;
  group: Map<number, Word>; minDelta: number; maxDelta: number };
type OverviewDrag = { id: number; x: number; edge: string; start: number; span: number; secondsPerPixel: number };

interface EditorRefs {
  alignmentDialog: InstanceType<typeof ChooseLyricsDialog>;
  currentTime: HTMLElement;
  playhead: HTMLElement;
  scroller: HTMLElement;
  canvas: HTMLElement;
  waveform: HTMLCanvasElement;
}

function clock(seconds: number, precision = 0) {
  const ms = Math.round(Math.max(0, seconds) * 1000);
  const whole = Math.floor(ms / 1000);
  const fraction = precision ? '.' + String(ms % 1000).padStart(3, '0').slice(0, precision) : '';
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}${fraction}`;
}

export default defineComponent({
  components: { ChooseLyricsDialog, Pause, Play, Save, SkipBack, SkipForward },
  props: { song: { type: Object as PropType<Song>, required: true }, visible: Boolean },
  emits: { preview: (_id: string, _rows: LyricLine[]) => true },
  data: () => ({
    source: [] as Word[], edits: new Map<number, Word>(), revision: '', duration: 0, cursor: 0, scale: 140,
    selected: new Set<number>(),
    textEdit: null as { index: number; text: string } | null,
    draftText: '',
    drag: null as WordDrag | null,
    box: null as SelectionBox | null,
    loop: null as Range | null,
    loopSeek: null as Range | null,
    scrub: null as number | null,
    overviewDrag: null as OverviewDrag | null,
    viewportWidth: 0, scrollLeft: 0,
    viewportObserver: null as ResizeObserver | null,
    keyStepTime: undefined as number | undefined,
    stepDelay: undefined as number | undefined,
    stepRepeat: undefined as number | undefined,
    cursorFrame: 0,
    previewFrame: 0,
    request: null as AbortController | null,
    waveformRequest: null as AbortController | null,
    waveform: null as ReturnType<typeof audioPeaks> | null,
    playing: false,
    autoFollow: true,
    loading: false, saving: false, problem: '', realignRequested: false,
  }),
  computed: {
    dom(): EditorRefs { return this.$refs as unknown as EditorRefs; },
    media(): HTMLVideoElement {
      const video = document.getElementById('video');
      if (!(video instanceof HTMLVideoElement)) throw new Error('Player video is unavailable.');
      return video;
    },
    dirty() { return this.edits.size > 0; },
    aligning() { return this.realignRequested || (this.song.alignment_state === 'queued' || this.song.alignment_state === 'running'); },
    offset() { return this.song.offset || 0; },
    endMs() { return Math.round(this.duration * 1000) + this.offset; },
    width() { return Math.ceil(this.duration * this.scale); },
    rulerInterval() {
      return [.1, .2, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find(tick => tick * this.scale >= 64) || 1200;
    },
    lanes() {
      const lanes: [number[], number[]] = [[], []];
      this.source.forEach((word, index) => lanes[word.line % 2 === 0 ? 0 : 1].push(index));
      return lanes;
    },
    ruler() {
      const interval = this.rulerInterval;
      return Array.from({ length: Math.floor(this.duration / interval) + 1 }, (_, i) => i * interval);
    },
    minorTick() {
      return this.rulerInterval / 5;
    },
    viewSpan() { return Math.min(this.duration, this.viewportWidth / this.scale); },
    viewStart() { return clamp(this.scrollLeft / this.scale, 0, this.duration - this.viewSpan); },
    overviewStyle() {
      if (!this.duration) return { left: '0', width: '100%' };
      const grip = overviewGripWidth;
      const start = this.viewStart / this.duration;
      const span = this.viewSpan / this.duration;
      return { left: `calc(${start * 100}% - ${start * grip}px)`,
        width: `calc(${span * 100}% + ${(1 - span) * grip}px)` };
    },
    focusIndex() { return this.selected.values().next().value ?? 0; },
  },
  watch: {
    'song.lyrics'() {
      const ownRequest = this.realignRequested;
      this.realignRequested = false;
      if (this.dirty && !ownRequest) {
        this.problem = t('subtitlesReplaced');
      } else {
        this.load();
      }
    },
    'song.alignment_state'(state: Song['alignment_state']) {
      if (state === 'failed') this.realignRequested = false;
    },
    visible(on: boolean) {
      if (!on) {
        this.clearLoop();
        this.box = this.scrub = this.overviewDrag = this.drag = null;
        this.stopStep();
        this.finishText();
        cancelAnimationFrame(this.cursorFrame);
        return;
      }
      this.syncCursor();
      this.cursorFrame = requestAnimationFrame(this.animateCursor);
      if (!this.revision) this.load();
      else if (this.autoFollow) this.scrollToTime(this.cursor);
      this.loadWaveform();
    },
    scale() {
      this.$nextTick(() => {
        this.drawCursor();
        this.syncViewport();
      });
    },
    draftText(text: string) {
      if (this.textEdit && text.trim()) this.replaceText(this.textEdit.index, text);
    },
  },
  mounted() {
    for (const event of ['timeupdate', 'seeking', 'loadedmetadata']) this.media.addEventListener(event, this.syncCursor);
    this.media.addEventListener('seeked', this.resumePlayback);
    this.media.addEventListener('ended', this.repeatAtEnd);
    for (const event of ['play', 'pause', 'ended']) this.media.addEventListener(event, this.syncPlaying);
    this.syncPlaying();
    this.syncCursor();
    this.viewportObserver = new ResizeObserver(this.syncViewport);
    this.viewportObserver.observe(this.dom.scroller);
    document.addEventListener('keydown', this.stepKey, true);
    window.addEventListener('blur', this.stopStep);
    window.addEventListener('beforeunload', this.warnOnUnload);
    if (this.visible) {
      this.cursorFrame = requestAnimationFrame(this.animateCursor);
      this.load();
      this.loadWaveform();
    }
  },
  beforeUnmount() {
    this.viewportObserver?.disconnect();
    this.stopStep();
    document.removeEventListener('keydown', this.stepKey, true);
    window.removeEventListener('blur', this.stopStep);
    this.clearLoop();
    this.waveformRequest?.abort();
    this.request?.abort();
    cancelAnimationFrame(this.previewFrame);
    cancelAnimationFrame(this.cursorFrame);
    for (const event of ['timeupdate', 'seeking', 'loadedmetadata']) this.media.removeEventListener(event, this.syncCursor);
    this.media.removeEventListener('seeked', this.resumePlayback);
    this.media.removeEventListener('ended', this.repeatAtEnd);
    for (const event of ['play', 'pause', 'ended']) this.media.removeEventListener(event, this.syncPlaying);
    window.removeEventListener('beforeunload', this.warnOnUnload);
  },
  methods: {
    discard() {
      if (window.confirm(t('discardSubtitles'))) this.load();
    },
    realign() {
      if (this.aligning || this.saving || this.loading || this.drag || !this.song.can_realign) return;
      this.finishText();
      this.problem = '';
      this.dom.alignmentDialog.open(this.song, true);
    },
    warnOnUnload(event: BeforeUnloadEvent) { if (this.dirty) event.preventDefault(); },
    syncPlaying() { this.playing = !this.media.paused && !this.media.ended; },
    togglePlayback() {
      if (this.media.paused) this.playMedia();
      else {
        this.loopSeek = null;
        this.media.pause();
      }
    },
    step(direction: number, from?: number) {
      const time = clamp(Math.round((from ?? this.media.currentTime) * 1000 + direction * 10) / 1000, 0, this.seekLimit());
      this.media.pause();
      this.seekToPosition(time);
      const scroller = this.dom.scroller;
      const x = this.media.currentTime * this.scale;
      if (x < scroller.scrollLeft || x >= scroller.scrollLeft + scroller.clientWidth) {
        this.scrollToTime(this.media.currentTime);
      }
      return time;
    },
    stepKey(event: KeyboardEvent) {
      if (!this.visible || !this.revision || event.isComposing || event.defaultPrevented ||
          event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
          !['ArrowLeft', 'ArrowRight'].includes(event.key) ||
          document.querySelector('dialog[open]') ||
          (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable], [role="slider"], media-time-slider, media-volume-slider'))) return;
      event.preventDefault();
      event.stopPropagation();
      this.keyStepTime = this.step(event.key === 'ArrowLeft' ? -1 : 1,
        event.repeat ? this.keyStepTime : undefined);
    },
    startStep(event: PointerEvent, direction: number) {
      if (!event.isPrimary || event.button !== 0) return;
      if (!(event.currentTarget instanceof HTMLElement)) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      this.stopStep();
      let time = this.step(direction);
      const repeat = () => { time = this.step(direction, time); };
      this.stepDelay = setTimeout(() => {
        repeat();
        this.stepRepeat = setInterval(repeat, 55);
      }, 350);
    },
    stopStep() {
      clearTimeout(this.stepDelay);
      clearInterval(this.stepRepeat);
    },
    syncCursor(event?: Event) {
      this.cursor = this.media.currentTime;
      if (event?.type === 'seeking') this.cancelLoopOutside(this.cursor);
      if (!this.media.paused) this.repeatAtEnd();
      this.drawCursor();
    },
    drawCursor() {
      const time = this.media.currentTime;
      const x = time * this.scale;
      const label = clock(time, 3);
      if (this.dom.currentTime.textContent !== label) this.dom.currentTime.textContent = label;
      this.dom.playhead.style.transform = `translateX(${x}px)`;
      this.followPlayhead(x);
    },
    followPlayhead(x: number) {
      if (!this.autoFollow || !this.visible || this.media.paused || this.drag || this.box ||
          this.overviewDrag || this.scrub !== null) return;
      const scroller = this.dom.scroller;
      const width = scroller.clientWidth;
      if (!width || (x >= scroller.scrollLeft && x < scroller.scrollLeft + width)) return;
      const left = clamp(x - width * .28, 0, scroller.scrollWidth - width);
      if (Math.abs(left - scroller.scrollLeft) >= 1) this.positionTimeline(left);
    },
    fitLineAtPlayhead() {
      if (!this.source.length || !this.duration || !this.viewportWidth) return;
      const time = this.media.currentTime;
      const lines = new Map<number, Range>();
      for (let index = 0; index < this.source.length; index++) {
        const word = this.word(index);
        const start = this.seconds(word.start_ms);
        const end = this.seconds(word.end_ms);
        const line = lines.get(word.line);
        lines.set(word.line, { start: Math.min(line?.start ?? start, start), end: Math.max(line?.end ?? end, end) });
      }
      let closest;
      let nearestDistance = Infinity;
      for (const line of lines.values()) {
        const distance = Math.max(line.start - time, time - line.end, 0);
        if (distance < nearestDistance) {
          closest = line;
          nearestDistance = distance;
        }
        if (distance === 0) break;
      }
      if (!closest) return;
      const start = clamp(closest.start, 0, this.seekLimit());
      const end = clamp(closest.end, start, this.seekLimit());
      if (end <= start) return;
      const length = end - start;
      const span = Math.min(this.duration, Math.max(length / .84, this.viewportWidth / maxScale));
      this.showViewport(clamp(start - (span - length) / 2, 0, this.duration - span), span);
      this.setLoop({ start, end });
    },
    animateCursor() {
      if (!this.visible) return;
      if (!this.media.paused) this.repeatAtEnd();
      this.drawCursor();
      this.cursorFrame = requestAnimationFrame(this.animateCursor);
    },
    repeatAtEnd() {
      if (!this.visible || !this.loop || this.box || this.scrub !== null || this.media.seeking) return;
      if (this.media.currentTime >= this.loop.end) this.playLoop();
    },
    cancelLoopOutside(time: number) {
      // A native seek can round the loop's start to the nearest media timestamp.
      if (this.loop && (time < this.loop.start - .000001 || time >= this.loop.end)) this.clearLoop();
    },
    clearLoop() {
      if (this.loop) this.media.playbackRate = 1;
      this.loop = null;
      this.loopSeek = null;
    },
    setLoop(range: Range) {
      this.loop = range;
      this.media.playbackRate = .25;
      this.playLoop();
    },
    playLoop() {
      if (!this.loop) return;
      this.loopSeek = this.loop;
      this.seek(this.loop.start);
      if (!this.media.seeking) this.loopSeek = null;
      this.playMedia();
    },
    resumePlayback() {
      const loop = this.loopSeek;
      this.loopSeek = null;
      if (this.visible && loop && loop === this.loop && this.media.paused && Math.abs(this.media.currentTime - loop.start) < .05) {
        this.playMedia();
      }
    },
    playMedia() {
      this.media.play().catch(error => {
        if (error.name !== 'AbortError') this.problem = t('cannotPlay');
      });
    },
    async loadWaveform() {
      if (this.waveform || this.waveformRequest || !window.OfflineAudioContext) return;
      const request = new AbortController();
      this.waveformRequest = request;
      try {
        const audioContext = new OfflineAudioContext(1, 1, 22050);
        for (const url of new Set([this.song.guide, this.song.backing_audio].filter((url): url is string => Boolean(url)))) {
          try {
            const response = await fetch(url, { signal: request.signal });
            if (!response.ok) continue;
            const buffer = await audioContext.decodeAudioData(await response.arrayBuffer());
            if (request.signal.aborted) return;
            this.waveform = audioPeaks(buffer);
            this.drawWaveform();
            return;
          } catch {
            if (request.signal.aborted) return;
          }
        }
      } finally {
        this.waveformRequest = null;
      }
    },
    drawWaveform() {
      if (!this.visible || !this.waveform || !this.viewportWidth) return;
      const canvas = this.dom.waveform;
      const width = this.viewportWidth;
      const height = canvas.clientHeight;
      const ratio = window.devicePixelRatio || 1;
      const pixelWidth = Math.round(width * ratio);
      const pixelHeight = Math.round(height * ratio);
      if (!pixelHeight) return;
      if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
      if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
      canvas.style.width = `${width}px`;
      canvas.style.transform = `translateX(${this.scrollLeft}px)`;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = '#d6af825e';
      const { peaks, binsPerSecond } = this.waveform;
      const binsPerPixel = binsPerSecond / this.scale;
      for (let x = 0; x < width; x++) {
        const start = Math.floor((this.scrollLeft + x) * binsPerPixel);
        if (start >= peaks.length) break;
        const end = Math.min(peaks.length, Math.ceil((this.scrollLeft + x + 1) * binsPerPixel));
        let peak = 0;
        for (let bin = start; bin < end; bin++) peak = Math.max(peak, peaks[bin] ?? 0);
        const amplitude = Math.max(.4, Math.sqrt(peak) * height / 2);
        ctx.fillRect(x, height / 2 - amplitude, 1, amplitude * 2);
      }
    },
    queuePreview() {
      if (this.previewFrame) return;
      this.previewFrame = requestAnimationFrame(() => {
        this.previewFrame = 0;
        const rows: { words: Word[] }[] = [];
        this.source.forEach((_, index) => {
          const word = this.word(index);
          (rows[word.line] ||= { words: [] }).words.push(word);
        });
        this.$emit('preview', this.song.id, rows);
      });
    },
    async load() {
      if (this.loading) return;
      this.loading = true;
      this.problem = '';
      const request = new AbortController();
      this.request = request;
      try {
        const data = await api.lyrics(this.song.id, request.signal);
        if (request.signal.aborted) return;
        const reloading = Boolean(this.revision);
        this.source = data.lines.flatMap((row, line) => (row.words || []).map((entry, word) => ({ ...entry, line, word })));
        this.duration = Math.max(Number.isFinite(this.media.duration) ? this.media.duration : 0,
          (Number(data.duration_ms) || 0) / 1000, ...this.source.map(row => (row.end_ms - this.offset) / 1000), 1);
        this.revision = data.revision;
        this.edits.clear();
        const nearest = this.source.findIndex(word => word.end_ms > this.cursor * 1000 + this.offset);
        this.box = this.drag = null;
        this.selected = new Set(this.source.length ? [nearest < 0 ? this.source.length - 1 : nearest] : []);
        this.textEdit = null;
        if (this.autoFollow) this.scrollToTime(this.cursor);
        if (reloading) this.queuePreview();
      } catch (error) {
        if (!request.signal.aborted) this.problem = errorMessage(error);
      } finally {
        this.loading = false;
      }
    },
    word(index: number): Word {
      const word = this.edits.get(index) ?? this.source[index];
      if (!word) throw new RangeError(`Invalid subtitle word index: ${index}`);
      return word;
    },
    seconds(ms: number) { return (ms - this.offset) / 1000; },
    clock,
    clipStyle(index: number) {
      const word = this.word(index);
      return {
        left: `${Math.max(0, this.seconds(word.start_ms) * this.scale)}px`,
        width: `${Math.max(1, (word.end_ms - word.start_ms) / 1000 * this.scale)}px`,
      };
    },
    seek(seconds: number) {
      this.media.currentTime = clamp(seconds, 0, this.seekLimit());
      this.syncCursor();
    },
    seekLimit() { return Number.isFinite(this.media.duration) ? this.media.duration : this.duration; },
    timelineTime(clientX: number) {
      const x = clientX - this.dom.canvas.getBoundingClientRect().left;
      return clamp(x / this.scale, 0, this.seekLimit());
    },
    startScrub(event: PointerEvent) {
      if (!event.isPrimary || event.button !== 0 || !this.revision) return;
      this.clearLoop();
      this.scrub = event.pointerId;
      if (!(event.currentTarget instanceof HTMLElement)) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      this.moveScrub(event);
    },
    moveScrub(event: PointerEvent) {
      if (event.pointerId === this.scrub) this.seekToPosition(this.timelineTime(event.clientX));
    },
    finishScrub(event: PointerEvent) {
      if (event.pointerId !== this.scrub) return;
      if (event.type === 'pointerup') this.moveScrub(event);
      this.scrub = null;
    },
    startBox(event: PointerEvent) {
      if (!event.isPrimary || event.button !== 0 || !this.revision || this.drag || this.saving || this.aligning) return;
      if (!(event.currentTarget instanceof HTMLElement)) return;
      const canvas = this.dom.canvas;
      const rect = canvas.getBoundingClientRect();
      const x = event.clientX - rect.left, y = event.clientY - rect.top;
      const clips = Array.from(canvas.querySelectorAll<HTMLElement>('[data-clip]'), element => {
        const clip = element.getBoundingClientRect();
        return { index: Number(element.dataset.clip), left: clip.left - rect.left, right: clip.right - rect.left,
          top: clip.top - rect.top, bottom: clip.bottom - rect.top };
      });
      this.box = { id: event.pointerId, x, y, left: x, top: y, width: 0, height: 0, clips: markRaw(clips) };
      this.selected.clear();
      event.currentTarget.setPointerCapture(event.pointerId);
    },
    moveBox(event: PointerEvent) {
      const box = this.box;
      if (!box || event.pointerId !== box.id) return;
      const canvas = this.dom.canvas.getBoundingClientRect();
      const x = event.clientX - canvas.left, y = event.clientY - canvas.top;
      box.left = Math.min(x, box.x);
      box.top = Math.min(y, box.y);
      box.width = Math.abs(x - box.x);
      box.height = Math.abs(y - box.y);
      const { left, top, width, height } = box;
      this.selected = new Set(box.clips.filter(clip =>
        clip.right >= left && clip.left <= left + width &&
        clip.bottom >= top && clip.top <= top + height).map(clip => clip.index));
    },
    finishBox(event: PointerEvent) {
      if (event.pointerId !== this.box?.id) return;
      if (event.type === 'pointerup') this.moveBox(event);
      this.box = null;
    },
    scrollToTime(seconds: number, anchor = .28) {
      this.$nextTick(() => {
        const scroller = this.dom.scroller;
        if (scroller) this.positionTimeline(seconds * this.scale - scroller.clientWidth * anchor);
      });
    },
    positionTimeline(left: number) {
      this.dom.scroller.scrollLeft = left;
      // Record programmatic scrolling before its deferred scroll event fires.
      this.syncViewport();
    },
    onTimelineScroll() {
      if (this.visible && !this.media.paused && this.dom.scroller.scrollLeft !== this.scrollLeft) {
        this.autoFollow = false;
      }
      this.syncViewport();
    },
    returnToPlayhead() {
      this.autoFollow = true;
      this.scrollToTime(this.media.currentTime);
    },
    syncViewport() {
      const scroller = this.dom.scroller;
      if (!scroller.clientWidth) return;
      this.viewportWidth = scroller.clientWidth;
      this.scrollLeft = scroller.scrollLeft;
      this.drawWaveform();
    },
    wheelPan(event: WheelEvent) {
      if (this.drag || this.box || this.overviewDrag || this.scrub !== null) return;
      const scroller = this.dom.scroller;
      const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
      scroller.scrollLeft += delta * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? scroller.clientWidth : 1);
      this.onTimelineScroll();
    },
    startOverview(event: PointerEvent) {
      if (!event.isPrimary || event.button !== 0 || !this.duration) return;
      if (!(event.currentTarget instanceof HTMLElement)) return;
      const rect = event.currentTarget.getBoundingClientRect();
      const secondsPerPixel = this.duration / Math.max(1, rect.width - overviewGripWidth);
      const span = this.viewSpan;
      const edge = (event.target instanceof HTMLElement && event.target.dataset.edge) || 'move';
      let start = this.viewStart;
      if (event.target === event.currentTarget) {
        start = clamp((event.clientX - rect.left - overviewGripWidth / 2) * secondsPerPixel - span / 2, 0, this.duration - span);
        if (!this.media.paused && start !== this.viewStart) this.autoFollow = false;
        this.showViewport(start, span);
      }
      this.overviewDrag = { id: event.pointerId, x: event.clientX, edge, start, span, secondsPerPixel };
      if (!(event.currentTarget instanceof HTMLElement)) return;
      event.currentTarget.setPointerCapture(event.pointerId);
    },
    moveOverview(event: PointerEvent) {
      const drag = this.overviewDrag;
      if (event.pointerId !== drag?.id) return;
      const delta = (event.clientX - drag.x) * drag.secondsPerPixel;
      if (delta && !this.media.paused) this.autoFollow = false;
      const end = drag.start + drag.span;
      const minSpan = Math.min(this.duration, this.viewportWidth / maxScale);
      if (drag.edge === 'start') {
        const start = clamp(drag.start + delta, 0, end - minSpan);
        this.showViewport(start, end - start);
      } else if (drag.edge === 'end') {
        this.showViewport(drag.start, clamp(end + delta, drag.start + minSpan, this.duration) - drag.start);
      } else {
        this.showViewport(clamp(drag.start + delta, 0, this.duration - drag.span), drag.span);
      }
    },
    finishOverview(event: PointerEvent) {
      if (event.pointerId !== this.overviewDrag?.id) return;
      if (event.type === 'pointerup') this.moveOverview(event);
      this.overviewDrag = null;
    },
    showViewport(start: number, span: number) {
      const scale = this.viewportWidth / span;
      this.scale = scale;
      this.$nextTick(() => {
        this.positionTimeline(start * scale);
      });
    },
    seekToPosition(time: number) {
      this.loopSeek = null;
      this.cancelLoopOutside(time);
      this.seek(time);
    },
    beginText(index: number) {
      if (this.aligning) return;
      if (this.saving || this.textEdit?.index === index) return;
      this.selected = new Set([index]);
      const text = this.word(index).text;
      this.textEdit = { index, text };
      this.draftText = text;
      this.$nextTick(() => {
        const field = this.dom.scroller.querySelector<HTMLInputElement>('.editor-word-text');
        field?.focus({ preventScroll: true });
        field?.select();
      });
    },
    finishText(event?: Event, cancel = false) {
      if (!this.textEdit || (event instanceof KeyboardEvent && event.isComposing)) return;
      const { index, text } = this.textEdit;
      this.replaceText(index, cancel || !this.draftText.trim() ? text : this.draftText);
      this.textEdit = null;
      if (event?.type === 'keydown') {
        this.$nextTick(() => this.dom.scroller.querySelector<HTMLElement>(`[data-clip="${index}"]`)?.focus({ preventScroll: true }));
      }
    },
    replaceText(index: number, text: string) {
      const word = this.word(index);
      if (word.text !== text) this.updateWord(index, { ...word, text });
    },
    updateWord(index: number, changed: Word) {
      const original = this.source[index];
      if (!original) return;
      if (changed.start_ms === original.start_ms && changed.end_ms === original.end_ms && changed.text === original.text) {
        this.edits.delete(index);
      } else {
        this.edits.set(index, changed);
      }
      this.queuePreview();
    },
    edit(index: number, edge: string, value: number, base: Word) {
      if (edge === 'start') {
        const previous = index > 0 ? this.word(index - 1).end_ms : this.offset;
        const min = Math.max(0, Math.min(base.start_ms, previous));
        this.updateWord(index, { ...base, start_ms: clamp(value, min, base.end_ms - 1) });
      } else {
        const next = index + 1 < this.source.length ? this.word(index + 1).start_ms : this.endMs;
        const max = Math.min(this.endMs, Math.max(base.end_ms, next));
        this.updateWord(index, { ...base, end_ms: clamp(value, base.start_ms + 1, max) });
      }
    },
    startDrag(event: PointerEvent, index: number) {
      if (this.aligning) return;
      if (event.button !== 0 || this.saving) return;
      const element = event.currentTarget;
      if (!(element instanceof HTMLElement)) return;
      if (!event.isPrimary || this.box || this.drag) return;
      if (!this.selected.has(index)) this.selected = new Set([index]);
      const rect = element.getBoundingClientRect();
      let edge = 'move';
      if (this.selected.size === 1) {
        if (event.target instanceof HTMLElement) edge = event.target.dataset.edge || 'move';
        if (edge === 'move' && rect.width < 18) edge = event.clientX < rect.x + rect.width / 2 ? 'start' : 'end';
      }
      // Intersect the allowed offsets of every selected run before moving any words.
      const group = new Map<number, Word>();
      let minDelta = -Infinity, maxDelta = Infinity;
      for (const i of this.selected) {
        const word = this.word(i);
        group.set(i, word);
        if (!this.selected.has(i - 1)) {
          const previous = i ? this.word(i - 1).end_ms : this.offset;
          minDelta = Math.max(minDelta, Math.min(0, Math.max(0, previous) - word.start_ms));
        }
        if (!this.selected.has(i + 1)) {
          const next = i + 1 < this.source.length ? this.word(i + 1).start_ms : this.endMs;
          maxDelta = Math.min(maxDelta, Math.max(0, Math.min(next, this.endMs) - word.end_ms));
        }
      }
      this.drag = { id: event.pointerId, index, edge, base: this.word(index), x: event.clientX,
        scroll: this.dom.scroller.scrollLeft, moved: false, group, minDelta, maxDelta };
      element.focus({ preventScroll: true });
      element.setPointerCapture(event.pointerId);
    },
    moveDrag(event: PointerEvent) {
      const drag = this.drag;
      if (!drag || drag.id !== event.pointerId) return;
      const pixels = event.clientX - drag.x + this.dom.scroller.scrollLeft - drag.scroll;
      if (!drag.moved && Math.abs(pixels) < 2) return;
      drag.moved = true;
      const delta = Math.round(pixels * 1000 / this.scale);
      if (drag.edge === 'move') {
        const shift = clamp(delta, drag.minDelta, drag.maxDelta);
        for (const [index, word] of drag.group) {
          this.updateWord(index, { ...word, start_ms: word.start_ms + shift, end_ms: word.end_ms + shift });
        }
        return;
      }
      const initial = drag.edge === 'end' ? drag.base.end_ms : drag.base.start_ms;
      this.edit(drag.index, drag.edge, initial + delta, drag.base);
    },
    finishDrag(event: PointerEvent) {
      const drag = this.drag;
      if (!drag || drag.id !== event.pointerId) return;
      if (event.type === 'pointerup') this.moveDrag(event);
      if (event.type === 'pointerup' && !drag.moved) this.seekToPosition(this.seconds(drag.base.start_ms));
      this.drag = null;
    },
    async save() {
      if (!this.dirty || this.saving || this.drag || this.aligning) return;
      this.saving = true;
      this.problem = '';
      const changes = [...this.edits].map(([index, { line, word, start_ms, end_ms, text }]) =>
        ({ line, word, start_ms, end_ms, ...(text === this.source[index]?.text ? {} : { text }) }));
      try {
        const data = await api.saveLyrics(this.song.id, this.revision, changes);
        this.source = this.source.map((word, index) => this.edits.get(index) ?? word);
        this.edits.clear();
        this.revision = data.revision;
      } catch (error) {
        this.problem = errorMessage(error);
      } finally {
        this.saving = false;
      }
    },
  },
});
