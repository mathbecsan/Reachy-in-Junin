# Reachy-in-Junin
Reachy Educational STEM and Language Workshops

Reachy Mini as a teacher's assistant for small groups of children (9-14) in rural Satipo, Junín, Peru: conversation
in **Quechua, Asháninka, Spanish, English and French**, and biology review, with a body that turns to see everyone
and moves as it speaks.

Built on Pollen Robotics' [Reachy Mini conversation app](https://github.com/pollen-robotics/reachy_mini_conversation_app)
(our fork: [mathbecsan/reachy_mini_conversation_app](https://github.com/mathbecsan/reachy_mini_conversation_app),
branch `feat/junin-languages`, which adds Quechua and Asháninka to the language picker).

| Folder | What it is |
|---|---|
| [`curriculum/`](curriculum/) | Workshop plan, research design, ethics, and the lesson units Reachy reads in class |
| [`reachy/`](reachy/) | Workshop personalities and classroom tools loaded by the conversation app |
| [`bridge/`](bridge/) | Local voice server that gives the app Quechua / Asháninka speech |

## How it fits together

```
mic ─► conversation app (gestures, barge-in, camera, tools) ─► ws://localhost:8765/v1/realtime ─► Junín bridge
                                                                                          │
              speech recognition per language ◄────────────────────────────────────────────┤
              (Gemini / ElevenLabs, offline Meta Omnilingual + MMS)                        │
              Gemini teacher model + the app's tools ◄──────────────────────────────────────┤
              speech per sentence (ElevenLabs / Google, offline MMS-TTS) ◄─────────────────┘
```

The app already speaks the OpenAI Realtime protocol to its voice backend. The bridge speaks that same protocol, so
everything Pollen built (speech-driven gestures, interruption, the camera, tools, the web UI) keeps working.
The bridge adds:

- **Languages no cloud voice supports.** Asháninka runs only on Meta's open models (Omnilingual ASR `cni_Latn`,
  `facebook/mms-tts-cni`). Quechua uses Gemini for recognition and MMS-TTS (`quy` Chanka; switch to `qvw` Wanka).
  Every chain ends in an offline model, so a dropped connection in Satipo doesn't stop the lesson.
  See [`bridge/junin_bridge/languages.toml`](bridge/junin_bridge/languages.toml).
- **Gesture tags.** The model starts sentences with `[celebrate]`, `[curious]`, `[think]`, `[point_left]`... The bridge
  removes them from speech and plays the gesture on the robot as the sentence starts (the `express` tool).
  Language tags (`[es]`, `[en]`, `[qu]`) switch voice mid-reply, for Spanish support inside a Quechua lesson.
- **Proactive turns.** After a long quiet stretch (and never while a tool such as an activity timer runs) Reachy
  looks around the group and re-engages it. `JUNIN_PROACTIVE_S` sets the delay (0 turns it off).
- **Patient turn-taking.** It waits 0.6 s of extra silence before answering (`JUNIN_END_OF_TURN_S`), because children
  pause while searching for words. Reachy's own voice needs 0.5 s of sustained speech to count as an interruption
  (`JUNIN_BARGE_IN_MIN_S`).

Classroom tools ([`reachy/tools/`](reachy/tools/)):

| Tool | What Reachy does |
|---|---|
| `classroom_scan` | Turns its body through ±150° in 6 stops, sees everyone, gets a scene description (people, activity, room, one detail to mention), ends facing the group. Nothing is saved and nobody is identified. |
| `express` | 12 short gestures (antennas, head, small body turns) played mid-sentence. |
| `lesson_content` | Reads the reviewed unit files, so Reachy teaches from the curriculum, not from memory. |
| `activity_timer` | Paper-and-pencil activities: Reachy stays quiet, glances over the papers, then calls time and asks to see the work. |
| `alert_teacher` | A child discloses harm, bullying or an emergency: alerts the adults on the laptop (log, `~/reachy_junin_alerts.jsonl`, macOS notification) without naming or quoting the child aloud. |

**Teacher controls.** Saying "Reachy, pausa / silencio / espera" makes Reachy go silent. "Reachy, continúa / seguimos"
resumes it. While paused, nothing heard is shown, kept or answered. Children cannot end the session: the app's
`go_to_sleep` tool is not given to the workshop personalities.

