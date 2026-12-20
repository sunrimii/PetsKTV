import VideoStage from '../features/playback/VideoStage.vue';
import MicrophoneChannel from '../features/playback/MicrophoneChannel.vue';
import ImportDialog from '../features/jobs/ImportDialog.vue';
import LogsDrawer from '../features/jobs/LogsDrawer.vue';
import ChooseLyricsDialog from '../features/jobs/ChooseLyricsDialog.vue';
import { defineComponent } from 'vue';
import { api } from '../api/client';
import { errorMessage } from '../api/errors';
import type { Job, LyricLine, Song } from '../api/contracts';
import { matchesSong, searchTerms } from '../features/library/search';
import AppTopbar from '../components/AppTopbar.vue';
import LibrarySearch from '../features/library/LibrarySearch.vue';
import SongCard from '../features/library/SongCard.vue';
import JobProgress from '../features/library/JobProgress.vue';
import JobCard from '../features/library/JobCard.vue';
import TransportControls from '../components/TransportControls.vue';
import QueueRow from '../features/library/QueueRow.vue';
import { t } from '../locales/i18n';
import ProcessingIcon from '../components/ProcessingIcon.vue';
import { Captions, ChevronUp, Ellipsis, GripVertical, Mic, Music2, MusicPitch, MusicPlus, Pencil, ScrollText, Speech, Trash2, Volume2, VolumeX } from '../vendor/lucide-vue.mjs';
import { setupPlayer } from '../features/playback/engine';
import LyricsEditor from '../features/lyrics/LyricsEditor.vue';

const queueKey = 'ktv-playlist-v1';
const guideVolumeKey = 'ktv-guide-volume-v1';
type Engine = ReturnType<typeof setupPlayer>;
let video: Engine['video'];
let setSong: Engine['setSong'];
let setGuide: Engine['setGuide'];
let setBackingVolume: Engine['setBackingVolume'];
let setSongAudio: Engine['setSongAudio'];
let preparePitch: Engine['preparePitch'];
let setPitch: Engine['setPitch'];
let previewLyrics: Engine['previewLyrics'];
let refreshLyrics: Engine['refreshLyrics'];
const localCaptures = new Map<string, LocalCapture>();

interface LocalCapture {
  audio: HTMLAudioElement;
  deviceId?: string;
  groupId?: string;
}
interface MicChannel {
  id: string;
  label: string;
  volume: number;
  muted: boolean;
  on: boolean;
  busy: boolean;
  error: string;
}
interface SongSelection {
  autoplay?: boolean;
  history?: boolean;
  expanded?: boolean;
}
interface PlayerRefs {
  cancelSongAction?: HTMLButtonElement;
  coverUpload?: HTMLInputElement;
  editTitle?: HTMLInputElement;
  importDialog: { open(): void };
  localMicDialog: HTMLDialogElement;
  localPicker: HTMLDialogElement;
  logsDrawer: { refreshLogs(): Promise<void>; reloadLogs(): void };
  lyricsDialog: { open(job: Job): void };
  lyricsEditor?: { dirty: boolean; saving: boolean };
  mediaContainer: HTMLElement;
  micInputs: HTMLElement;
  playerToggle?: HTMLButtonElement;
  queueScroller: HTMLElement;
  songDialog: HTMLDialogElement;
  watch: HTMLElement;
}



function micChannel(id: string, label: string, volume: number): MicChannel {
  return { id, label, volume, muted: false, on: false, busy: false, error: '' };
}

function storedQueue(): string[] {
  try {
    const value = sessionStorage.getItem(queueKey);
    const ids: unknown = value ? JSON.parse(value) : null;
    return Array.isArray(ids) ? ids.filter(id => typeof id === 'string') : [];
  } catch {
    return [];
  }
}

function storedGuideVolume() {
  try {
    const saved = sessionStorage.getItem(guideVolumeKey);
    const volume = Number(saved);
    if (saved !== null && Number.isFinite(volume) && volume >= 0 && volume <= 100) return volume;
  } catch { /* optional */ }
  return 0;
}

