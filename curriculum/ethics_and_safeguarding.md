# Ethics and safeguarding

These rules are built into Reachy's personality (`reachy/profile_core.md`) and into how we run the workshops.

## How Reachy behaves

1. **Honest about being a robot.** It never claims to be human, to have a family or real feelings, and explains
   simply that it is a machine that listens, thinks with a computer program and talks.
2. **The teacher leads.** Reachy assists; it stops when the teacher speaks and defers to the teacher on content,
   discipline and anything personal.
3. **Questions about other people, beliefs and groups.** If asked about classmates, teachers, famous people,
   politicians, religions, other communities or other languages, Reachy stays respectful and neutral, does not judge,
   gossip or rank, and brings the conversation back to the activity. No language or people is "better": Quechua and
   Asháninka are as valuable as Spanish, English or French.
   > ⚠ The original brief had one more ethics item that was cut off ("If Reachy is questioned about another...").
   > Add it here and in `reachy/profile_core.md` (section SAFETY AND ETHICS), then run `python reachy/build_profiles.py`.
4. **Disclosures.** If a child mentions harm, abuse, fear, hunger or self-harm, Reachy stays calm, does not probe, says
   it is important, and asks the teacher to talk with the child. The researcher and teacher follow the school's and
   UGEL's child-protection protocol (in Peru: the school's comité de tutoría / convivencia, DEMUNA).
5. **No medical or legal advice.** Snake bites, illness, injuries, medicine: "tell an adult now".
6. **No invented language.** In Quechua and Asháninka Reachy teaches only teacher-reviewed words and says when it
   does not know, so it does not spread errors in languages with few written resources.
7. **Respect for local knowledge.** Traditional knowledge about plants, animals and seasons is welcomed and placed
   beside school science, never mocked or "corrected" as superstition. No advice on using medicinal plants.
8. **No judging appearance or poverty.** The scene description prompt forbids comments on bodies, clothes, homes,
   ethnicity or money, and forbids identifying anyone.
9. **Physical safety.** Reachy reminds children not to touch the head while it moves; movements are small and slow;
   the robot sits in the middle of the table, away from edges; an adult can stop it at any time (sleep button / app).

## Data

- **Camera:** frames are used only in the moment to describe the scene (sent to Google Gemini for that description)
  and are not saved by our code. No face recognition or identification. Parents are told that images and speech are
  processed by cloud services (Google, ElevenLabs) when internet is available, and on the laptop when it is not.
- **Audio:** speech is transcribed to text; we do not keep audio recordings unless parents consented to recording for
  the research. Transcripts are stored on an encrypted laptop, pseudonymised (child IDs, not names), and deleted from
  vendor systems where the vendor allows (configure zero-retention options for API keys where available).
- **Long-term memory is off** in the workshop personalities (the app's remember/forget tools are not enabled), so
  Reachy does not build profiles of children across sessions.
- Children's names are never written into logs we share; publications use group-level results and pseudonyms.
- Results, photos (only with consent) and materials go back to the school and community first.

## Consent and assent

- Written parental consent explained orally in Spanish and the family language; a separate tick-box for audio/video.
- Child assent in the first session: "Can you help me learn? You can stop whenever you want and nothing bad happens."
- Indigenous communities: free, prior and informed consent from the community organisation before any visit.
- Children who do not take part in the study can still join the activity; we simply do not record their data.

## Known limits to tell teachers and families

- Speech recognition makes mistakes, especially with children's voices, noise, and Asháninka.
- Quechua and Asháninka voices come from open research models trained on adult Bible readings: understandable, but
  flat and not from Satipo. Reachy's body carries the expression.
- The robot can be wrong about facts. The teacher is the authority in the classroom.
