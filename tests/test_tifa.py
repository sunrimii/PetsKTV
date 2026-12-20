import unittest

import numpy as np

from server.ktv.processing.tifa import transcript_lines
from server.ktv.processing.tifa_decode import fill_missing, word_spans
from server.ktv.processing.tifa_inference import choose_split


class TifaTests(unittest.TestCase):
    def test_skipped_phones_do_not_extend_a_word_into_silence(self):
        spans = [(2, 2), (8, 12), (18, 18), (20, 24)]
        words, confidence = word_spans(spans, [0, 0, 0, 1], np.ones((24, 4)))
        self.assertEqual(words.tolist(), [[8, 12], [20, 24]])
        np.testing.assert_allclose(confidence, [1 / 3, 1])

    def test_missing_words_share_adjacent_time_without_moving_outer_edges(self):
        words = np.array([[10, 40], [40, 40], [40, 40], [40, 70]])
        result = fill_missing(words, 100)
        self.assertEqual(result.tolist(), [[10, 32], [32, 40], [40, 48], [48, 70]])

    def test_long_pause_and_genuine_fast_word_survive(self):
        words = np.array([[10, 13], [13, 13], [500, 510]])
        self.assertEqual(fill_missing(words, 510).tolist(), [[10, 13], [13, 31], [500, 510]])

    def test_short_audio(self):
        with self.assertRaises(ValueError):
            fill_missing(np.zeros((3, 2), dtype=int), 2)

    def test_line_times_follow_filtered_lyrics(self):
        lines = transcript_lines({'lines': [{'text': '…'}, {'text': '我 Love', 'start_ms': 900}]}, str)
        self.assertEqual(lines, [('我 Love', [('我 ', '我'), ('Love', 'love')], 900)])
        self.assertIsNone(transcript_lines({'plain': '歌'}, str)[0][2])

    def test_consistent_line_timestamp_breaks_tie_but_cannot_force_a_cut(self):
        words = np.array([[i * 300, i * 300 + 280] for i in range(10)])
        confidence = np.ones(10)
        anchors = {14: 12000, 15: 999999}
        self.assertEqual(choose_split(words, confidence, 10, anchors, 0, 3000), (4, 1190))
        self.assertIsNone(choose_split(words, confidence, 10, anchors, 0, 2000))
