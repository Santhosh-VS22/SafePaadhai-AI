"""Tamil + English voice assistant tests.

Rule-based intent parsing (honestly labelled, not an LLM): English,
Tamil-script and transliterated questions; safety / countdown / route /
safe-point / what-if / SOS / help / unknown intents; persona detection;
replies carry actual engine verdict + countdown values; API validation.
Run: python3 -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db as db_module
from app.db import init_db
from app.server import Handler, OPENAPI
from app.voice_assistant import answer_query, detect_intent, find_persona, \
    find_zones

ROOT = Path(__file__).resolve().parent.parent


class VoiceIntentTest(unittest.TestCase):
    def test_english_safety_real_values(self):
        out = answer_query("Is Velachery safe?", "en", "student")
        self.assertEqual(out["intent"], "safety")
        self.assertEqual(out["zone"]["id"], "velachery")
        self.assertEqual(out["verdict"], "CAUTION")  # 25.6 cm vs 30 limit
        self.assertEqual(out["countdown_minutes"], 225)
        self.assertIn("25.6", out["reply_text"])
        self.assertIn("not a guarantee", out["reply_text"])
        self.assertIn("rule-based", out["engine"])

    def test_tamil_script_safety(self):
        out = answer_query("வேளச்சேரி பாதுகாப்பா?", "ta", "student")
        self.assertEqual(out["intent"], "safety")
        self.assertEqual(out["reply_lang"], "ta")
        self.assertIn("வேளச்சேரி", out["reply_text"])
        self.assertIn("எச்சரிக்கை", out["reply_text"])  # CAUTION in Tamil
        self.assertIn("25.6", out["reply_text"])

    def test_transliterated_safety_and_persona(self):
        out = answer_query("Velachery safe-a elderly-ku?", "ta", "student")
        self.assertEqual(out["persona"], "elderly")  # detected, overrides
        self.assertEqual(out["verdict"], "DO_NOT_GO")  # 24 cm > 10 limit
        self.assertEqual(out["countdown_minutes"], 0)
        self.assertIn("போக வேண்டாம்", out["reply_text"])
        self.assertIn({"type": "select_persona", "persona": "elderly"},
                      out["actions"])

    def test_countdown_intent_tamil_transliteration(self):
        out = answer_query("eppo kelambanum Velachery?", "ta", "student")
        self.assertEqual(out["intent"], "countdown")
        self.assertEqual(out["countdown_minutes"], 225)

    def test_route_intent_to_destination(self):
        out = answer_query("Safe route to Anna Nagar", "en", "student",
                           current_zone="semmancheri")
        self.assertEqual(out["intent"], "route")
        self.assertEqual(out["route"]["path"][0], "semmancheri")
        self.assertEqual(out["route"]["path"][-1], "anna-nagar")
        self.assertEqual(out["route"]["max_risk_on_route"], 60.9)
        self.assertIn("guaranteed completely safe", out["reply_text"])
        self.assertIn({"type": "show_route", "from": "semmancheri",
                       "to": "anna-nagar"}, out["actions"])

    def test_route_intent_two_zones_tamil(self):
        out = answer_query("அண்ணா நகருக்கு பாதுகாப்பான வழி", "ta", "student")
        self.assertEqual(out["intent"], "route")
        self.assertEqual(out["zone"]["id"], "anna-nagar")
        self.assertIn("அண்ணா நகர்", out["reply_text"])

    def test_safe_point_intent(self):
        out = answer_query("Nearest safe point from Velachery", "en", "student")
        self.assertEqual(out["intent"], "safe_point")
        self.assertEqual(out["safe_point"]["name"], "Mylapore School Shelter")
        self.assertIn("Mylapore School Shelter", out["reply_text"])
        self.assertIn("demo data", out["reply_text"])

    def test_what_if_intent_simulation_labelled(self):
        out = answer_query("What if 50 mm more rain falls in Velachery?",
                           "en", "student")
        self.assertEqual(out["intent"], "what_if")
        self.assertEqual(out["extra_rain_mm"], 50)
        self.assertTrue(out["is_simulation"])
        self.assertEqual(out["countdown_minutes"], 60)  # pulls in from 225
        self.assertIn("SIMULATION", out["reply_text"])
        out_ta = answer_query("50 மி.மீ. மழை பெய்தால் வேளச்சேரி என்ன ஆகும்?",
                              "ta", "student")
        self.assertEqual(out_ta["intent"], "what_if")
        self.assertEqual(out_ta["countdown_minutes"], 60)

    def test_sos_guidance_never_claims_sent(self):
        out = answer_query("help me I am trapped", "en", "student")
        self.assertEqual(out["intent"], "sos")
        self.assertIn("112", out["reply_text"])
        self.assertIn("not sent anything", out["reply_text"])

    def test_help_and_unknown_fallback_examples(self):
        out = answer_query("vanakkam", "ta", "student")
        self.assertEqual(out["intent"], "help")
        self.assertTrue(out["examples"])
        out = answer_query("what is the cricket score", "en", "student")
        self.assertEqual(out["intent"], "unknown")
        self.assertIn("did not understand", out["reply_text"])
        self.assertTrue(out["examples"])

    def test_zone_and_persona_detection_coverage(self):
        self.assertEqual([z for _, z in find_zones("Tambaram to Guindy route")],
                         ["tambaram", "guindy"])
        self.assertEqual(find_persona("குழந்தைக்கு பாதுகாப்பா?"), "parent")
        self.assertEqual(find_persona("ambulance route"), "ambulance")
        self.assertEqual(detect_intent("வேளச்சேரி பாதுகாப்பா?"), "safety")


class VoiceApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "voice-test.db"
        db_module.DB_PATH = cls.db_path
        init_db(cls.db_path)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.tmp.cleanup()

    def post(self, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/voice/query",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_api_english_and_tamil(self):
        status, data = self.post({"text": "Is Velachery safe?",
                                  "lang": "en", "persona": "student"})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["verdict"], "CAUTION")
        self.assertTrue(data["reply_text"])
        status, data = self.post({"text": "வேளச்சேரி பாதுகாப்பா?",
                                  "lang": "ta"})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["reply_lang"], "ta")
        self.assertIn("வேளச்சேரி", data["reply_text"])

    def test_api_validation_structured_400(self):
        for payload, field in [
                ({"text": "", "lang": "en"}, "text"),
                ({"text": "Velachery safe?", "lang": "fr"}, "lang"),
                ({"text": "Velachery safe?", "persona": "alien"}, "persona"),
                ({"text": "safe?", "zone_id": "nowhere"}, "zone_id")]:
            status, data = self.post(payload)
            self.assertEqual(status, 400, (payload, data))
            self.assertEqual(data["error"]["field"], field)

    def test_openapi_lists_voice_endpoint(self):
        self.assertIn("/api/voice/query", OPENAPI["paths"])
        self.assertIn("post", OPENAPI["paths"]["/api/voice/query"])


class VoiceFrontendTest(unittest.TestCase):
    def test_both_builds_have_voice_card_and_parser(self):
        static_html = (ROOT / "static" / "index.html").read_text()
        standalone = (ROOT / "index.html").read_text()
        for html in (static_html, standalone):
            self.assertIn('id="voiceCard"', html)
            self.assertIn('id="voiceMicBtn"', html)
            self.assertIn("data-voice-q", html)
        self.assertIn('src="voice.js"', static_html)
        voice_js = (ROOT / "static" / "voice.js").read_text()
        self.assertIn("SpeechRecognition", voice_js)
        self.assertIn("ta-IN", voice_js)
        self.assertIn("not-allowed", voice_js)  # mic-denied state
        self.assertIn("askVoiceExample", voice_js)  # typed demo step
        self.assertIn(voice_js.strip(), standalone)  # inlined verbatim
        self.assertEqual(standalone,
                         (ROOT / "OPEN-THIS-APP.html").read_text())


if __name__ == "__main__":
    unittest.main()
