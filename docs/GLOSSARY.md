# Which spoken terms can Captionarr get right more often?

[Track the work in #408](https://github.com/saxlabdev/Captionarr/issues/408) · [Current priorities](PLAN.md#now-the-subtitles) · [Decisions](DECISIONS.md)

This is a proposal for the names work in [#337](https://github.com/saxlabdev/Captionarr/issues/337). Start with the subtitle a viewer sees. For each wrong name, find where it first went wrong, whether a later stage fixed it and whether that fix survived. A source earns its place by improving spoken occurrences without damaging other dialogue.

## Starting point

Freeze the comparison at `ec5d583` or record a newer baseline before testing. Since [#406](https://github.com/saxlabdev/Captionarr/pull/406), a lookup suggests names for review. A person can accept a spelling, correct it, exclude it or take the choice back. A translation can help find a chosen term in an episode. It cannot decide between hearings. Keep the current repair setup, personal choices and permissions fixed. Re-enabling either automatic rule in decisions 0016 and 0017 needs the owner.

| Earlier observation | Implication for the next test |
| --- | --- |
| [80 episodes](https://github.com/saxlabdev/Captionarr/issues/337#issuecomment-8232337267) had 565 wrong occurrences under a caption-derived proxy. Of those, 157 differed only in case, 188 were absent and 220 had different words. | Repeat the breakdown after the fallback. These are historical counts. The proxy misses names and includes ordinary words. It cannot prove what was spoken. |
| Of the 220 substitutions, 64 were already selected, 55 known but unselected, 76 only in translation and 25 in neither source nor translation. | Separate source coverage from selection and from recognition. A selected hint can be truncated before the recognizer sees it. |
| [Added translation names](https://github.com/saxlabdev/Captionarr/issues/337#issuecomment-8235038493) improved some names but missed two limits. [Infoboxes](https://github.com/saxlabdev/Captionarr/issues/386#issuecomment-8242485116) added 475 spellings and covered none of 96 missed names. | Hold vocabulary size fixed. Do not repeat the expansion or add wiki fields by default. |
| [Four previously unused shows](https://github.com/saxlabdev/Captionarr/issues/292#issuecomment-8249779775) improved on names but missed the extra-name and presentation limits. | Vary one feature at a time. These shows are now used. Preserve a separate untouched set by franchise. |

### What the 43-episode replay tells us

Hermes reported [the full run](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8267652417)
and [the run without names or translation](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8267745144)
from the earlier #292 comparison. Both used the same 2,303 reference mentions and a caption-derived
judging list. These historical results predate the fallback. They cannot isolate a wiki effect.

| Finished output | Scorable | Exact | Case only | Different | Absent | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Without names or translation | 1,877 | 1,244 | 134 | 472 | 27 | 426 |
| Full run | 1,929 | 1,704 | 96 | 103 | 26 | 374 |

The [paired replay](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8268719610)
aligned both finished outputs at **1,832 of 2,303 mentions**. On that shared set, exact agreement
rose from 1,214 (66.3%) to 1,615 (88.2%). Of the 422 gains, 369 had different words and 53
differed only in case. Of the 21 losses, 19 became different words, one changed case and one
became absent. The following table reconstructs the reported transitions.

| Without names or translation ↓ / Full run → | Exact | Case only | Different | Absent | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exact | 1,193 | 1 | 19 | 1 | 1,214 |
| Case only | 53 | 79 | 1 | 0 | 133 |
| Different | 369 | 12 | 79 | 1 | 461 |
| Absent | 0 | 0 | 0 | 24 | 24 |
| Total | 1,615 | 92 | 99 | 26 | 1,832 |

Another 45 mentions aligned only without names or translation, 97 only in the full run and
329 in neither. The raw increase of 460 exact matches includes **401 net gains on shared
mentions** and a difference of 59 among one-sided matches (89 versus 30). No gain or loss
can be assigned to an individual one-sided match. Unmatched output increased from 11 to 19
and ambiguous output from 274 to 322. The stricter alignment here has different denominators
from the [original scorecard](PLAN.md#now-the-subtitles). Its results do not replace the release checks.

**Next decisions.** All 24 shared omissions in the comparison run remained absent in the full
run. Check speech and filtering evidence under #399 before attributing omissions to vocabulary.
Of the 92 shared casing errors left in the full run, 79 were already casing errors. Test a
narrow casing intervention before expanding the wiki. The paired totals do not identify which
show contains those 79 mentions.

- Show 4 accounts for 75 of 96 casing errors. Report #410 separately for this show and the
  other three. A repeated spelling could dominate the result. Count distinct terms as well.
- Show 2 accounts for 14 of 22 losses from reconstructed first hearing to final output in the
  full run. Check repair decisions there before expanding vocabulary. This is a within-run
  comparison. The saved evidence cannot establish which hints were sent to a second hearing.
- The [alignment follow-up](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8270131743)
  at `bbb55b5` split the 336 tied mentions in the full run. All optimal paths agreed on a
  position for 275, disagreed for 58 and always deleted three. None hit the size limit.
  The other 38 unresolved mentions had no paired window. Raising the size limit would recover
  none of these cases. Keep all 374 excluded. Before considering any scoring change, audit
  whether the stable positions actually correspond to the same speech, separately by show.

## First deliverable · an account of every occurrence

[Issue #409](https://github.com/saxlabdev/Captionarr/issues/409) starts with made-up episodes, no network, no new hearing and no model calls. Inspect what the current code retains before proposing storage. Reuse the [omission reasons](https://github.com/saxlabdev/Captionarr/pull/405), alongside the first hearing, available name choices, actual prompt, correction decisions and emitted ASS. The aggregate trace alone cannot locate an individual word.

1. Freeze the episode manifest, cut, audio track, model, repair answers, glossary revision, prompt budget, renderer and scorer. Record missing artifacts. Keep the reference outside all input preparation, retrieval and correction. Use it only for evaluation after generating output.
2. Match each reference occurrence once in playback order. Use time and word alignment to distinguish repeats. Keep a multiword name together. Do not use cue position alone. Leave ambiguous matches unresolved. Count unmatched output mentions separately and exclude unresolved pairs from definitive error counts.
3. Give each scorable mention exactly one final outcome. Exact includes explicitly accepted forms. Case only requires the same words and punctuation. Absent means no aligned output. Different covers the remaining substitutions. Record the first observed divergence and the final loss separately. Unknown intermediate evidence stays unknown.
4. For a substitution, check availability, permission, exclusion, selection, prompt truncation, recognition, repair and rendering in order. For a missing mention, distinguish no evidence of speech, recognized then removed, and an alignment gap. Never infer that a translated line proves speech.
5. For each show, reconcile requested episodes with delivered, skipped, held, failed and pending work. Reconcile reference counts with exact, case only, absent, different and unresolved. Report unmatched output, fixes, damage and exclusions next to the rate. Keep the established character list and the broader caption proxy in separate tables.

### Synthetic acceptance example

The following are invented, independent mentions. Times and identities in a real run stay local.

| Reference | First hearing | Finished | Expected outcome |
| --- | --- | --- | --- |
| Mira | Mira | Mira | Exact, preserved |
| North Vale | north vale | north vale | Case only, one occurrence |
| Mira | Mira | omitted by opening filter | Absent, damaged after recognition |
| Mira | Mirror | Mira | Exact, fixed |
| Alden | Alden | Arden | Different, damaged in repair |
| Ren twice in overlapping dialogue | unclear | unclear | Two unresolved occurrences |
| No reference mention | no name | Tavi | One unmatched output mention |

Expected totals are seven reference occurrences, five scorable, two exact, one case only, one absent, one different and two unresolved. One was fixed and two were damaged. The extra output does not increase the denominator. A test with no scorable names must report the rate as unavailable. Repeat with a missing prompt snapshot, a joined correction, duplicate timestamps and withdrawn permissions.

**Decision after the count.** Rank recoverable occurrences by show, frequency and failure stage. Estimate an upper bound before buying another hearing. If there are no meaningful eligible cases, publish that result and stop that experiment.

### Run the synthetic comparison

[study_occurrences.py](../tools/study_occurrences.py) compares two **already aligned** JSON snapshots. It has no access to the library, the recognizer or the scorer's hidden tracks. The caller supplies timing and word anchors for the same cut and performance. The tool does not extract terms from ASS, infer alignment from raw speech or verify who spoke. This first contract is for synthetic tests. A private comparison still needs a reviewed extraction method and authorization.

Run the [worked example and boundary cases](../tests/test_study_occurrences.py) from the repository root.

```sh
python3 -B -m unittest tests.test_study_occurrences
python3 -B tools/study_occurrences.py evidence.json answers.json characters
```

For the second command, save the following as `evidence.json`. Each outer element is one show in manifest order. Its list contains every requested episode once. Use disposable episode keys unique across shows. The state is delivered, reused, held, failed, skipped, cancelled or pending. Only delivered and reused episodes carry rows.

```json
[[{"episode":"demo","state":"delivered","rows":[
  {"ms":[500,900],"words":[2,4],"first":"north vale","final":"north vale","mention":true},
  {"ms":[1200,1600],"words":[6,7],"selection":"sent","first":"Mirror","second":"Mira","repair":"Mira","final":"Mira","mention":true},
  {"ms":[2200,2600],"words":[9,10],"first":"Mira","omission":"opening","final":""},
  {"ms":[2900,3100],"words":[12,13],"final":"Tavi","mention":true}
]}]]
```

Freeze the evidence before opening the separately held `answers.json`. Its rows name the accepted forms for each occurrence. No answer text may be used to generate a candidate, select hints or infer what was actually sent.

```json
[{"episode":"demo","rows":[
  {"ms":[500,900],"words":[2,4],"forms":["North Vale"]},
  {"ms":[1200,1600],"words":[6,7],"forms":["Mira"]},
  {"ms":[2200,2600],"words":[9,10],"forms":["Mira"]}
]}]
```

Expect three scorable references, one exact, one case only, one absent and one extra output. One correction helped and one previously correct mention was lost. The exact rate is one third. Use a separate invocation and separate files for the broader `proxy` lens. The lens argument labels supplied annotations and does not construct either list.

| Evidence | Interpretation |
| --- | --- |
| `ms`, `words` | Half-open integer ranges from picture start in milliseconds and on a shared, zero-based word alignment. These are never cue numbers. Each row covers one span, including all words of a multiword name. Join split readings upstream. Use the same alignment for both files. |
| `first`, `second`, `repair`, `final` | Observed wording at each stage. The second hearing is a proposal. Repair means the wording after decisions. Final is required. Null means unknown, an empty string means observed absence. Whitespace is normalized. Punctuation is significant. |
| `mention` | Set true for every independently identified output term to count unmatched output. Other spans can carry ordinary words or empty output. Incomplete mention annotation undercounts extras. |
| `selection` | Record the last verified evidence for this span using unavailable, permission, excluded, common, no_translation, unselected, selected, budget, sent or unknown. Budget means truncated. Sent requires the actual request. Without evidence tying a term to the span, leave it unknown. |
| `omission` | For an absent final only, use voice, opening, repeat, stock or song from the original word indices where one filter explains the loss. Otherwise leave unknown. |

Both ranges must overlap, with a unique match in each direction. Missing rows, unknown final text and ties remain unresolved. A known output term involved in a tie is ambiguous, never an extra. A missing reference file entry for delivered work increments `missing_reference`. Duplicate episode keys and answer episodes outside the manifest are errors.

Check coverage before comparing shows. `supplied_references` counts all supplied mentions. Subtract
`excluded_references` by episode state to recover `references` for delivered or reused episodes.
Subtract unresolved mentions to recover `scorable`. A held episode with ten supplied mentions adds
ten exclusions and zero omissions. Missing answers have no known mention count.

For different words only, `different_paths` groups counts by selection and then by the outcomes
of first hearing, second hearing and repair, in that order. For example, `sent` with
`exact/different/different` means the first hearing was correct, the alternative and repair were
wrong and the final wording was different. It does not prove the alternative caused the loss.
An unavailable stage stays `unknown`. Sum each selection's paths to recover its
`different_by_selection` count. The ASS adapter has no selection evidence.

Per-show counts omit zero buckets. Rates are fractions or null for no scorable mentions. `changes` compares first with final. `first_divergence` and `last_loss` describe observed stages, never causation. A missing repair snapshot can hide a transition. `fixes_undone` requires a wrong first hearing, exact repair and wrong final. Stage and selection counts cover scorable references only. Reports omit wording, episode keys and paths. Keep the manifest private to interpret show order.

**Evidence inventory.** [recognition.py](../captionarr/recognition.py) exposes stored words and requests. [repair.py](../captionarr/repair.py) exposes readings for known decisions. [render.py](../captionarr/render.py) can return an omission map during rendering. The printed filter totals do not reconstruct that map. A current glossary or an intended hint list cannot establish historical selection, permission or prompt truncation.

### Extract outcomes from finished ASS dialogue

[study_ass_terms.py](../tools/study_ass_terms.py) is a separate, read-only diagnostic for a single frozen episode. It derives the final wording and identifies output mentions without a hand-written row for each occurrence. The [synthetic tests](../tests/test_study_ass_terms.py) include repeated names, simultaneous speakers, split and joined cards, aliases and timing gaps.

```sh
python3 -B tools/study_ass_terms.py finished.ass withheld.ass names.json --style Dialogue --reference-style Default
```

Freeze the output, cut, time origin, dialogue styles and independent judging list before opening the reference. The list is a JSON object such as `{"Mira": ["Lady Mira"], "North Vale": [], "Tavi": []}`. Use the same list on both sides. Spellings use the same Unicode NFKC normalization and straight apostrophes as visible dialogue. A normalized spelling may belong to only one identity, ignoring case. List possessive forms explicitly when they should count. The program never builds a vocabulary from the answer file. Keep inputs private. The CLI prints counts and rates only. Invalid input returns 2 with a generic error.

Optionally add `--first first.ass --first-style Default` for an earlier subtitle with the same timing origin. Use a frozen, unedited first hearing for recognition comparisons. Otherwise changes describe only the difference from that earlier subtitle. Without either earlier evidence source, the first stage and change counts are unknown. Repeat style flags for multiple dialogue styles. Without a style, mixed-style files are rejected. Use the actual style names in each file.

1. Extract visible dialogue independently using the caption scorer's ASS filters. Report excluded events and words. Find the longest listed spelling per turn, including wrapped lines. Internal punctuation matters. Outer sentence marks are outside the spelling. A name split across separate events is outside this first extractor's vocabulary match. Ordinary uses of listed words can still count.
2. Group cues that overlap in time. Align words in playback order with unit edit costs. An accepted alias is one term. Match or substitute only across overlapping cue times. A unique deletion inside a paired window counts as absent. This says nothing about whether anyone spoke the word.
3. Leave a whole window unresolved if it has no counterpart, overlapping cues on either side, tied best alignments or more than 250,000 word pairs. Count listed outputs there as ambiguous. In resolved windows count a name replacing an ordinary word or inserted separately as unmatched. A name replacing another name is one substitution.
4. Join independently aligned first and final results by reference word position. The exact rate excludes unresolved mentions. Always inspect the denominator, unresolved reasons, ambiguous outputs and exclusions. A shifted cut can make even a unique match misleading.

The four counts in `tie_or_limit_detail` sum to `unresolved_by_reason.tie_or_limit`.
Missing counts mean zero. In a paired report, inspect each output separately.

| Count | What happened to a listed reference mention |
| --- | --- |
| `size_limit` | The window exceeded 250,000 word pairs. No alignment was attempted. |
| `same_position` | All minimum-cost alignments paired it with the same output position. |
| `always_deleted` | Every minimum-cost alignment left it without an output word. |
| `ambiguous_position` | Optimal paths differed on the output position or whether a match existed. |

For example, aligning “Wait wait Mira” with “Wait Mira” leaves two ways to drop a word.
Both place Mira at the same position. Conversely, aligning one Mira with two copies leaves
two possible positions even though both spellings agree. The [synthetic checks](../tests/test_study_alignment.py)
enumerate short paths independently. All four groups stay unresolved. Agreement on a position
does not establish that the words match or that the speech was correctly timed. The [43-episode replay](#what-the-43-episode-replay-tells-us) reports the observed split.

This measures agreement on a supplied list. Keep the diagnostic separate from official scores and the broader proxy.

### Pair two finished outputs

For the same episode, cut and time origin, supply both finished files and one frozen judging list.
Use synthetic fixtures unless the comparison has been registered and authorized.

```sh
python3 -B tools/study_ass_terms.py candidate.ass withheld.ass names.json --baseline baseline.ass --style Dialogue --baseline-style Dialogue --reference-style Default
```

Each output aligns independently to the same reference stream. `coverage` partitions every
listed reference mention into `both`, `baseline_only`, `candidate_only` or `neither`.
Each side's `outcomes` includes its own unresolved mentions. Only `both` contributes to
`transitions`, in baseline/candidate order, and to the paired exact rates. For instance,
`different/exact` adds one gain and `exact/case_only` adds one loss. With no shared mentions
the rates are null. Sum counts within each show before computing rates. Inspect unmatched
and ambiguous outputs separately. This mode compares finished captions and cannot double
as a reconstruction using `--first` or `--state`.

### Replay the saved first hearing and corrections

Instead of an earlier ASS, use `--state` with a **closed, standalone copy** of the state folder containing `state.db`. Never point this at a running installation. The database must be a consistent snapshot from the same schema version. SQLite immutable mode cannot see pending changes. The tool refuses WAL, shared memory and journal sidecars. If they exist, obtain a complete offline backup. Do not remove them.

```sh
python3 -B tools/study_ass_terms.py finished.ass withheld.ass names.json --state frozen-state --style Dialogue --reference-style Default
```

The adapter checks the exact ASS bytes against the installed and intended digests of verified subtitle deliveries. A renamed copy can match. No match or multiple distinct matching revisions stops the comparison. It checks the recorded stream against the transcript, verifies the original recognition request fingerprint and reads only decisions named by the delivery. An edited file or invalid decision is an input error. It does not read the original video, call a speech service, migrate the database or write subtitles.

Before opening the answer file, the adapter reconstructs three versions in memory using
the current default cue layout. It starts with stored words, applies word replacements,
then applies whole-line replacements. The JSON labels these `first`, `word_repair` and
`repair`. These estimates omit historical layout, voice masks and suppression filters.
The final stage uses the actual delivered file.

Use `repair_paths` to follow each scorable mention through those four stages. For example,
`different/exact/different/different` shows a word fix lost at the line step and still
wrong on delivery. The earlier combined view can count that occurrence as unchanged.
Conversely, `exact/different/exact/exact` shows a line rewrite recovering a word loss.

`repair_steps` counts adjacent transitions under `word`, `line` and `delivery`. Each sums to
`scorable`. A transition into exact is `fixed`, out of exact is `damaged`, and two exact
readings are `preserved`. Two non-exact readings count as `still_wrong` even if the wording
changed. A missing alignment on either side is `unknown`. Unresolved final mentions stay
excluded throughout. A change in alignment can look like a wording change. Inspect the
original audio before blaming a decision or a filter.

With `--state`, `first_prompt_paths` groups scorable mentions by the verified **first**
request. Each path gives first hearing, reconstructed repair and delivered outcome, in
that order. For example, `listed` with `different/exact/exact` means an accepted spelling
was in the request, the first hearing differed and the repair survived delivery.
An `exact/different/different` path flags a possible repair regression for listening.
Sum all paths across buckets to recover `scorable`. Unresolved mentions stay out.

- `listed` matches a full comma-space-delimited entry against the judging list including
  aliases. `case_variant` matches only after lowercasing. Both use the scorer's normalization.
- `unlisted` means no matching entry in a recognized names or hotwords list. It does not
  distinguish unavailable vocabulary, exclusions and budget truncation.
- `empty` means the saved prompt was empty. `unknown` includes missing prompts, free text
  and malformed lists. The delimiter cannot distinguish a comma inside a name from a separator.

A prompt describes the request as a whole. It cannot establish that a particular span
received that context. In a two-hearing run the first prompt may be empty by design.
Do not count those rows as failed name retrieval. No prompt text is printed.

The saved first request does not prove which names reached a second hearing. Second hearing, selection and omission causes stay unknown in this mode. Only separately verified evidence can fill them in the snapshot contract. Keep database copies private.

### Test protecting one name during a line rewrite

The [historical replay](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8267652417)
reported 22 initially exact mentions damaged by delivery. Of the 22 tracked losses, 21
were already visible at combined repair and one appeared later. The
[concentration report](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8268797599)
puts 14 damaged mentions across two identities in show 2. Therefore at least 13 of those
14 were wrong by combined repair. The totals cannot distinguish word decisions from line
rewrites. They also show 58 fixes in that show, so disabling all repair risks losing gains.

Run `python3 -B -m unittest tests.test_study_line_guard` for a
[synthetic comparison](../tools/study_line_guard.py). Freeze invented accepted rewrites
with a separate list of preferred and suspect spelling pairs for one show and dub.
Use only disjoint single words. The experiment requires one matching substitution with
unchanged word count, unique forms, spaces on both sides and unchanged immediate neighbours.
Otherwise all three alternatives keep the rewrite. The experiment trusts the supplied
pairs. It cannot verify their source, dates, scope or meaning.

Given “Tell Mira we need the blue boat.” rewritten to “Tell Mirror we need the blue coat.”,
compare keeping the rewrite, vetoing it entirely and restoring only Mira. Score against
each possible answer separately after freezing.

| Intended words | Rewrite errors | Veto errors | Selective errors |
| --- | ---: | ---: | ---: |
| Mira, coat | 1 | 1 | 0 |
| Mirror, coat | 0 | 2 | 1 |

These are alternate labels on one example. Equal weighting hides one gain and one loss.
Report improved and worsened lines separately. Word errors ignore case and punctuation,
while exact lines require identical text. No rule runs on delivered subtitles. Before
testing on episodes, verify actual line-stage losses and independently dated choices.
Check ordinary-word negatives and unrelated dialogue changes by ear.

### Count repeated errors across episodes

The [43-episode report](https://github.com/saxlabdev/Captionarr/issues/409#issuecomment-8267652417)
counts 75 casing errors on show 4 and 14 first-to-final losses on show 2. Those totals do not
reveal whether the same name recurs. Run the [concentration diagnostic](../tools/study_concentration.py)
once per show and dub, on synthetic material until a separate evaluation is authorized.

```sh
python3 -B tools/study_concentration.py plan.json withheld.json --state frozen-state
```

Use the [case replay](#replay-approved-capitalization-offline-410) episode and reference arrays.
Put the frozen `names` judging object in the plan alongside `episodes`. The withheld file supplies
only `references`. Every reference must identify exactly one candidate digest. No capitalization
edits are made. The same closed snapshot requirements and reconstruction limits apply.
Omit `--state` for finished captions alone. All scorable first hearings are then unknown.

For each category, `distinct` counts judging identities after combining accepted aliases.
`largest` and `largest_share` describe the most frequent identity's contribution to that category.
`singletons` counts identities affected once. `recurring_across_episodes` counts those affected in
at least two episodes. Only aggregate numbers leave the tool. Ordinary uses can still count.

To test whether a review could have preceded a repeated mistake, add `"chronological": true`
to the plan and a strictly increasing positive integer `episode` to every episode entry.
Candidate order determines playback order. References join by digest in any order.
The optional `case_timing` counts partition all scorable case-only errors.

| Count | Meaning |
| --- | --- |
| `first_episode` | All errors in the first episode with a casing error for that identity |
| `new_form` | A later episode has an error on a spelling with no earlier casing error |
| `repeated_form` | A previous episode had a casing error on the same spelling, ignoring case |

For example, two errors on Mira in episode 1 and two on Lady Mira in episode 2 give
two first-episode errors and two new-form errors. One error on each in episode 3 gives
two repeated forms. Exact or unresolved mentions do not start an error history.
The repeated count is a ceiling for the narrow strategy of reviewing a spelling only
after its first casing error. A repeated form may still be ambiguous, excluded or unsafe
to edit. Never use these reference-derived groups to generate approvals.

A damaged mention was exact in the reconstructed first hearing and wrong in the finished output.
The damage rate uses only scorable mentions with an exact first hearing. A missing denominator
gives null. `case_and_damaged` measures overlap, so never sum the two categories without accounting
for it. Inspect repair and final outcomes for the losses separately. Unknown repair evidence
cannot establish when a change happened.

## Experiments in dependency order

| Work | Comparison | Stop or proceed |
| --- | --- | --- |
| [Case restoration #410](https://github.com/saxlabdev/Captionarr/issues/410) after #409 | Replay approved spellings against unchanged dialogue. Check proper nouns, titles and acronyms. Contrast “Rose arrived” with “the rose opened”. Preserve accents, punctuation, line breaks and times. | Stop on changes beyond case, protected choices or case-insensitive word error. Report correct words damaged and abstentions. [Earlier style work](https://github.com/saxlabdev/Captionarr/issues/389#issuecomment-8237327676) found no general rule to ship. |
| [Omitted speech #399](https://github.com/saxlabdev/Captionarr/issues/399) after #409 | Group by filter, first hearing and uncertain alignment. Check actual sound on authorized, decision-changing examples. | [The earlier gap study](https://github.com/saxlabdev/Captionarr/issues/383#issuecomment-8237327038) found little recoverable material. Require a new concentration of errors before testing channel selection, overlapping windows or targeted recognition. Never fill silence from a wiki. |
| [Series memory #411](https://github.com/saxlabdev/Captionarr/issues/411) after #409 | Compare existing personal choices with a disposable model of scoped identities, verified variants and prior corrections. | Reject cross-show leakage, irreversible merges, learning from generated output or changes to excluded occurrences. |
| [Local vocabulary #412](https://github.com/saxlabdev/Captionarr/issues/412) after #409 and #411 | Replay episode versus scene and utterance selection on the same eligible vocabulary, prior history and token budget. Test one contextual feature at a time. | Count relevant hits, unrelated hints, displaced terms and unknowns. Proceed to audio only if retrieval helps without future information or hidden answers. |
| Audio verification within #412 | On disputed spans only, compare the unchanged hearing with the best scoped candidate. Include ordinary words, silence, overlap and conflicting names. Allow no change. | [Thresholding phones](https://github.com/saxlabdev/Captionarr/issues/379#issuecomment-8242495145) gave no gain in the reported split. [Choosing by sound](https://github.com/saxlabdev/Captionarr/issues/380#issuecomment-8229036995) fixed 13 and broke 43 at the reported threshold. Require a distinct hypothesis, controls and review before running. |

### Compare vocabulary order on synthetic windows (#412)

Run `python3 -B -m unittest tests.test_study_local_hints`. The [replay](../tools/study_local_hints.py)
uses one show, dub and episode per call. All six orders start with the same approved, permitted
whole spellings. Use the same time unit for the window, translation and unchanged first hearing.
Only fully contained spans count as local. With no translation all six lists stay empty.

1. **Episode** uses `names.hint` on the episode translation. The fixture supplies no other episodes'
   translations, partial names or aliases. This is a controlled comparison of ordering.
2. **Local** moves unambiguous names in the window to the front, preserving episode order within
   each group. The episode list still determines eligibility, including common-word suppression.
3. **History** starts with local order and prioritizes unique matches to verified corrections from
   earlier episodes. Check transcript revision and original word positions. Abstain when the
   hearing already matches a preferred spelling or more than one identity fits. Never add a name
   from outside the episode list or change the hearing.
4. **Relationship** starts over from local order. A unique direct match can promote a related
   episode name after the direct matches. No second hop is allowed.
5. **Appearance** also starts from local order. Promote an eligible episode name after the direct
   matches when the current episode is inside its documented appearance range.
6. **Phrase** starts from local order. Look for a previously verified mishearing of two or
   more alphabetic words inside one first-hearing span. Require a unique approved target
   already present in the local translation hints. Ignore case and selected punctuation at
   the edges. Never join spans or skip punctuation between words. Abstain on overlapping
   preferred names or conflicting verified matches. Keep the same prompt limit.

For example, with one slot and both Alden and Miravale in the scene, the episode ranking
may favor Alden. A verified correction of “mirror veil” can promote Miravale when the
first hearing says “Find mirror veil, please.” Whole-span history misses this match. If
the relevant name was Alden, the same promotion costs a correct hint. Compare both
`gained` and `displaced` against local order. The synthetic example demonstrates how a
choice changes. Only a separate listening test can establish what was said.

For the [synthetic wiki tests](../tests/test_study_wiki_signals.py), supply `relations` and
`appearances` with show, dub, identity numbers, availability episode and source revision.
Only `fact_sources` permits these observations. A name permission in `live` alone is insufficient.
Use invented facts only. Neither ordering reads wiki pages or changes the page-name-only boundary.
Both preserve the order of direct local matches, including when those matches fill the budget.
Compare each independently with local order. An appearance range is a ranking hint, never proof
that someone spoke a name.

Each arm stops at the first complete prompt prefix over budget. Freeze all orders before
using separate relevance labels. Compare episode to local and local to history. With one slot,
two mentions of Alden elsewhere outrank one nearby Mira. Local order gains one hit when Mira is
relevant and loses one when Alden is relevant. Report both gains and displacements alongside
unrelated hints. These are spelling counts per window. They cannot establish subtitle accuracy.

#### Match the local speech model’s budget

For synthetic plans with a locally provisioned speech model, call
`freeze_model(plans, folder, "large-v3")` with the actual catalogue name and the folder containing
its `tokenizer.json`. The [replay](../tools/study_local_hints.py) checks the size and SHA-256 from
the [catalogue](../tools/provision_model.py) and the library version from
[requirements-speech.txt](../requirements-speech.txt). It loads the checked bytes once. It never
downloads a file, loads model weights or starts recognition. This verifies the tokenizer only.

All windows use Captionarr’s Whisper budget. Count the leading space and comma-separated names
together without special tokens. A prefix exactly at the limit fits. An oversized prefix stops
selection even if a later name is shorter. The [unit tests](../tests/test_study_hint_budget.py)
use a deterministic substitute to exercise the boundary without optional dependencies.

To reproduce the synthetic large-v3 check, use the ordered strings `Mira0` through `Mira99`
without zero padding. With tokenizers 0.23.3, the first 67 names consumed 200 tokens and the
first 68 consumed 203. Counting whitespace-separated words would admit all 100. This measures
prompt capacity only.

#### Read the per-show results

The [synthetic examples](../tests/test_study_local_hints.py) call `freeze(plans, budget=..., count=...)`
before passing any labels to `coverage(frozen, labels)`. Each plan supplies the replay arguments for
one episode with `windows` replacing `window`. Use nonoverlapping half-open integer ranges and the
same budget and counter throughout. Keep the frozen orders private. Each label pairs a
`(show, dub, episode, start, end)` key with a set of relevant spellings. An empty set confirms that
none are relevant. An absent key leaves the window unscored. Duplicate and unmatched labels fail.

Reports follow the first appearance of each show and dub in the plan. `windows` counts all windows.
`no_translation` counts windows from episodes without any translation text, including unlabelled
windows. Each order's `empty` count covers labelled windows with no hints. Coverage divides total
relevant hits by total relevant spellings across labelled windows. With a zero denominator it is
unavailable. A spelling counts once per window. Local compares with episode order. Each extra signal compares with local order, so
history can displace a hit gained by local ranking even when history matches the episode result.

Keep the experiment synthetic until a current post-fallback baseline, approved cohort and independent review
of the limits are in place. No recognition pass, provider calls or production changes.

### Replay approved capitalization offline (#410)

Use synthetic fixtures until the [proposed trial](#proposed-case-trial-for-independent-review)
has an authorized cohort, a frozen baseline and independent agreement on limits.
Run `python3 -B tools/study_case.py plan.json withheld.json` once per show and dub.
Freeze the candidate files and approvals before consulting any answers. A reviewer must verify scope,
source, dialogue styles and exclusions. A digest binds the candidate bytes but cannot establish their provenance.

Example `plan.json` (replace the placeholder with the candidate file's lowercase SHA-256 digest):

```json
{
  "approved": ["Mira", "North Vale"],
  "excluded": ["Mira Bay"],
  "ambiguous": ["May"],
  "episodes": [{"file": "candidate.ass", "sha256": "<candidate digest>", "styles": ["Dialogue"]}]
}
```

Example `withheld.json` for scoring only. Each reference points to exactly one **candidate** digest.
Paths are relative to the containing manifest. Keep both manifests and all captions private.

```json
{
  "names": {"Mira": [], "North Vale": []},
  "references": [{"file": "reference.ass", "sha256": "<candidate digest>", "styles": ["Default"]}]
}
```

The replay only raises lowercase letters with reversible one-character mappings inside plain dialogue.
It skips line and sentence starts, markup, speaker labels and conflicting or acronym approvals.
An uppercase acronym inside a compound such as NASA-Xray also blocks the approval.
Every component of an excluded or ambiguous phrase is protected everywhere, so even standalone Mira
is blocked in this example. Rose, Hope, King and Light are always blocked. Supply other ordinary uses
and conflicting identities explicitly. The tool cannot infer meaning from context.

Read the aggregate JSON alongside the abstention counts. Capitalization compares aligned words to
the reference. Exact terms use the separate canonical spellings and aliases from the ASS comparison
above, so the two measures can disagree. Include possessive forms in the judging list when needed.
Report words fixed and damaged separately, plus changes still wrong or unaligned. In the synthetic
test, correcting “mira” while capitalizing ordinary “atlas” leaves the overall score flat and damages
one correct word. Review such false positives per show. Both WER fields share one alignment after
verifying identical normalized word sequences. Stop on any structural or word change, damage to a
protected choice or a failed check. No subtitle is written and no score enables a production rule.

#### Measure what one review helps in later episodes

Use the same command and withheld format with a chronological plan for one show and dub.
Freeze all choices independently of the answer file. Put only spellings known before the first
episode in `approved`. Use `approve_after` for explicit viewer decisions and `withdraw_after`
to remove an active decision by its exact spelling. Neither list is inferred from subtitles.

```json
{
  "chronological": true,
  "approved": ["Tavi"],
  "excluded": [],
  "ambiguous": [],
  "episodes": [
    {"episode": 1, "file": "one.ass", "sha256": "<digest one>", "approve_after": ["Mira"]},
    {"episode": 2, "file": "two.ass", "sha256": "<digest two>", "withdraw_after": ["Mira"]},
    {"episode": 3, "file": "three.ass", "sha256": "<digest three>"}
  ]
}
```

Here Mira can change only in episode 2. Positive episode numbers must increase. Use one playback
order across seasons. Exclusions and ambiguous words apply throughout. A new approval sharing a
word with a fixed approval is refused because a longer match could suppress an existing edit.
Withdrawals apply only to later additions. The experiment cannot verify who supplied the choices.

Freeze both versions before opening the answer key. A chronological report gives three
comparisons against the same references.

| Section | Before | After |
| --- | --- | --- |
| `counts` | Original output | All eligible choices |
| `starting_choices` | Original output | Fixed choices only |
| `after_review` | Fixed choices only | Fixed choices plus earlier viewer decisions |

Check each comparison directly. If “north vale” becomes “North vale” and then “North Vale”,
the first step fixes a word but leaves a changed, incorrect term. It counts under
`terms_changed_wrong` in `starting_choices`. The second step earns the term fix.
Subtracting the overall and incremental term gains would miss that partial edit.

An episode with a corrected word and a damaged word counts in both `episodes_helped` and
`episodes_harmed`, and once in `episodes_both`. Use `episodes_with_damage` to include damage
to a listed term even when the reference word improves. `episodes_with_uncertain_edits` counts
episodes with at least one unaligned changed word, still-wrong changed word or changed term
that remains incorrect. The groups can overlap. Review the underlying counts separately.
A static plan returns only the overall comparison. No report authorizes a production change.

## What a series should remember

Extend `glossary`, `shownames`, `lookup` and `names.hint` only where a measured need remains. Keep three things separate. The sketch for [#411](https://github.com/saxlabdev/Captionarr/issues/411) is in [VOCABULARY.md](VOCABULARY.md).

- **Identity.** A local term belongs to a show, performance and applicable episode range. Distinguish characters, places, groups, titles, abilities, objects, events and phrases. Record source identity, provider, revision and permission. A shared surname, edit distance or [sound key](https://github.com/saxlabdev/Captionarr/issues/384#issuecomment-8242002900) cannot establish identity.
- **Evidence.** Keep verified spellings, aliases, pronunciation, mishearings, first known appearance and co-occurrences with their origins. An earlier verified correction can suggest a candidate. It cannot replace every similar sound. Never use a later episode to explain an earlier one in a chronological test.
- **Choice.** A person can accept, correct, exclude or revoke within scope. Preserve the original observation and record the revision that applied. Verify merge, split, refresh, permission withdrawal and rollback on disposable copies before proposing a migration. Do not replace installed files silently.

For example, “Nightguard” may be a group and “night god” two ordinary words. Prior approved mentions and the current scene may help retrieve the group. The sound and context still have to support that particular occurrence. If both readings remain plausible, preserve the hearing for review.

### Test when a spelling becomes available

Run `python3 -B -m unittest tests.test_study_term_retrieval` for the
[synthetic retrieval experiment](../tools/study_term_retrieval.py) in #411.
A character appears in episode 1. An independently approved alias becomes available
in episode 8. A correction verified during episode 8 can first suggest a candidate
in episode 9. A later verification delays that suggestion further. Word positions
are zero-based with an exclusive end. Check the exact original words and transcript
revision before reusing the correction.

The fixture supplies pre-confirmed links, approval dates in episode order and a set
of permitted source revisions. It assumes these inputs are trustworthy. It returns
every matching identity for review, including ties. It cannot establish provider
trust, infer links, reconstruct past approvals, write subtitles or measure accuracy.
Revoking the preferred spelling's source suppresses the whole candidate until review.
Revoking an alias source alone removes that evidence.

### Wiki boundaries

Keep decisions 0012 and 0021 in force. Fandom remains opt-in, single-user, page names only and never redistributed. Existing show matching and request limits stay intact. Test relationships such as affiliations, places and appearance ranges first with synthetic facts or separately authorized local material. Measure each feature against page names alone. This proposal adds no provider, scraping, shipped data or permission. No private show names, text, audio, prompts, paths or persistent identifiers in public reports.

### Exercise reversible choices on a disposable transcript

Run `python3 -B -m unittest tests.test_study_history` for the [history experiment](../tools/study_history.py).
It starts with five identical words. A viewer selects the first, third and fifth for a two-word spelling.
The test wraps the result at three widths and checks all five positions. Taking back those selections
preserves a later edit to the second word. Restoring the original snapshot instead restores every
choice and the original rendered bytes at the original width. Both operations append a revision.
A stale revision, mismatched transcript or invalid position rejects the entire batch.

One history covers one show, dub, episode and frozen transcript. An explicit merge links a pair
with equal episode ranges. Each retains its own approvals, exclusions and edits after merge and
split. The preview checks current eligibility again after any restore. The fixture supplies that
eligibility. A second fixture passes single-word edits to the ASS renderer in memory.
It checks the transcript key and all original words before preparing readings. At widths 20, 32
and 42 it checks every cue against its source positions, reads back the serialized dialogue and
compares the complete bytes after undo with the original render at each width. The fixture trusts
the supplied transcript key for timing identity. Persistent history, larger groups, the editor
and undo against externally edited files still need separate verification.

## Proposed case trial for independent review

**Question.** Can a spelling approved after an episode improve exact matches in later episodes
without changing an already correct word? The historical 43 episodes informed this question.
They are development material. The #292 results cannot serve as the current baseline.

1. **Before scoring**, record the exact post-fallback build, renderer and scorer versions,
   authorized episode list in playback order, cut, dub, styles, file digests and independent
   reviewer under #410. Keep identifying details local. Use all eligible episodes of the four
   development shows with a frozen current output. Record omissions and reasons. If only
   historical output exists, report the missing baseline and stop. Budget zero paid calls,
   no new recognition, no provider requests and no installed file writes.
2. **Freeze the intervention.** Leave out answer captions while preparing inputs. Use only
   documented personal choices with known scope and decision time. Keep exclusions and ambiguous
   words fixed. Compare unchanged output, spellings known at the start, and the same list plus
   decisions effective after each episode. Without a dated decision history, the last comparison
   is unavailable. Never reconstruct approvals from the error list.
3. **Score once** against the same held-out references and independent judging list. The primary
   comparison is later decisions versus starting choices. Report word and term fixes and damage,
   unaligned edits, edits still wrong, abstentions and unresolved mentions for every show and dub.
   Report episodes helped, harmed and both. Show the total with and without show 4 to check
   whether a single show accounts for the improvement.
4. **Proposed limits.** Stop on any non-case edit, changed word sequence, timing or wrapping,
   protected edit, or damage to a previously correct word or term in either comparison.
   Treat any changed unaligned or still-wrong word as unresolved risk. Require zero such edits
   and at least one additional exact term in each of two shows before proposing a broader test.
   A gain confined to one show warrants a show-specific investigation. Missing evidence or no
   eligible changes is inconclusive. These are proposed screening criteria, not release thresholds.

For a synthetic rehearsal, or after approval for the private trial, supply one chronological
plan and withheld key per show for the same dub. Fix the show order before looking at results.
Use the original show 4 in the last position regardless of its current score.

```sh
python3 -B tools/study_case.py --four-shows \
  plan1.json key1.json plan2.json key2.json plan3.json key3.json plan4.json key4.json
```

The tool freezes all four replays before opening any key and refuses repeated candidate
digests across shows. Verify show identities and decision dates separately. Different files
can describe the same episode. The `shows` array preserves input order. `all_shows` and
`without_show_4` sum counts for each comparison. Divide summed exact counts by summed
scorable terms for a pooled rate when the denominator is positive. In each comparison,
`shows_with_net_exact_gain` counts shows where exact mentions increased. Check damage and
uncertainty separately even when that count is high. The report makes no approval decision.

Record independent agreement and owner approval of regression limits under the
[testing rules](PLAN.md#how-a-change-is-tested) before testing. Even a successful screen
requires separate validation on untouched shows and an owner decision before changing defaults.

## Review and release

The later [editor work](https://github.com/saxlabdev/Captionarr/issues/402) should show category, scope, source, preferred spelling, pronunciation, disputed occurrences and correction history. Let the viewer add local terms, preview a batch, block a proposed change and undo it. Test import and export with provenance, permission and conflict checks. Verify that changing three of five matching mentions survives reflow and undo restores the original bytes. Check keyboard and phone use. This remains in the editor milestone.

Before any comparison, record the hypothesis, versions, population, proposed limits, stop rule, reviewer and cost ceiling under [the testing rules](PLAN.md#how-a-change-is-tested). Report counts and uncertainty by show. For paired scorable mentions count wrong-to-right, right-to-wrong, unchanged and wrong-to-different-wrong separately. Track false insertions and missing words alongside exact names, capitalization, punctuation, word error, speaker turns, timing, break F1, fast cues and cost. Separate by-ear results from caption agreement.

For discussion only, the next checkpoints suggested in the audit are 92% exact names, at most 5% word error against captions, at most 2% missing words, sentence-end F1 of 90, break F1 of 87 and start/end agreement of 80%/68% within 250 ms. These are planning estimates. The [approved targets](PLAN.md#targets) still govern. Require independent review, untouched shows, the [release evidence](https://github.com/saxlabdev/Captionarr/issues/403) and an owner decision before changing defaults.

### Check a serialized ASS or SRT file (#400)

[study_presentation.py](../tools/study_presentation.py) reads an ASS or SRT file as text, without the renderer, and prints counts only: cues, empty output, lines and widths (over 42), exposure (under 5/6 s, over 7 s), gaps and overlaps, bounds, fast runs above 20 and above 17 characters a second, skipped events by reason (never their text) and the unmeasured frame rate — `--fps` adds the 20-frame least in milliseconds.
