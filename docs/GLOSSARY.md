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

## Experiments in dependency order

| Work | Comparison | Stop or proceed |
| --- | --- | --- |
| [Case restoration #410](https://github.com/saxlabdev/Captionarr/issues/410) after #409 | Replay approved spellings against unchanged dialogue. Check proper nouns, titles and acronyms. Contrast “Rose arrived” with “the rose opened”. Preserve accents, punctuation, line breaks and times. | Stop on changes beyond case, protected choices or case-insensitive word error. Report correct words damaged and abstentions. [Earlier style work](https://github.com/saxlabdev/Captionarr/issues/389#issuecomment-8237327676) found no general rule to ship. |
| [Omitted speech #399](https://github.com/saxlabdev/Captionarr/issues/399) after #409 | Group by filter, first hearing and uncertain alignment. Check actual sound on authorized, decision-changing examples. | [The earlier gap study](https://github.com/saxlabdev/Captionarr/issues/383#issuecomment-8237327038) found little recoverable material. Require a new concentration of errors before testing channel selection, overlapping windows or targeted recognition. Never fill silence from a wiki. |
| [Series memory #411](https://github.com/saxlabdev/Captionarr/issues/411) after #409 | Compare existing personal choices with a disposable model of scoped identities, verified variants and prior corrections. | Reject cross-show leakage, irreversible merges, learning from generated output or changes to excluded occurrences. |
| [Local vocabulary #412](https://github.com/saxlabdev/Captionarr/issues/412) after #409 and #411 | Replay episode versus scene and utterance selection on the same eligible vocabulary, prior history and token budget. Test one contextual feature at a time. | Count relevant hits, unrelated hints, displaced terms and unknowns. Proceed to audio only if retrieval helps without future information or hidden answers. |
| Audio verification within #412 | On disputed spans only, compare the unchanged hearing with the best scoped candidate. Include ordinary words, silence, overlap and conflicting names. Allow no change. | [Thresholding phones](https://github.com/saxlabdev/Captionarr/issues/379#issuecomment-8242495145) gave no gain in the reported split. [Choosing by sound](https://github.com/saxlabdev/Captionarr/issues/380#issuecomment-8229036995) fixed 13 and broke 43 at the reported threshold. Require a distinct hypothesis, controls and review before running. |

## What a series should remember

Extend `glossary`, `shownames`, `lookup` and `names.hint` only where a measured need remains. Keep three things separate.

- **Identity.** A local term belongs to a show, performance and applicable episode range. Distinguish characters, places, groups, titles, abilities, objects, events and phrases. Record source identity, provider, revision and permission. A shared surname, edit distance or [sound key](https://github.com/saxlabdev/Captionarr/issues/384#issuecomment-8242002900) cannot establish identity.
- **Evidence.** Keep verified spellings, aliases, pronunciation, mishearings, first known appearance and co-occurrences with their origins. An earlier verified correction can suggest a candidate. It cannot replace every similar sound. Never use a later episode to explain an earlier one in a chronological test.
- **Choice.** A person can accept, correct, exclude or revoke within scope. Preserve the original observation and record the revision that applied. Verify merge, split, refresh, permission withdrawal and rollback on disposable copies before proposing a migration. Do not replace installed files silently.

For example, “Nightguard” may be a group and “night god” two ordinary words. Prior approved mentions and the current scene may help retrieve the group. The sound and context still have to support that particular occurrence. If both readings remain plausible, preserve the hearing for review.

### Wiki boundaries

Keep decisions 0012 and 0021 in force. Fandom remains opt-in, single-user, page names only and never redistributed. Existing show matching and request limits stay intact. Test relationships such as affiliations, places and appearance ranges first with synthetic facts or separately authorized local material. Measure each feature against page names alone. This proposal adds no provider, scraping, shipped data or permission. No private show names, text, audio, prompts, paths or persistent identifiers in public reports.

## Review and release

The later [editor work](https://github.com/saxlabdev/Captionarr/issues/402) should show category, scope, source, preferred spelling, pronunciation, disputed occurrences and correction history. Let the viewer add local terms, preview a batch, block a proposed change and undo it. Test import and export with provenance, permission and conflict checks. Verify that changing three of five matching mentions survives reflow and undo restores the original bytes. Check keyboard and phone use. This remains in the editor milestone.

Before any comparison, record the hypothesis, versions, population, proposed limits, stop rule, reviewer and cost ceiling under [the testing rules](PLAN.md#how-a-change-is-tested). Report counts and uncertainty by show. For paired scorable mentions count wrong-to-right, right-to-wrong, unchanged and wrong-to-different-wrong separately. Track false insertions and missing words alongside exact names, capitalization, punctuation, word error, speaker turns, timing, break F1, fast cues and cost. Separate by-ear results from caption agreement.

For discussion only, the next checkpoints suggested in the audit are 92% exact names, at most 5% word error against captions, at most 2% missing words, sentence-end F1 of 90, break F1 of 87 and start/end agreement of 80%/68% within 250 ms. These are planning estimates. The [approved targets](PLAN.md#targets) still govern. Require independent review, untouched shows, the [release evidence](https://github.com/saxlabdev/Captionarr/issues/403) and an owner decision before changing defaults.
