const waveformResolution = 240;

export function audioPeaks(buffer: AudioBuffer) {
  const binSize = Math.max(1, Math.floor(buffer.sampleRate / waveformResolution));
  const peaks = new Float32Array(Math.ceil(buffer.length / binSize));
  for (let channel = 0; channel < buffer.numberOfChannels; channel++) {
    const samples = buffer.getChannelData(channel);
    for (let bin = 0; bin < peaks.length; bin++) {
      const end = Math.min(samples.length, (bin + 1) * binSize);
      let peak = peaks[bin] ?? 0;
      for (let index = bin * binSize; index < end; index++) {
        peak = Math.max(peak, Math.abs(samples[index] ?? 0));
      }
      peaks[bin] = peak;
    }
  }
  return { peaks, binsPerSecond: buffer.sampleRate / binSize };
}

