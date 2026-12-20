import { z } from 'zod';
import { jobSchema, librarySchema, lyricCandidateSchema, logSchema, lyricsSchema, songSchema } from './contracts';

const errorBody = z.object({ detail: z.string() });
const writeHeaders = { 'X-KTV-Request': '1' };

export class ApiClient {
  async request<T>(path: string, schema: z.ZodType<T>, options?: RequestInit): Promise<T> {
    const response = await fetch(path, { cache: 'no-store', ...options });
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      const error = errorBody.safeParse(body);
      throw new Error(error.success ? error.data.detail : `Request failed (HTTP ${response.status}).`);
    }
    return schema.parse(body);
  }

  library() {
    return this.request('/api/library', librarySchema);
  }

  logs(query: URLSearchParams, signal: AbortSignal) {
    return this.request('/api/job-logs?' + query, z.object({ entries: z.array(logSchema) }), { signal });
  }

  clearLogs(jobId?: string) {
    const query = jobId === undefined ? '' : '?' + new URLSearchParams({ job_id: jobId });
    return this.request('/api/job-logs' + query, z.null(), { method: 'DELETE', headers: writeHeaders });
  }

  importSource(url: string, generateSubtitles: boolean) {
    return this.json('/api/jobs', jobSchema, { url, generate_subtitles: generateSubtitles });
  }

  retryJob(id: string) {
    return this.request(`/api/jobs/${encodeURIComponent(id)}/retry`, jobSchema, {
      method: 'POST', headers: writeHeaders,
    });
  }

  lyricCandidates(id: string, signal: AbortSignal, query: string) {
    return this.request(`/api/jobs/${encodeURIComponent(id)}/lyric-candidates?${new URLSearchParams({ q: query })}`,
      z.array(lyricCandidateSchema), { signal });
  }

  submitLyrics(id: string, text: string) {
    return this.json(`/api/jobs/${encodeURIComponent(id)}/lyrics`, jobSchema, { text });
  }

  songDetails(id: string, body: FormData) {
    return this.request(`/api/songs/${encodeURIComponent(id)}`, songSchema, {
      method: 'PATCH', headers: writeHeaders, body,
    });
  }

  removeSong(id: string) {
    return this.request(`/api/songs/${encodeURIComponent(id)}`, z.object({ deleted: z.boolean() }), {
      method: 'DELETE', headers: writeHeaders,
    });
  }

  lyrics(id: string, signal: AbortSignal) {
    return this.request(`/api/songs/${encodeURIComponent(id)}/lyrics`, lyricsSchema, { signal });
  }

  alignmentCandidates(id: string, signal: AbortSignal, query: string) {
    return this.request(`/api/songs/${encodeURIComponent(id)}/lyrics/candidates?${new URLSearchParams({ q: query })}`,
      z.array(lyricCandidateSchema), { signal });
  }

  realign(id: string, text: string) {
    return this.json(`/api/songs/${encodeURIComponent(id)}/lyrics/realign`, z.object({
      state: z.literal('queued'),
    }), { text });
  }

  saveLyrics(id: string, revision: string, changes: readonly TimingChange[]) {
    return this.json(`/api/songs/${encodeURIComponent(id)}/lyrics`, z.object({ revision: z.string() }),
      { revision, changes }, 'PATCH');
  }

  private json<T>(path: string, schema: z.ZodType<T>, body: object, method = 'POST') {
    return this.request(path, schema, {
      method, headers: { ...writeHeaders, 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
  }
}

export interface TimingChange {
  line: number;
  word: number;
  start_ms: number;
  end_ms: number;
  text?: string;
}

export const api = new ApiClient();
