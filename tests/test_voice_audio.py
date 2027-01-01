"""Voice audio fix: spoken_text fallback + frontend speech robustness.

Regression for 1 Jan 2027 report "voice kekala" (voice not heard):
Tamil answer displayed but no audio — devices without a Tamil TTS
voice silently fail ta-IN utterances, speak() ran after async work
(losing user activation), and there was no replay button or status.
"""
import pathlib
import unittest

from app.voice_assistant import answer_query

ROOT = pathlib.Path(__file__).resolve().parent.parent


class SpokenTextTests(unittest.TestCase):
    def test_tamil_safety_spoken_is_tanglish_fallback(self):
        r = answer_query("வேளச்சேரி பாதுகாப்பா?", "ta", "elderly")
        self.assertEqual(r["verdict"], "DO_NOT_GO")
        self.assertIn("போக வேண்டாம்", r["reply_text"])  # display stays Tamil
        self.assertEqual(r["spoken_lang"], "en-IN")
        self.assertIn("periyavarkku poga vendam", r["spoken_text"])
        self.assertIn("24 centimeter", r["spoken_text"])
        # spoken fallback must be romanised (speakable by en-IN voice)
        self.assertTrue(all(ord(c) < 0x0B80 or ord(c) > 0x0BFF
                            for c in r["spoken_text"]))

    def test_english_spoken_matches_reply(self):
        r = answer_query("Is Velachery safe?", "en", "student")
        self.assertEqual(r["spoken_text"], r["reply_text"])
        self.assertEqual(r["spoken_lang"], "en-IN")

    def test_tamil_route_and_sos_spoken(self):
        r = answer_query("அண்ணா நகருக்கு பாதுகாப்பான வழி", "ta", "student")
        self.assertIn("Kuraindha aabathu vazhi", r["spoken_text"])
        r = answer_query("காப்பாற்றுங்கள்", "ta", "student")
        self.assertEqual(r["intent"], "sos")
        self.assertIn("112", r["spoken_text"])

    def test_every_intent_has_spoken_text(self):
        for text, lang in [("hello", "en"), ("வணக்கம்", "ta"),
                           ("blah blah", "en"),
                           ("50 மி.மீ. மழை பெய்தால் வேளச்சேரி என்ன ஆகும்?", "ta"),
                           ("வேளச்சேரிக்கு அருகில் பாதுகாப்பான இடம் எது?", "ta")]:
            r = answer_query(text, lang, "student")
            self.assertTrue(r["spoken_text"], text)
            self.assertTrue(r["spoken_lang"], text)


class FrontendSpeechTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.voice = (ROOT / "static/voice.js").read_text()
        cls.index = (ROOT / "index.html").read_text()
        cls.static = (ROOT / "static/index.html").read_text()

    def test_listen_replay_button_and_mute_default_on(self):
        self.assertIn("voiceListenBtn", self.voice)
        self.assertIn("Listen / கேளுங்கள்", self.voice)
        for html in (self.index, self.static):
            self.assertIn('id="voiceMuteBtn"', html)
            self.assertIn("🔊 Voice ON", html)  # defaults ON

    def test_speech_priming_and_voiceschanged(self):
        self.assertIn("primeSpeech", self.voice)
        self.assertIn("voiceschanged", self.voice)
        self.assertIn("speechSynthesis.resume()", self.voice)

    def test_tanglish_fallback_when_no_tamil_voice(self):
        self.assertIn("Tamil voice not found on this device", self.voice)
        self.assertIn("tanglishSpoken", self.voice)
        self.assertIn("spoken_text", self.voice)

    def test_speaking_status_and_error_surface(self):
        self.assertIn("Speaking…", self.voice)
        self.assertIn("Voice finished", self.voice)
        self.assertIn("onerror", self.voice)
        self.assertIn("மைக் அனுமதி", self.voice)  # bilingual mic errors

    def test_standalone_inlines_voice_verbatim(self):
        start = self.index.index("// SafePaadhai AI — Tamil + English")
        end = self.index.index("\n</script>", start)
        self.assertEqual(self.index[start:end].strip(),
                         self.voice.strip())
        self.assertEqual(self.index,
                         (ROOT / "OPEN-THIS-APP.html").read_text())


if __name__ == "__main__":
    unittest.main()
