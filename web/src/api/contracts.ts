import { z } from 'zod';

const nullableUrl = z.string().nullable();
const alignmentState = z.enum(['queued', 'running', 'done', 'failed']);

export const songSchema = z.object({
  id: z.string(),
  title: z.string(),
  artist: z.string(),
  source: z.string(),
  poster: z.string(),
  video: z.string(),
  original_poster: z.string(),
  accompaniment: nullableUrl,
  guide: nullableUrl,
  backing_audio: nullableUrl,
  lyrics: nullableUrl,
  offset: z.number(),
  can_realign: z.boolean(),
  alignment_state: alignmentState.nullable(),
  preview: z.boolean(),
});
export type Song = z.infer<typeof songSchema>;

export const jobSchema = z.object({
  id: z.string(), title: z.string(), artist: z.string(),
  kind: z.enum(['video', 'playlist']),
  state: z.enum(['queued', 'running', 'awaiting_lyrics', 'ready', 'failed', 'deleted']),
  stage: z.string(), step: z.number(), total: z.number(),
  generate_subtitles: z.boolean(), separate_vocals: z.boolean(),
  poster: nullableUrl.optional(),
});
export type Job = z.infer<typeof jobSchema>;

export const logSchema = z.object({
  id: z.number(), at: z.string(),
  scope: z.object({ job_id: z.string(), title: z.string(), artist: z.string() }),
  message: z.string(), elapsed_ms: z.number().nullable(),
});
export const librarySchema = z.object({ songs: z.array(songSchema), jobs: z.array(jobSchema) });

export const wordSchema = z.object({
  text: z.string(),
  start_ms: z.number().int(),
  end_ms: z.number().int(),
});
export const lyricLineSchema = z.object({
  text: z.string().optional(),
  start_ms: z.number().int().optional(),
  end_ms: z.number().int().optional(),
  words: z.array(wordSchema).nullish(),
});
export const lyricsSchema = z.object({
  revision: z.string(), duration_ms: z.number().nullish(), lines: z.array(lyricLineSchema),
});
export type LyricLine = z.infer<typeof lyricLineSchema>;

export const lyricsDocument = z.object({
  version: z.literal('1.0'),
  metadata: z.object({ lyricist: z.string().optional(), composer: z.string().optional() }).nullish(),
  lines: z.array(lyricLineSchema),
});

export const lyricCandidateSchema = z.object({
  id: z.number().int(),
  title: z.string(),
  artist: z.string().nullable(),
  duration: z.number().nullable(),
  text: z.string(),
});
export type LyricCandidate = z.infer<typeof lyricCandidateSchema>;
