import { t } from '../../locales/i18n';
import { load, JSON_SCHEMA } from 'js-yaml';
import { z } from 'zod';
import { lyricsDocument, type LyricLine, type Song } from '../../api/contracts';
import { attachSubtitleWindow } from './subtitleWindow';

interface RenderedWord {
  element: HTMLSpanElement;
  start: number;
  end: number;
}
interface RenderedLine {
  words: RenderedWord[];
  start: number;
  end: number;
  row: number;
  show: number;
  hide: number;
}
interface SoundTouchEngine {
  pitchSemitones: number;
  inputBuffer: { putSamples(samples: Float32Array, offset: number, frames: number): void };
  outputBuffer: { frameCount: number; extract(samples: Float32Array, offset: number, frames: number): void; receive(frames: number): void };
  process(): void;
}
type SoundTouchFactory = new (options: { sampleRate: number }) => SoundTouchEngine;
interface AudioGraph {
  context: AudioContext;
  mix: GainNode;
  backingGain: GainNode;
  SoundTouch?: SoundTouchFactory;
}
type SongCredits = Partial<Record<'lyricist' | 'composer', string>>;

function element<T extends HTMLElement>(selector: string, kind: { new (): T }): T {
  const node = document.querySelector(selector);
  if (!(node instanceof kind)) throw new Error(`Missing player element: ${selector}`);
  return node;
}

const storedVolume = z.object({ volume: z.number().min(0).max(1), muted: z.boolean() });

function rememberVolume(video: HTMLVideoElement) {
  const key = 'ktv-volume-v1';
  try {
    const saved = sessionStorage.getItem(key);
    const settings = storedVolume.safeParse(saved ? JSON.parse(saved) : null);
    if (settings.success) {
      video.volume = settings.data.volume;
      video.muted = settings.data.muted;
    }
  } catch { /* Use the browser default if there is no saved setting. */ }

  video.addEventListener('volumechange', () => {
    try {
      sessionStorage.setItem(key, JSON.stringify({ volume: video.volume, muted: video.muted }));
    } catch { /* Volume still works without storage. */ }
  });
}

