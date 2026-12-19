# Reachy in Junín: workshop plan

Workshops where Reachy Mini works as a **teacher's assistant** for small groups (3 to 8 students, aged 9 to 14) in
rural schools of Satipo province (Junín, Peru). The classroom teacher always leads. Reachy reviews and practises
topics the teacher has taught, keeps every child in the conversation, and runs short hands-on activities.

## 1. Which languages, and why

| Workshop | Role in the project | Why it fits Satipo |
|---|---|---|
| **Quechua (Runasimi)** | Heritage-language conversation and pride | Many families in Satipo came from highland Junín, Huancavelica and Ayacucho; grandparents speak it, children often understand but rarely speak it. Reachy speaks Southern Quechua (Chanka), welcoming Wanka words children bring from home. |
| **Asháninka** | Children teach Reachy (learning by teaching) | Asháninka is Satipo's largest Indigenous language. No AI speech service supports it and language models write it poorly, so Reachy is the student and the children are the experts. This puts their language at the centre and avoids teaching them errors. |
| **English** | First foreign language (A1 beginner) | Part of the Peruvian Currículo Nacional (Inglés como lengua extranjera) in secundaria, rarely with enough speaking practice in rural schools. Conversation with Reachy gives every child speaking turns. |
| **French** (optional) | One or two "taster" sessions | Motivating and close to Spanish, but outside the national curriculum, so not worth a full unit sequence. Offer it as a reward session or if a school asks. |

**Recommendation:** run Quechua *or* Asháninka depending on the community (ask the UGEL Satipo and the school which
languages the children's families speak; in Asháninka communities run Asháninka, in colonist towns such as San
Pedro or Mazamari run Quechua), plus English for everyone, plus Biology. Spanish is the bridge language in all of
them; children can always fall back on it.

## 2. Workshop sequence (2-week field visit, one school)

| Day | Morning (primaria, 9-11 years) | Afternoon (secundaria 1°-2°, 12-14 years) |
|---|---|---|
| 1 | Meet Reachy: teacher demo, safety rules, consent check, baseline quiz | same |
| 2 | Heritage language U1 (greetings) | English U1 (hello, names) |
| 3 | Heritage language U2 (feelings) | English U2 (how are you, feelings) |
| 4 | Biology B1 (living things) | Biology B1 |
| 5 | Heritage language U3 (family) + English U3 | Heritage language U3 + English U3 |
| 6 | Biology B2 (plants of the chacra) | Biology B2 |
| 7 | Heritage language U4 (numbers and nature) | English U4 (numbers, colours, animals) |
| 8 | Biology B3 (animals) + B4 (food webs) | Biology B4 + B5 (water cycle) |
| 9 | Heritage language U5-U6 (small talk, writing) + English U5-U6 | same |
| 10 | Biology B6 (health) + B7 (conservation), end quiz, children's feedback, goodbye ceremony | same |

Each session: **45 minutes, one group of 4-6 students around the table**, the teacher present. Rotate groups so every
child gets at least six sessions. Shorten everything for 9-year-olds (two activities instead of three).

## 3. Shape of every session (Reachy follows this through its personality and lesson units)

1. **Opening (3 min).** Reachy turns all the way around (`classroom_scan`), greets the group, mentions one thing it
   sees, waves. It reminds them not to touch its head while it moves.
2. **Warm-up (5 min).** Review last session with a quick game (repeat after me, or "who remembers...?").
3. **New content (10 min).** Short model, choral repetition, then individual turns rotating around the table.
   Reachy turns its head to give the turn to each side (`[point_left]`, `[point_right]`).
4. **Conversation practice (10 min).** Mini dialogues: Reachy with one child, then pairs while Reachy listens.
5. **Paper activity (10 min).** Reachy asks them to take a sheet of paper and a pencil, explains the task, starts
   `activity_timer`, looks over their papers, then invites volunteers to show their work to its camera.
6. **Closing (5 min).** One question per child, celebration (`[celebrate]`, a small dance), goodbye in the
   workshop's language. Every few minutes during the session Reachy scans again to include quiet children.

## 4. Learning outcomes

**Heritage language (Quechua / Asháninka):** by the end, each child can greet and say goodbye, say their name and
where they are from, say how they feel, name 5 family members, count to 10, name 10 plants and animals from their
surroundings, hold a 4-turn small talk exchange, and write 3 short sentences. Affective outcome: children report
more pride in using the language (pre/post smiley scale).

**English (A1):** greet, introduce themselves, ask and answer "How are you?", "What's your name?", "How old are
you?", "Where are you from?", numbers 1-20, 8 colours, 10 animals, 10 foods from the chacra, "I like / I don't like",
and write a 4-line self-introduction.

**Biology (Ciencia y Tecnología, competencia "Explica el mundo físico basándose en conocimientos sobre los seres
vivos..."):** review of living things, plants, animals and classification, food chains and ecosystems of the
Selva Central, the water cycle and rivers, health and hygiene, and conservation of their forest.

## 5. Units Reachy reads (`curriculum/units/`)

| Folder | Units |
|---|---|
| `quechua/` | u01 greetings and names, u02 feelings, u03 family, u04 numbers, colours and nature, u05 small talk (likes, daily life), u06 writing |
| `ashaninka/` | u01 greetings (children teach Reachy), u02 family and community, u03 forest, river and animals, u04 numbers and colours, u05 small talk, u06 writing a little dictionary |
| `english/` | u01 hello, u02 how are you, u03 family, u04 numbers, colours, animals, u05 food and likes, u06 writing about me |
| `french/` | u01 bonjour (taster), u02 animals and numbers (taster) |
| `biology/` | b01 living things, b02 plants, b03 animals, b04 food chains and ecosystems, b05 water cycle and rivers, b06 health and hygiene, b07 conservation of the forest |

Every phrase in Quechua and Asháninka must be **checked by a bilingual teacher (docente EIB) from the area before
the workshops**. Lines marked `⚠ validar` are drafts; Asháninka lines left blank are for the local teacher to fill.
Reachy is instructed to teach only what is written in these files.

## 6. Preparing in Satipo (first two days)

- Meet the UGEL Satipo EIB specialist and the school director; confirm languages, grades, topics already taught.
- Review all unit files with a bilingual teacher; fill the Asháninka tables; switch Quechua to Wanka spellings if
  that is what families use (and set `qvw` codes in `bridge/junin_bridge/languages.toml`).
- Record a 20-minute consented speech test set (teachers, and children only with parental consent) to measure how
  well speech recognition understands local voices before relying on it.
- Test the room: noise, where the group sits (Reachy needs people within its 300° view), internet strength;
  pre-download the offline models so a dropped connection never stops the lesson.
