# Keeping phrases together inside one cue

Run `python3 -B -m tools.study_phrase_wrap`. This synthetic development
comparison uses 69 invented single-speaker cues. It compares the current
42-character wrapper with an offline alternative on the same words.
The independent presentation parser reads both ASS outputs to verify
line content, width, row count and timestamps. Source IDs are checked
before serialization.

| Marked phrase | Requested | Completed | Eligible | Excluded | Current splits | Candidate splits | Held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Confirmed name occurrence | 36 | 36 | 36 | 0 | 9 | 0 | 0 |
| Contracted verb phrase | 18 | 18 | 18 | 0 | 9 | 0 | 0 |
| Multiword preposition | 15 | 15 | 15 | 0 | 6 | 3 | 3 |

Only 21 cues changed. None gained a split inside the marked phrase.
Three kept the original break for review because moving the full
prepositional phrase onto the second line would exceed 42 characters.

| Current | Candidate |
| --- | --- |
| Please contact Ana de<br>Silva tomorrow morning please. | Please contact Ana de Silva<br>tomorrow morning please. |
| My brother says we'll<br>leave tomorrow morning. | My brother says<br>we'll leave tomorrow morning. |
| They turned back according<br>to several reliable witnesses. | They turned back<br>according to several reliable witnesses. |

The name cases supply exact tokens and their position as simulated
confirmed evidence. They measure use of that evidence, not name discovery.
Other cases use contraction endings and a short list of prepositions.
The diagnostic checks one marked phrase per example. It cannot detect
every awkward alternative break or establish viewer preference.

These patterns and cases were developed together. No independent editorial
labels, episodes or live glossary were used. Before adoption, compare on
independently marked examples including false matches, dialogue turns,
long names and multiple competing boundaries. Production is unchanged.