export default defineComponent({
  components: { VideoStage, MicrophoneChannel, ImportDialog, LogsDrawer, ChooseLyricsDialog, AppTopbar, LibrarySearch, SongCard, JobCard, JobProgress, TransportControls, QueueRow, ProcessingIcon, CaptionsIcon: Captions, ChevronUp, Ellipsis, GripVertical, LyricsEditor, Mic, Music2, MusicPitch, MusicPlus, Pencil, ScrollText, SpeechIcon: Speech, Trash2, Volume2, VolumeX },
  data: () => ({
    songs: [] as Song[],
    localMicSupported: Boolean(navigator.mediaDevices?.getUserMedia),
    localMics: [micChannel('', t('systemDefault'), 35)],
    jobs: [] as Job[],
    queueIds: storedQueue(),
    current: null as Song | null,
    queueDrag: null as { id: string; pointerId: number } | null,
    queueTarget: null as { id: string; after: boolean } | null,
    search: '',
    selecting: false,
    selectedIds: new Set<string>(),
    retryingJobs: {} as Partial<Record<string, boolean>>,
    openMenu: null as string | null,
    songAction: null as { mode: "edit"; song: Song } | { mode: "delete"; songs: Song[] } | null,
    editTitle: '',
    editArtist: '',
    coverFile: null as File | null,
    coverPreview: '',
    useOriginalCover: false,
    actionError: '',
    savingSong: false,
    watching: false,
    editingLyrics: false,
    playing: false,
    guideVolume: storedGuideVolume(),
    guideEnabled: true,
    backingVolume: 100,
    backingEnabled: true,
    editingMix: null as { guide: number; backing: number; guideEnabled: boolean; backingEnabled: boolean } | null,
    pitch: 0,
    pitchEnabled: true,
    pitchBusy: false,
    masterVolume: 100,
    masterMuted: false,
    fullscreen: false,
    notice: '',
    libraryError: '',
    logsOpen: false,
    logsTrigger: null as HTMLElement | null,
    logsJob: null as Job | null,
    noticeTimer: undefined as ReturnType<typeof setTimeout> | undefined,
    libraryRefresh: null as Promise<void> | null,
    libraryPending: false,
    events: null as EventSource | null,
    playAttempt: 0,
  }),

  computed: {
    dom(): PlayerRefs { return this.$refs as unknown as PlayerRefs; },
    availableLocalMics() { return this.localMics.filter(mic => !mic.on && !mic.busy && !mic.error); },
    editingWithGuide() { return this.watching && this.editingLyrics && Boolean(this.current?.guide); },
    effectiveGuideVolume() { return this.editingMix?.guide ?? this.guideVolume; },
    effectiveBackingVolume() { return this.editingMix?.backing ?? this.backingVolume; },
    effectiveGuideEnabled() { return this.editingMix?.guideEnabled ?? this.guideEnabled; },
    effectiveBackingEnabled() { return this.editingMix?.backingEnabled ?? this.backingEnabled; },
    pitchLabel() {
      return this.pitch === 0 ? t('originalPitch') : `${this.pitch > 0 ? '+' : ''}${this.pitch}${t('semitones')}`;
    },
    searchTerms() {
      return searchTerms(this.search);
    },
    filteredSongCards(): { song: Song; job?: Job }[] {
      return this.songs.filter(this.matchesSearch).map(song => ({ song, job: this.jobsById.get(song.id) }));
    },
    selectedSongs(): Song[] {
      return this.songs.filter(song => !song.preview && this.selectedIds.has(song.id));
    },
    jobsById(): Map<string, Job> { return new Map(this.jobs.map(job => [job.id, job])); },
    filteredJobs(): Job[] {
      const playable = new Set(this.songs.map(song => song.id));
      return this.jobs.filter(job => !playable.has(job.id) && this.matchesSearch(job));
    },
    currentJob(): Job | undefined {
      return this.current ? this.jobsById.get(this.current.id) : undefined;
    },
    currentJobPending(): boolean {
      return this.currentJob?.state === 'queued' || this.currentJob?.state === 'running';
    },
    subtitlesProcessing(): boolean {
      const state = this.current?.alignment_state;
      return (!this.current?.lyrics && this.currentJobPending) || state === 'queued' || state === 'running';
    },
    guideButtonLabel(): string {
      if (this.current?.guide) return t('guideVolume');
      if (this.currentJob?.state === 'awaiting_lyrics') return t('guideWaitingForLyrics');
      if (this.currentJob?.state === 'failed') return t('guideProcessingFailed');
      return t('guideProcessing');
    },
    lyricsButtonLabel(): string {
      if (this.current?.lyrics) return this.watching && this.editingLyrics ? t('hideSubtitleEditor') : t('editSubtitles');
      if (this.currentJob?.state === 'awaiting_lyrics') return t('chooseLyrics');
      if (this.currentJob?.state === 'failed') return t('subtitleProcessingFailed');
      return t('subtitleProcessing');
    },
    canOpenLyrics(): boolean {
      return Boolean(this.current?.lyrics) || this.currentJob?.state === 'awaiting_lyrics';
    },
    queue(): Song[] {
      const remaining = new Map(this.songs.map(song => [song.id, song]));
      const ordered: Song[] = [];
      for (const id of this.queueIds) {
        const song = remaining.get(id);
        if (song) {
          ordered.push(song);
          remaining.delete(id);
        }
      }
      return [...ordered, ...remaining.values()];
    },
  },

  watch: {
    search() { this.selectedIds.clear(); },
    editingWithGuide(editing: boolean) {
      this.editingMix = editing ? { guide: 100, backing: 0, guideEnabled: true, backingEnabled: true } : null;
      this.applyGuide();
      void this.applyBacking();
    },
  },

  async mounted() {
    ({ video, setSong, setGuide, setBackingVolume, setSongAudio, preparePitch, setPitch, previewLyrics, refreshLyrics } = setupPlayer());
    this.applyGuide();
    this.syncMasterVolume();
    video.addEventListener('volumechange', this.syncMasterVolume);
    video.addEventListener('pitcherror', this.pitchFailed);
    video.addEventListener('play', () => { this.playing = true; });
    video.addEventListener('pause', () => { this.playing = false; });
    video.addEventListener('ended', () => {
      this.playing = false;
      if (this.editingLyrics) return;
      this.step(1);
    });
    window.addEventListener('popstate', this.restoreLocation);
    document.addEventListener('fullscreenchange', this.syncFullscreen);
    document.addEventListener('keydown', this.handleSpace);
    document.addEventListener('click', this.dismissSongMenu);
    await this.refresh();
    this.restoreLocation();
    window.addEventListener('pagehide', this.leavePage);
    navigator.mediaDevices?.addEventListener('devicechange', this.refreshLocalMicDevices);
    this.events = new EventSource('/api/events');
    this.events.addEventListener('sync', () => {
      this.refresh();
      if (this.logsOpen) this.dom.logsDrawer.reloadLogs();
    });
    this.events.addEventListener('logs-cleared', () => {
      if (this.logsOpen) this.dom.logsDrawer.reloadLogs();
    });
    this.events.addEventListener('library', () => this.refresh());
    this.events.addEventListener('logs', () => {
      if (this.logsOpen) this.dom.logsDrawer.refreshLogs();
    });
  },

  beforeUnmount() {
    window.removeEventListener('popstate', this.restoreLocation);
    document.removeEventListener('fullscreenchange', this.syncFullscreen);
    document.removeEventListener('keydown', this.handleSpace);
    document.removeEventListener('click', this.dismissSongMenu);
    this.resetCover();
    video.removeEventListener('volumechange', this.syncMasterVolume);
    video.removeEventListener('pitcherror', this.pitchFailed);
    window.removeEventListener('pagehide', this.leavePage);
    navigator.mediaDevices?.removeEventListener('devicechange', this.refreshLocalMicDevices);
    this.leavePage();
    this.events?.close();
    clearTimeout(this.noticeTimer);
  },

  methods: {
    leavePage() {
      this.stopLocalMics();
      video?.pause();
    },

    async openLocalPicker() {
      await this.refreshLocalMicDevices();
      if (this.dom.localMicDialog.open) this.dom.localPicker.showModal();
    },
    openLocalMic() {
      this.dom.localMicDialog.showModal();
      this.refreshLocalMicDevices();
    },
    async refreshLocalMicDevices() {
      if (!this.localMicSupported) return;
      try {
        const devices = (await navigator.mediaDevices.enumerateDevices()).filter(device =>
          device.kind === 'audioinput' && device.deviceId &&
          device.deviceId !== 'default' && device.deviceId !== 'communications');
        const defaultMic = this.localMics.find(mic => mic.id === '');
        const defaultCapture = localCaptures.get('');
        const sameGroup = devices.filter(device => defaultCapture?.groupId && device.groupId === defaultCapture.groupId);
        const defaultDeviceId = devices.some(device => device.deviceId === defaultCapture?.deviceId)
          ? defaultCapture?.deviceId : sameGroup.length === 1 ? sameGroup[0]?.deviceId : null;
        const rows = devices.filter(device => device.deviceId !== defaultDeviceId).map((device, index) =>
          this.localMics.find(mic => mic.id === device.deviceId) ??
          micChannel(device.deviceId, device.label || t('audioInput') + (index + 1), 35));
        for (const mic of this.localMics) {
          if (localCaptures.has(mic.id) && !rows.includes(mic)) rows.push(mic);
        }
        if (!rows.length) rows.push(defaultMic ?? micChannel('', t('systemDefault'), 35));
        this.localMics = rows;
      } catch { /* Keep the last known device list. */ }
    },
    async startLocalMic(mic: MicChannel) {
      if (!this.localMicSupported || localCaptures.has(mic.id)) return;
      const audio = new Audio();
      const capture: LocalCapture = { audio };
      localCaptures.set(mic.id, capture);
      mic.error = '';
      mic.busy = true;
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: mic.id ? { deviceId: { exact: mic.id } } : true,
        });
        if (localCaptures.get(mic.id) !== capture) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        audio.srcObject = stream;
        const track = stream.getAudioTracks()[0];
        if (!track) throw new Error("No microphone track was returned.");
        ({ deviceId: capture.deviceId, groupId: capture.groupId } = track.getSettings());
        if (!mic.id && track.label) mic.label = track.label;
        track.addEventListener('ended', () => {
          if (localCaptures.get(mic.id) !== capture) return;
          this.stopLocalMic(mic);
          mic.error = t('deviceDisconnected');
        });
        this.dom.micInputs.append(audio);
        this.syncLocalMicVolume(mic);
        this.refreshLocalMicDevices();
        await audio.play();
        if (localCaptures.get(mic.id) === capture) mic.on = true;
      } catch (error) {
        if (localCaptures.get(mic.id) !== capture) return;
        this.stopLocalMic(mic);
        mic.error = error instanceof DOMException && error.name === 'NotAllowedError' ? t('allowMic') :
          t('inputUnavailable');
      } finally {
        if (localCaptures.get(mic.id) === capture) mic.busy = false;
      }
    },
    stopLocalMic(mic: MicChannel) {
      const capture = localCaptures.get(mic.id);
      if (!capture) return;
      localCaptures.delete(mic.id);
      const { audio } = capture;
      if (audio.srcObject instanceof MediaStream) audio.srcObject.getTracks().forEach(track => track.stop());
      audio.pause();
      audio.srcObject = null;
      audio.remove();
      mic.on = false;
      mic.busy = false;
      if (!mic.id) mic.label = t('systemDefault');
    },
    stopLocalMics() {
      for (const mic of this.localMics) this.stopLocalMic(mic);
    },
    syncLocalMicVolume(mic: MicChannel) {
      const audio = localCaptures.get(mic.id)?.audio;
      if (!audio) return;
      audio.volume = (mic.volume / 100) * video.volume;
      audio.muted = mic.muted || video.muted;
    },
    setMicLevel(mic: MicChannel, { volume = mic.volume, muted = mic.muted }: { volume?: number; muted?: boolean }) {
      mic.volume = volume;
      mic.muted = muted;
      this.syncLocalMicVolume(mic);
    },
    previewSubtitles(id: string, rows: LyricLine[]) {
      if (this.current?.id === id) previewLyrics(rows, this.current.offset ?? 0);
    },
    matchesSearch(item: Pick<Song, "title" | "artist">) {
      return matchesSong(item, this.searchTerms);
    },
    togglePlayback() {
      if (!this.current) return;
      const attempt = ++this.playAttempt;
      if (video.paused) this.playWhenReady(attempt);
      else video.pause();
    },
    clickVideo() {
      if (!video.controls) this.togglePlayback();
    },
    handleSpace(event: KeyboardEvent) {
      if (event.code !== 'Space' || event.defaultPrevented || event.isComposing || !this.current
          || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (event.composedPath().some(node => node instanceof HTMLElement && (
        node.isContentEditable || node.matches('input, textarea, select, button, a, dialog, [role="button"], [role="slider"], media-play-button, media-mute-button, media-fullscreen-button, media-time-slider, media-volume-slider')
      ))) return;
      event.preventDefault();
      if (!event.repeat) this.togglePlayback();
    },
    syncMasterVolume() {
      this.masterMuted = video.muted;
      this.masterVolume = Math.round(video.volume * 100);
      for (const mic of this.localMics) this.syncLocalMicVolume(mic);
    },
    changeMasterVolume(event: Event) {
      if (!(event.target instanceof HTMLInputElement)) return;
      video.volume = Number(event.target.value) / 100;
    },
    toggleMasterMute() {
      video.muted = !video.muted;
    },
    syncFullscreen() {
      this.fullscreen = document.fullscreenElement === this.dom.mediaContainer;
      if (this.fullscreen) this.watching = true;
    },
    refresh() {
      this.libraryPending = true;
      this.libraryRefresh ??= this.refreshLibrary();
      return this.libraryRefresh;
    },
    async refreshLibrary() {
      try {
        while (this.libraryPending) {
          this.libraryPending = false;
          await this.fetchLibrary();
        }
      } finally {
        this.libraryRefresh = null;
      }
    },
    async fetchLibrary() {
      try {
        const data = await api.library();
        this.songs = data.songs;
        if (this.selecting) this.selectedIds = new Set(this.selectedSongs.map(song => song.id));
        this.jobs = data.jobs;
        if (this.current) {
          const id = this.current.id;
          const item = this.songs.find(song => song.id === id);
          if (!item) this.clearCurrentSong();
          else this.updateCurrentSong(item);
        }
        this.libraryError = '';
      } catch (error) {
        this.libraryError = errorMessage(error);
      }
    },

    restoreLocation() {
      const params = new URLSearchParams(location.search);
      const id = params.get('song');
      if (!id) {
        this.watching = false;
        return;
      }
      const song = this.songs.find(item => item.id === id);
      if (song) this.selectSong(song, { autoplay: false, history: false });
    },

    home() {
      const url = new URL(location.href);
      if (url.searchParams.has('song')) {
        url.searchParams.delete('song');
        history.pushState(null, '', url);
      }
      this.watching = false;
    },

    updateCurrentSong(song: Song) {
      if (this.current?.id !== song.id) return;
      if (this.current.accompaniment !== song.accompaniment) {
        const time = video.currentTime;
        const playing = !video.paused && !video.ended;
        this.current = song;
        setSong(song);
        if (time) video.currentTime = time;
        if (playing) this.playWhenReady(++this.playAttempt);
        return;
      }
      if (this.current.poster !== song.poster) video.poster = song.poster;
      if (this.current.guide !== song.guide || this.current.backing_audio !== song.backing_audio) setSongAudio(song);
      if (this.current.lyrics !== song.lyrics && !this.editingLyrics) refreshLyrics(song);
      this.current = song;
    },
    changeGuideVolume(event: Event) {
      if (!(event.target instanceof HTMLInputElement)) return;
      const volume = event.target.valueAsNumber;
      if (this.editingMix) {
        this.editingMix.guide = volume;
      } else {
        this.guideVolume = volume;
        try { sessionStorage.setItem(guideVolumeKey, String(volume)); } catch { /* optional */ }
      }
      this.applyGuide();
    },
    applyGuide() {
      setGuide(this.effectiveGuideEnabled, this.effectiveGuideVolume / 100);
    },
    toggleGuide() {
      if (this.editingMix) this.editingMix.guideEnabled = !this.editingMix.guideEnabled;
      else this.guideEnabled = !this.guideEnabled;
      this.applyGuide();
    },
    changeBackingVolume(event: Event) {
      if (!(event.target instanceof HTMLInputElement)) return;
      const volume = event.target.valueAsNumber;
      if (this.editingMix) this.editingMix.backing = volume;
      else this.backingVolume = volume;
      void this.applyBacking();
    },
    toggleBacking() {
      if (this.editingMix) this.editingMix.backingEnabled = !this.editingMix.backingEnabled;
      else this.backingEnabled = !this.backingEnabled;
      void this.applyBacking();
    },
    async applyBacking() {
      const editingMix = this.editingMix;
      const volume = this.effectiveBackingVolume;
      const enabled = this.effectiveBackingEnabled;
      try {
        await setBackingVolume(enabled ? volume / 100 : 0);
      } catch (error) {
        if (this.editingMix !== editingMix || this.effectiveBackingVolume !== volume || this.effectiveBackingEnabled !== enabled) return;
        console.warn('Accompaniment volume unavailable:', error);
        if (editingMix) {
          editingMix.backing = 100;
          editingMix.backingEnabled = true;
        } else {
          this.backingVolume = 100;
          this.backingEnabled = true;
        }
        this.showNotice(t('backingVolumeUnavailable'));
      }
    },
    changePitch(value: number) {
      if (!Number.isInteger(value) || value < -6 || value > 6) return;
      this.pitch = value;
      void this.applyPitch();
    },
    togglePitch() {
      this.pitchEnabled = !this.pitchEnabled;
      void this.applyPitch();
    },
    async applyPitch() {
      if (this.pitchBusy) return;
      this.pitchBusy = true;
      try {
        if (this.pitchEnabled && this.pitch !== 0) await preparePitch();
        setPitch(this.pitchEnabled ? this.pitch : 0);
      } catch (error) {
        console.warn('Pitch adjustment unavailable:', error);
        this.pitchEnabled = false;
        this.showNotice(t('pitchUnavailable'));
      } finally {
        this.pitchBusy = false;
      }
    },
    pitchFailed() {
      this.pitchEnabled = false;
      this.showNotice(t('pitchReset'));
    },
    clearCurrentSong() {
      this.playAttempt++;
      this.current = null;
      this.playing = false;
      this.home();
      setSongAudio(null);
      video.removeAttribute('src');
      video.removeAttribute('poster');
      video.load();
    },

    async toggleWatch() {
      if (this.watching) {
        if (this.fullscreen) {
          try {
            await document.exitFullscreen();
          } catch {
            return;
          }
        }
        this.home();
        this.$nextTick(() => this.dom.playerToggle?.focus({ preventScroll: true }));
      } else if (this.current) {
        this.selectSong(this.current, { autoplay: false });
      }
    },

    rememberSong(song: Song) {
      if (this.queueIds.includes(song.id)) return;
      this.queueIds.push(song.id);
      this.saveQueue();
    },
    saveQueue() {
      try { sessionStorage.setItem(queueKey, JSON.stringify(this.queueIds)); } catch { /* optional */ }
    },
    moveQueue(id: string, target: string, after: boolean) {
      if (id === target) return;
      const order = this.queue.map(song => song.id).filter(item => item !== id);
      const index = order.indexOf(target);
      if (index < 0) return;
      order.splice(index + Number(after), 0, id);
      this.queueIds = order;
      this.saveQueue();
    },
    moveQueueByKey(event: KeyboardEvent, id: string) {
      if (!['ArrowUp', 'ArrowDown'].includes(event.key)) return;
      event.preventDefault();
      const down = event.key === 'ArrowDown';
      const index = this.queue.findIndex(song => song.id === id);
      const target = this.queue[index + (down ? 1 : -1)];
      if (!target) return;
      const handle = event.currentTarget;
      this.moveQueue(id, target.id, down);
      if (handle instanceof HTMLElement) this.$nextTick(() => handle.focus({ preventScroll: true }));
    },
    startQueueDrag(event: PointerEvent, id: string) {
      if (event.button !== 0 || this.queueDrag || this.queue.length < 2) return;
      if (!(event.currentTarget instanceof HTMLElement)) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      this.queueDrag = { id, pointerId: event.pointerId };
    },
    updateQueueDrag(event: PointerEvent) {
      if (this.queueDrag?.pointerId !== event.pointerId) return;
      const queue = this.dom.queueScroller;
      const scroller = queue.scrollHeight > queue.clientHeight ? queue : this.dom.watch;
      const box = scroller.getBoundingClientRect();
      if (box.left <= event.clientX && event.clientX <= box.right) {
        if (event.clientY < box.top + 35) scroller.scrollTop -= 16;
        else if (event.clientY > box.bottom - 35) scroller.scrollTop += 16;
      }
      const row = document.elementFromPoint(event.clientX, event.clientY)?.closest('[data-queue-id]');
      if (!(row instanceof HTMLElement)) {
        this.queueTarget = null;
        return;
      }
      const id = row.dataset.queueId;
      this.queueTarget = id && id !== this.queueDrag.id
        ? { id, after: event.clientY > row.getBoundingClientRect().top + row.offsetHeight / 2 } : null;
    },
    endQueueDrag(event: PointerEvent) {
      if (this.queueDrag?.pointerId !== event.pointerId) return;
      if (event.type === 'pointerup') {
        this.updateQueueDrag(event);
        if (this.queueTarget) this.moveQueue(this.queueDrag.id, this.queueTarget.id, this.queueTarget.after);
      }
      this.queueDrag = null;
      this.queueTarget = null;
    },

    selectSong(song: Song, options: SongSelection = {}) {
      if (this.current?.id !== song.id) {
        const editor = this.dom.lyricsEditor;
        if (editor?.saving ||
            (editor?.dirty && !window.confirm(t('discardOnSwitch')))) return;
      }
      const { autoplay = true, history: push = true, expanded = true } = options;
      const attempt = ++this.playAttempt;
      const opening = expanded && !this.watching;
      this.rememberSong(song);
      if (this.current?.id !== song.id) {
        this.editingLyrics = false;
        this.current = song;
        setSong(song);
      } else if (video.ended) {
        video.currentTime = 0;
      }
      this.watching = expanded;
      if (push && expanded) {
        const url = new URL(location.href);
        url.searchParams.set('song', song.id);
        if (url.href !== location.href) history.pushState(null, '', url);
      }
      if (autoplay) this.$nextTick(() => this.playWhenReady(attempt));
      if (opening) this.$nextTick(() => this.dom.watch.focus({ preventScroll: true }));
    },

    playWhenReady(attempt: number, retry = true) {
      if (this.playAttempt !== attempt) return;
      video.play().catch(error => {
        if (this.playAttempt !== attempt) return;
        if (error.name === 'AbortError' && retry && video.currentTime === 0) {
          // The browser can interrupt play while the newly selected source is loading.
          const playAgain = () => this.playWhenReady(attempt, false);
          if (video.readyState >= HTMLMediaElement.HAVE_FUTURE_DATA) playAgain();
          else video.addEventListener('canplay', playAgain, { once: true });
        } else if (error.name !== 'AbortError') {
          this.showNotice(t('autoplayBlocked'));
        }
      });
    },

    neighbor(direction: number) {
      const index = this.queue.findIndex(song => song.id === this.current?.id);
      if (index === -1) return direction > 0 ? this.queue[0] : null;
      return this.queue[index + direction];
    },

    canStep(direction: number) { return Boolean(this.neighbor(direction)); },
    step(direction: number) {
      const next = this.neighbor(direction);
      if (next) this.selectSong(next, { expanded: this.watching });
    },

    openLogs(job: Job | null, trigger: EventTarget | null) {
      this.logsJob = job;
      this.logsTrigger = trigger instanceof HTMLElement ? trigger : null;
      this.logsOpen = true;
    },
    closeLogs() {
      this.logsOpen = false;
      this.logsTrigger?.focus({ preventScroll: true });
      this.logsTrigger = null;
    },

    async openCurrentLyrics() {
      if (this.current?.lyrics) {
        if (!this.watching) {
          await this.toggleWatch();
          this.editingLyrics = this.watching;
        } else {
          this.editingLyrics = !this.editingLyrics;
        }
      } else if (this.currentJob?.state === 'awaiting_lyrics') {
        this.openLyrics(this.currentJob);
      }
    },
    openLyrics(job: Job) { this.dom.lyricsDialog.open(job); },

    async retryJob(job: Job) {
      if (this.retryingJobs[job.id]) return;
      this.retryingJobs[job.id] = true;
      try {
        await api.retryJob(job.id);
        await this.refresh();
      } catch (error) {
        this.showNotice(errorMessage(error));
      } finally {
        delete this.retryingJobs[job.id];
      }
    },

    async lyricsSubmitted() {
      this.showNotice(t('lyricsReceived'));
      await this.refresh();
    },

    openImport() { this.dom.importDialog.open(); },
    async sourceImported(job: Job) {
      await this.refresh();
      this.showNotice(job.state === 'ready' ? t('alreadyImported') : t('importAdded'));
    },

    closeMenuFromKeyboard(event: KeyboardEvent) {
      this.openMenu = null;
      if (event.currentTarget instanceof HTMLElement) {
        event.currentTarget.querySelector<HTMLElement>('button')?.focus();
      }
    },
    changePitchFromInput(event: Event) {
      if (event.target instanceof HTMLInputElement) this.changePitch(event.target.valueAsNumber);
    },
    dismissSongMenu(event: Event) {
      if (!(event.target instanceof Element) || !event.target.closest('.song-menu')) this.openMenu = null;
    },
    setSelection(song?: Song) {
      this.selecting = Boolean(song);
      this.selectedIds = new Set(song ? [song.id] : []);
      this.openMenu = null;
    },
    chooseCard(song: Song) {
      if (!this.selecting) return this.selectSong(song);
      if (song.preview) return;
      if (!this.selectedIds.delete(song.id)) this.selectedIds.add(song.id);
    },
    confirmDelete(songs: Song[]) {
      if (!songs.length) return;
      this.openMenu = null;
      this.songAction = { mode: 'delete', songs };
      this.actionError = '';
      this.dom.songDialog.showModal();
      this.$nextTick(() => this.dom.cancelSongAction?.focus());
    },
    openSongAction(song: Song) {
      this.openMenu = null;
      this.songAction = { song, mode: 'edit' };
      this.editTitle = song.title;
      this.editArtist = song.artist;
      this.actionError = '';
      this.dom.songDialog.showModal();
      this.$nextTick(() => this.dom.editTitle?.focus());
    },
    resetCover() {
      if (this.coverPreview) URL.revokeObjectURL(this.coverPreview);
      this.coverPreview = '';
      this.coverFile = null;
      this.useOriginalCover = false;
    },
    restoreOriginalCover() {
      this.resetCover();
      if (this.dom.coverUpload) this.dom.coverUpload.value = '';
      this.useOriginalCover = true;
      this.actionError = '';
    },
    chooseCover(event: Event) {
      this.resetCover();
      this.actionError = '';
      if (!(event.target instanceof HTMLInputElement)) return;
      const file = event.target.files?.[0];
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        event.target.value = '';
        this.actionError = t('coverTooLarge');
        return;
      }
      this.coverFile = file;
      this.coverPreview = URL.createObjectURL(file);
    },
    async deleteSong(song: Song) {
      const playback = this.current?.id === song.id
        ? { time: video.currentTime, playing: !video.paused } : null;
      if (playback) {
        this.playAttempt++;
        setSongAudio(null);
        video.removeAttribute('src');
        video.load();
      }
      try {
        await api.removeSong(song.id);
        this.songs = this.songs.filter(item => item.id !== song.id);
        this.selectedIds.delete(song.id);
        this.queueIds = this.queueIds.filter(id => id !== song.id);
        this.saveQueue();
        if (this.current?.id === song.id) this.clearCurrentSong();
      } catch (error) {
        if (playback && this.current?.id === song.id) {
          setSong(this.current);
          video.currentTime = playback.time;
          if (playback.playing) this.playWhenReady(++this.playAttempt);
        }
        throw error;
      }
    },
    async submitSongAction() {
      const action = this.songAction;
      if (!action || this.savingSong) return;
      this.savingSong = true;
      this.actionError = '';
      try {
        if (action.mode === 'delete') {
          const failed: Song[] = [];
          for (const song of action.songs) {
            try {
              await this.deleteSong(song);
            } catch (error) {
              failed.push(song);
              this.actionError ||= errorMessage(error);
            }
          }
          if (failed.length) {
            action.songs = failed;
            return;
          }
          if (this.selecting) this.setSelection();
          this.showNotice(t('movedToTrash'));
        } else {
          const form = new FormData();
          form.set('title', this.editTitle);
          form.set('artist', this.editArtist);
          if (this.coverFile) form.set('poster', this.coverFile);
          if (this.useOriginalCover) form.set('use_original', 'true');
          const updated = await api.songDetails(action.song.id, form);
          this.songs = this.songs.map(item => item.id === action.song.id ? updated : item);
          this.updateCurrentSong(updated);
          this.showNotice(t('songSaved'));
        }
        this.dom.songDialog.close();
      } catch (error) {
        this.actionError = errorMessage(error);
      } finally {
        this.savingSong = false;
      }
    },

    showNotice(message: string) {
      this.notice = message;
      clearTimeout(this.noticeTimer);
      this.noticeTimer = setTimeout(() => { this.notice = ''; }, 2200);
    },

  },
});
