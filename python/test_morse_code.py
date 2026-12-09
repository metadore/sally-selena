import unittest

from morse_code import MorseDecoder


class TestMorseDecoder(unittest.TestCase):
    def test_main_and_mode_buttons_decode_a_letter(self):
        decoder = MorseDecoder()
        decoder.press("main", now=0)
        events = decoder.poll(now=1.1)
        self.assertEqual([(event.kind, event.value) for event in events], [
            ("letter", "E"),
        ])

        decoder.press("mode", now=2)
        events = decoder.poll(now=3.1)
        self.assertEqual(events[0].value, "T")

    def test_letter_commits_after_one_second_and_word_after_three(self):
        decoder = MorseDecoder()
        decoder.press("main", now=0)
        self.assertEqual(decoder.poll(now=0.99), [])
        self.assertEqual(decoder.poll(now=1.0)[0].value, "E")
        self.assertEqual(decoder.poll(now=2.99), [])
        word = decoder.poll(now=3.0)
        self.assertEqual([(event.kind, event.value) for event in word], [
            ("word", "E"),
        ])

    def test_multiple_symbols_decode_character_and_flush_word(self):
        decoder = MorseDecoder()
        decoder.press("main", now=0)
        decoder.press("mode", now=0.2)
        events = decoder.poll(now=1.3)
        self.assertEqual(events[0].value, "A")
        self.assertEqual(decoder.flush()[0].value, "A")

    def test_symbol_after_word_gap_commits_previous_word_first(self):
        decoder = MorseDecoder()
        decoder.press("main", now=0)
        decoder.poll(now=1)
        events = decoder.press("mode", now=3.1)
        self.assertEqual(
            [(event.kind, event.value) for event in events],
            [("word", "E")],
        )

    def test_unknown_sequence_decodes_as_question_mark(self):
        decoder = MorseDecoder()
        for index in range(7):
            decoder.press("mode", now=index * 0.1)
        self.assertEqual(decoder.poll(now=2)[0].value, "?")

    def test_invalid_button_and_timestamp_are_handled(self):
        decoder = MorseDecoder()
        self.assertEqual(decoder.press("other", now=0), [])
        with self.assertRaises(ValueError):
            decoder.press("main", now=float("nan"))


if __name__ == "__main__":
    unittest.main()