export function setupPlayer() {
  const video = element('#video', HTMLVideoElement);
  const singer = element('#guide-audio', HTMLAudioElement);
  const backing = element('#backing-audio', HTMLAudioElement);
  const nativeAac = video.canPlayType('audio/mp4; codecs="mp4a.40.2"');
  const stage = element('.stage', HTMLElement);
  rememberVolume(video);
  video.addEventListener('loadedmetadata', () => {
    if (video.videoWidth && video.videoHeight) {
      stage.style.setProperty('--video-ratio', String(video.videoWidth / video.videoHeight));
    }
  });
  const lyricsWindow = element('#lyrics-window', HTMLElement);
  attachSubtitleWindow(lyricsWindow, stage);
  const singCue = element('#sing-cue', HTMLElement);
  const rows = [element('#upper', HTMLElement), element('#lower', HTMLElement)];
  const texts = rows.map(row => {
    const text = document.createElement('span');
    text.className = 'lyric-text';
    row.append(text);
    return text;
  });
  const status = element('#status', HTMLElement);
  const intro = element('#song-intro', HTMLElement);
  const credits = element('#song-credits', HTMLElement);
  const hasFrameClock = 'requestVideoFrameCallback' in video;
  const cueBeats = 4;
  const cueBeatSeconds = 1;
  const instrumentalGap = 8;
  const lyricFadeSeconds = 0.12;
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

  let lines: RenderedLine[] = [];
  let singCues: { start: number; end: number }[] = [];
  let lyricsRequest: AbortController | undefined;
  let guideEnabled = false;
  let guideVolume = 0.6;
  let backingVolume = 1;
  let audioGraph: AudioGraph | undefined;
  let audioSetup: Promise<AudioGraph> | undefined;
  let pitchReady = false;
  let pitchNode: AudioWorkletNode | ScriptProcessorNode | undefined;
  let semitones = 0;
  const displayed: (RenderedLine | null)[] = [null, null];

  function fitRow(index: number) {
    const text = texts[index];
    const row = rows[index];
    if (text?.offsetWidth && row) text.style.scale = String(Math.min(1, row.clientWidth / text.offsetWidth));
  }
  new ResizeObserver(() => rows.forEach((_, index) => fitRow(index))).observe(lyricsWindow);

  function showCredits(metadata: SongCredits) {
    credits.replaceChildren();
    for (const [key, label] of [['lyricist', t('lyricist')], ['composer', t('composer')]] as const) {
      if (!metadata?.[key]) continue;
      const field = document.createElement('span');
      field.dir = 'auto';
      field.textContent = `${label} ${metadata[key]}`;
      credits.append(field);
    }
    credits.hidden = credits.childElementCount === 0;
  }

  async function loadLyrics(trackUrl: string, mvStart: number, signal: AbortSignal) {
    const response = await fetch(trackUrl, { signal });
    if (!response.ok) throw new Error(`Lyricsfile HTTP ${response.status}`);
    const song = lyricsDocument.parse(load(await response.text(), { schema: JSON_SCHEMA }));
    if (signal.aborted) return;
    showCredits(song.metadata ?? {});
    applyLyricRows(song.lines, mvStart);
  }

  function previewLyrics(rows: LyricLine[], offset: number) {
    lyricsRequest?.abort();
    applyLyricRows(rows, offset);
  }

  function applyLyricRows(rows: LyricLine[], mvStart: number) {
    lines = rows.flatMap(line => {
      if (!line.words?.length) return [];
      const words = line.words.map(word => {
        if (typeof word.text !== 'string' || !Number.isInteger(word.start_ms) ||
            !Number.isInteger(word.end_ms) || word.end_ms < word.start_ms) {
          throw new Error('Invalid word timing');
        }
        const element = document.createElement('span');
        element.className = 'word';
        element.textContent = word.text;
        element.dataset.word = word.text;
        return { element, start: (word.start_ms - mvStart) / 1000, end: (word.end_ms - mvStart) / 1000 };
      });
      const first = words[0];
      if (!first) return [];
      return [{ words, start: first.start, end: Math.max(...words.map(word => word.end)), row: 0, show: 0, hide: 0 }];
    });
    const rowLines: (RenderedLine | null)[] = [null, null];
    let sectionIndex = 0;
    let previewAt = 0;
    let lastVocalEnd = 0;
    function finishSection() {
      for (const line of rowLines) {
        if (line) line.hide = lastVocalEnd + .36;
      }
      rowLines.fill(null);
      sectionIndex = 0;
    }

    singCues = [];
    lines.forEach((line, index) => {
      const needsCue = index === 0 || line.start - lastVocalEnd > instrumentalGap;
      if (needsCue) {
        finishSection();
        previewAt = Math.max(0, line.start - cueBeats * cueBeatSeconds);
        if (previewAt < line.start) singCues.push({ start: previewAt, end: line.start });
      }
      line.row = sectionIndex++ % 2;
      const previous = rowLines[line.row];
      // Refill the row that just finished without changing the other row.
      line.show = previous ? Math.min(previous.end, line.start) : previewAt;
      if (previous) previous.hide = line.show;
      rowLines[line.row] = line;
      lastVocalEnd = Math.max(lastVocalEnd, line.end);
    });
    finishSection();
    lyricsWindow.hidden = !lines.length;
    if (!lines.length) showStatus(t('noSubtitles'));
    renderLyrics(video.currentTime);
  }

  function renderLyrics(time: number) {
    const introEnd = Math.min(6, lines[0]?.show ?? Infinity);
    intro.hidden = video.ended || time >= introEnd;
    const cue = singCues.find(item => item.start <= time && time < item.end);
    singCue.hidden = !cue;
    if (cue) {
      const remaining = String(Math.ceil((cue.end - time) / cueBeatSeconds));
      if (singCue.dataset.remaining !== remaining) singCue.dataset.remaining = remaining;
    }
    texts.forEach((text, index) => {
      const line = lines.find(item => item.row === index && item.show <= time && time < item.hide) ?? null;
      if (displayed[index] !== line) {
        text.replaceChildren(...(line?.words.map(word => word.element) ?? []));
        displayed[index] = line;
        fitRow(index);
      }
      // Base fades on the video clock, and only use time outside the sung words.
      let opacity = 1;
      if (line && !reducedMotion.matches) {
        const fadeIn = Math.min(lyricFadeSeconds, line.start - line.show);
        const fadeOut = Math.min(lyricFadeSeconds, line.hide - line.end);
        if (fadeIn > 0) opacity = Math.min(opacity, (time - line.show) / fadeIn);
        if (fadeOut > 0) opacity = Math.min(opacity, (line.hide - time) / fadeOut);
      }
      const alpha = String(Math.round(opacity * 1000) / 1000);
      if (text.style.opacity !== alpha) text.style.opacity = alpha;
      for (const word of line?.words ?? []) {
        const fill = time >= word.end ? 'done' : time <= word.start ? 'waiting' : 'active';
        if (word.element.dataset.fill !== fill) word.element.dataset.fill = fill;
        if (fill === 'active') {
          word.element.style.setProperty('--progress', `${(time - word.start) / (word.end - word.start) * 100}%`);
        }
      }
    });
  }

  function showStatus(message: string) {
    status.textContent = message;
    status.hidden = !message;
  }

  const videoJs = '/vendor/videojs-10.8.0.min.js';
  void import(/* @vite-ignore */ videoJs)
    .then(() => { video.controls = false; })
    .catch(error => console.warn('Video.js unavailable; using native controls.', error));

  function syncTrackVolumes() {
    singer.volume = guideVolume * video.volume;
    singer.muted = video.muted;
    backing.volume = video.volume;
    backing.muted = video.muted;
    if (audioGraph) audioGraph.backingGain.gain.value = backingVolume;
  }

  function syncAudio(audio: HTMLAudioElement, enabled = true) {
    if (!enabled || !audio.hasAttribute('src') ||
        video.paused || video.seeking || video.ended || video.readyState < HTMLMediaElement.HAVE_FUTURE_DATA) {
      audio.pause();
      return;
    }
    if (audio.paused || (!audio.seeking && Math.abs(audio.currentTime - video.currentTime) > .10)) {
      audio.currentTime = video.currentTime;
    }
    if (audio.paused) audio.play().catch(error => {
      if (error.name !== 'AbortError') console.warn('Audio track unavailable:', error);
    });
  }

  function syncAudioTracks() {
    syncAudio(backing);
    syncAudio(singer, guideEnabled && guideVolume > 0);
  }

  for (const event of ['playing', 'timeupdate']) video.addEventListener(event, syncAudioTracks);
  video.addEventListener('seeked', () => {
    if (guideEnabled && singer.hasAttribute('src')) singer.currentTime = video.currentTime;
    if (backing.hasAttribute('src')) backing.currentTime = video.currentTime;
    syncAudioTracks();
  });
  for (const event of ['pause', 'waiting', 'seeking', 'ended', 'emptied', 'error']) {
    video.addEventListener(event, () => { singer.pause(); backing.pause(); });
  }
  video.addEventListener('volumechange', syncTrackVolumes);
  video.addEventListener('ratechange', () => { singer.playbackRate = backing.playbackRate = video.playbackRate; });
  singer.addEventListener('loadedmetadata', syncAudioTracks);
  backing.addEventListener('loadedmetadata', syncAudioTracks);

  function setGuide(enabled: boolean, volume: number) {
    guideEnabled = enabled;
    guideVolume = volume;
    syncTrackVolumes();
    syncAudioTracks();
  }

  async function setBackingVolume(volume: number) {
    if (!audioGraph && (audioSetup || volume !== 1)) await prepareAudio();
    backingVolume = volume;
    syncTrackVolumes();
  }

  function setAudioSource(audio: HTMLAudioElement, source?: string | null) {
    if ((source || null) === audio.getAttribute('src')) return;
    audio.pause();
    if (source) audio.src = source;
    else audio.removeAttribute('src');
    audio.load();
  }

  function setSongAudio(song: Song | null) {
    setAudioSource(singer, song?.guide);
    setAudioSource(backing, nativeAac ? null : song?.backing_audio);
    syncTrackVolumes();
    syncAudioTracks();
  }

  function routePitch() {
    if (!audioGraph) return;
    const { context, mix, SoundTouch } = audioGraph;
    mix.disconnect();
    if (pitchNode) {
      pitchNode.disconnect();
      if ('port' in pitchNode) pitchNode.port.close();
      else pitchNode.onaudioprocess = null;
      pitchNode = undefined;
    }
    if (!semitones) {
      mix.connect(context.destination);
      return;
    }
    let node: AudioWorkletNode | ScriptProcessorNode;
    try {
      node = SoundTouch ? createLanPitchNode(context, SoundTouch) : new AudioWorkletNode(context, 'soundtouch-processor', {
        outputChannelCount: [2], parameterData: { pitchSemitones: semitones },
      });
    } catch (error) {
      semitones = 0;
      mix.connect(context.destination);
      throw error;
    }
    pitchNode = node;
    node.addEventListener('processorerror', () => {
      if (pitchNode !== node) return;
      semitones = 0;
      routePitch();
      video.dispatchEvent(new Event('pitcherror'));
    }, { once: true });
    mix.connect(node).connect(context.destination);
  }

  function createLanPitchNode(context: AudioContext, SoundTouch: SoundTouchFactory) {
    const frames = 1024;
    const node = context.createScriptProcessor(frames, 2, 2);
    const engine = new SoundTouch({ sampleRate: context.sampleRate });
    const input = new Float32Array(frames * 2);
    const output = new Float32Array(frames * 2);
    node.onaudioprocess = ({ inputBuffer, outputBuffer }) => {
      const left = inputBuffer.getChannelData(0);
      const right = inputBuffer.getChannelData(1);
      for (let i = 0; i < frames; i++) {
        input[i * 2] = left[i] ?? 0;
        input[i * 2 + 1] = right[i] ?? 0;
      }
      engine.pitchSemitones = semitones;
      engine.inputBuffer.putSamples(input, 0, frames);
      engine.process();
      const available = Math.min(frames, engine.outputBuffer.frameCount);
      engine.outputBuffer.extract(output, 0, available);
      engine.outputBuffer.receive(available);
      const leftOut = outputBuffer.getChannelData(0);
      const rightOut = outputBuffer.getChannelData(1);
      for (let i = 0; i < frames; i++) {
        leftOut[i] = i < available ? output[i * 2] ?? 0 : 0;
        rightOut[i] = i < available ? output[i * 2 + 1] ?? 0 : 0;
      }
    };
    return node;
  }

  async function createAudioGraph(): Promise<AudioGraph> {
    const context = new AudioContext();
    try {
      await context.resume();
      const mix = context.createGain();
      const backingGain = context.createGain();
      backingGain.gain.value = backingVolume;
      context.createMediaElementSource(video).connect(backingGain);
      context.createMediaElementSource(backing).connect(backingGain);
      backingGain.connect(mix);
      context.createMediaElementSource(singer).connect(mix);
      mix.connect(context.destination);
      audioGraph = { context, mix, backingGain };
      return audioGraph;
    } catch (error) {
      await context.close();
      throw error;
    }
  }

  function prepareAudio() {
    audioSetup ??= createAudioGraph().finally(() => { audioSetup = undefined; });
    return audioSetup;
  }

  async function preparePitch() {
    const graph = audioGraph ?? await prepareAudio();
    const { context } = graph;
    await context.resume();
    if (pitchReady) return;
    const processorUrl = '/vendor/soundtouch-processor.js';
    if (context.audioWorklet) {
      await context.audioWorklet.addModule(processorUrl);
    } else {
      const module = await import(/* @vite-ignore */ processorUrl);
      graph.SoundTouch = module.SoundTouch;
    }
    pitchReady = true;
  }

  function setPitch(value: number) {
    if (value === semitones) return;
    semitones = value;
    if (pitchNode && value) {
      if (typeof AudioWorkletNode !== 'undefined' && pitchNode instanceof AudioWorkletNode) {
        const parameter = pitchNode.parameters.get('pitchSemitones');
        if (parameter) parameter.value = value;
      }
    }
    else routePitch();
  }

  video.addEventListener('seeked', () => {
    if (pitchNode) routePitch();
  });

  function setSong(song: Song) {
    if (pitchNode) routePitch();
    video.poster = song.poster;
    video.src = song.accompaniment || song.video;
    setSongAudio(song);
    refreshLyrics(song);
  }

  function refreshLyrics(song: Song) {
    lyricsRequest?.abort();
    lyricsRequest = new AbortController();
    const { signal } = lyricsRequest;
    showStatus('');
    showCredits({});
    lines = [];
    singCues = [];
    texts.forEach((text, index) => {
      text.replaceChildren();
      displayed[index] = null;
    });
    singCue.hidden = true;
    lyricsWindow.hidden = true;
    renderLyrics(video.currentTime);
    if (song.lyrics) {
      loadLyrics(song.lyrics, song.offset, signal).catch(() => {
        if (!signal.aborted) showStatus(t('subtitleLoadFailed'));
      });
    }
  }

  for (const event of ['pause', 'ended', 'timeupdate', 'seeking', 'seeked']) {
    video.addEventListener(event, () => {
      if (!hasFrameClock || video.paused || event === 'seeking' || event === 'seeked') {
        renderLyrics(video.currentTime);
      }
    });
  }
  video.addEventListener('error', () => showStatus(t('videoLoadFailed')));
  if (hasFrameClock) {
    function frame(_now: number, { mediaTime }: VideoFrameCallbackMetadata) {
      if (!video.paused && !video.seeking) renderLyrics(mediaTime);
      video.requestVideoFrameCallback(frame);
    }
    video.requestVideoFrameCallback(frame);
  }
  return { video, setSong, setGuide, setBackingVolume, setSongAudio, preparePitch, setPitch, previewLyrics, refreshLyrics };
}
