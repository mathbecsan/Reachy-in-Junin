# Research design

**Working title:** Supporting in-person small-group conversation with a proactive, embodied AI teaching assistant:
Reachy Mini in rural Satipo, Peru.

## Problem

Rural classrooms in Satipo have one teacher for many students, little speaking practice in second and heritage
languages, and few chances for every child to talk. Most educational AI is a screen for one user, in a dominant
language. We study a different setting: a small robot at the centre of a table, speaking with a *group* of children,
in their languages, that notices who has not spoken and brings them in.

## Research questions

1. **Participation.** Does a proactive, embodied assistant (one that turns to see everyone, invites quiet children
   and runs activities) distribute speaking turns more evenly across a small group than a reactive one that only
   answers when spoken to?
2. **Embodiment.** Do coordinated gestures (antennas, head, body turns) timed with speech change children's
   attention, understanding and willingness to answer?
3. **Language and identity.** How do children respond to a robot that speaks Quechua, or that asks them to teach it
   Asháninka? Does it change their attitude to using their heritage language at school?
4. **Learning.** Do short sessions with Reachy support review of vocabulary and biology concepts (pre/post)?
5. **Teachers.** How do teachers integrate an AI assistant into their lessons, and where do they want it to stop?

## Design

Mixed methods, within-school, counterbalanced:

- **Conditions** (biology and English sessions): *Proactive-embodied* (full system: scans, gestures, invitations to
  quiet children, proactive check-ins) vs. *Reactive* (same voice and content; no proactive turns, no scanning;
  gestures limited to the app's defaults). Each group experiences both, in counterbalanced order, on different units.
  Heritage-language sessions always run the full system (the research there is qualitative).
- **Participants:** students aged 9-14 in 1-2 schools (target 40-60 children, groups of 4-6), their teachers (2-6).
- **Setting:** classroom table; teacher present at all times; one researcher observing and operating the laptop.

## Measures

| Construct | Measure | Source |
|---|---|---|
| Participation equity | speaking turns and speaking time per child, Gini coefficient across the group | session transcripts + manual coding of who spoke (no voiceprints) |
| Engagement | gaze toward Reachy / task, coded from 10-s samples | researcher observation sheet (video only with consent) |
| Learning | 10-item picture-based pre/post quiz per workshop, read aloud | paper |
| Attitudes | 5-item smiley-face scale on using their language, liking science, comfort talking | paper, read aloud in Spanish or the heritage language |
| Perceptions of Reachy | short group interview ("What did Reachy do well? What would you change?") | audio notes, with consent |
| Teacher view | semi-structured interview at the end; daily 3-question log | interview notes |
| System | speech-recognition error rate on a consented test set; latency; failures and fallbacks | bridge logs |

## Analysis

Turn-distribution Gini and per-child turns compared between conditions with mixed-effects models (child within
group within school). Pre/post quiz gains with paired tests. Thematic analysis of interviews and observation notes,
with a bilingual local collaborator. Report speech-technology limits honestly, especially for Asháninka.

## Procedure per school

1. Permissions: university IRB; UGEL Satipo and school director; for Asháninka communities, the community authority
   (jefe de la comunidad / organización indígena such as CARE or CECONSEC) before contacting families.
2. Parent meeting: explain the project orally in Spanish and the family language, show Reachy, written consent.
3. Child assent at the first session, in simple words, with the option to stop at any time.
4. Workshops (see `workshop_plan.md`), quizzes on day 1 and day 10.
5. Return results to the school and community in a visit and a short illustrated booklet in Spanish and the
   heritage language; leave the reviewed phrase lists and lesson materials with the teachers.

See `ethics_and_safeguarding.md` for data handling and child protection.