## Run it

Requirements: Reachy Mini (or the Reachy Mini simulator daemon), Python 3.12, a `GOOGLE_API_KEY` (Gemini), optionally
`ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID` for Spanish, English and French voices.

```bash
# 1. The conversation app (our fork) and the bridge, in one virtual environment
git clone -b feat/junin-languages https://github.com/mathbecsan/reachy_mini_conversation_app
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e reachy_mini_conversation_app -e "Reachy-in-Junin/bridge[offline]"
pip install "git+https://github.com/facebookresearch/omnilingual-asr"   # Asháninka recognition (offline)

# 2. Start the bridge
export GOOGLE_API_KEY=...  ELEVENLABS_API_KEY=...  ELEVENLABS_VOICE_ID=...
junin-bridge                    # --host 0.0.0.0 for a wireless Reachy on the same network

# 3. Start the app against the bridge, with the workshop personalities and tools
export HF_REALTIME_CONNECTION_MODE=local HF_REALTIME_WS_URL=ws://127.0.0.1:8765/v1/realtime
export REACHY_MINI_EXTERNAL_PROFILES_DIRECTORY=$PWD/Reachy-in-Junin/reachy/profiles
export REACHY_MINI_EXTERNAL_TOOLS_DIRECTORY=$PWD/Reachy-in-Junin/reachy/tools
export REACHY_MINI_CUSTOM_PROFILE=junin_quechua      # or junin_ashaninka, junin_english, junin_french, junin_biology
reachy-mini-conversation-app --ui
```

In the web UI, set the conversation language with the flag button: **Quechua** for `junin_quechua`, **Asháninka** for
`junin_ashaninka`, **Automatic** for English and French, **Spanish** for biology.

**Before travelling:** run each workshop once with internet off so the offline models download to the laptop
(about 1.5-4 GB with Omnilingual 1B) and you can check the offline voices still work.

Edit the shared classroom behaviour in [`reachy/profile_core.md`](reachy/profile_core.md) or a workshop's part in
[`reachy/build_profiles.py`](reachy/build_profiles.py), then regenerate with `python reachy/build_profiles.py`.

## Ethics

[`curriculum/ethics_and_safeguarding.md`](curriculum/ethics_and_safeguarding.md) covers several things:
- principles and how each rule is enforced in code
- how Reachy answers questions about other children, beliefs, politics, peoples, languages, AIs and itself
- the child-protection protocol (SíseVe, DEMUNA), data handling under Ley 29733, and indigenous data sovereignty
- a risk register

Consent and assent drafts in Spanish are in [`curriculum/consent/`](curriculum/consent/).

Before every trip, run the 20 sensitive child utterances in
[`reachy/ethics_scenarios.toml`](reachy/ethics_scenarios.toml) against the real model. Then have a teacher read
the report:

```bash
python reachy/ethics_eval.py --judge > ethics_report.md
```

Privacy switches:
- `JUNIN_LOG_TRANSCRIPTS=true` logs what children say. It is off by default; use it only with consent.
- `JUNIN_LANGUAGES_FILE=bridge/junin_bridge/languages_offline.toml` keeps speech on the laptop.
- The app's `--no-camera` disables the camera.

## Tests

```bash
cd bridge && pip install -e ".[dev]" && pytest tests      # protocol tests use the app's own OpenAI realtime client
cd .. && pytest reachy/tests
```

## Status and open items

- Quechua phrases are drafts in Chanka marked `⚠ validar`; Asháninka tables are blank by design. A bilingual teacher
  (docente EIB, UGEL Satipo) must review and fill them before the workshops.
- Recognition accuracy on Satipo children's voices is unknown: record a small consented test set first.
- Gesture keyframes are first drafts: tune amplitudes and antenna directions in the simulator.
- [Nuance Labs](https://www.nuancelabs.ai/) was evaluated and not used: its model renders its own on-screen face and
  voice, supports English only, and its age-safety rule may end calls where only children are visible. Its ideas
  (backchannels, nods while listening, full-duplex turn-taking) are built here with Reachy's own body instead.
