# Series vocabulary — sketch (#411)

Design sketch for [#411](https://github.com/saxlabdev/Captionarr/issues/411), part of [#408](https://github.com/saxlabdev/Captionarr/issues/408). The [retrieval](GLOSSARY.md#test-when-a-spelling-becomes-available) and [history](GLOSSARY.md#exercise-reversible-choices-on-a-disposable-transcript) experiments use synthetic data. Production storage remains unchanged.

It extends the three things that [GLOSSARY.md](GLOSSARY.md#what-a-series-should-remember) keeps apart — identity, evidence, choice — over `glossary`, `shownames`, `lookup` and `names.hint`.

## Identity

One term, one record. A term belongs to a show and a dub, and to an episode range when it applies only there.

| field | meaning |
| --- | --- |
| local id | a number inside one installation; never printed or sent |
| category | person, place, organisation, title, ability, object, event, phrase |
| preferred spelling | what is shown by default |
| aliases | other accepted forms (case, punctuation, romanisation variants from the same identity) |
| pronunciation | optional hint; never decides identity |
| known mishearings | wrong forms; only ever proposed for repair |
| scope | show; dub; first and last applicable episode |
| source | provider, its record id, revision and the permission it was read under |
| state | proposed, approved or excluded |
| revision | every change keeps the state before it, who changed it and why |

## Joining forms

A form joins a term only when one of these says so:

- **a trusted source identity** — two names carry the same provider record (one Wikidata item, one wiki page, one ANN entry);
- **a person** — an explicit merge, recorded as a revision.

Never: edit distance, sound key, a shared spelling alone (homonyms), a translation, or a generated subtitle. Reboots and alternate dubs are separate identities: the same title in another show or another performance is another record. When a provider record changes or its permission is withdrawn, the forms that came from it stop applying; the revision history stays.

### When an alias can be suggested

Run `python3 -B -m unittest tests.test_study_aliases` to compare the
[vocabulary prototype](../tools/study_vocabulary.py) with the
[retrieval experiment](../tools/study_term_retrieval.py) on synthetic examples.
An alias first known in episode 8 stays hidden in episode 7 even if the character
appeared in episode 1. Provider evidence also requires a current match on provider,
record and revision. Each query supplies permissions again. Omitting them hides
provider evidence. Personal forms still need a known episode.

A merge keeps each record's source. A split carries the alias date and source to
the new proposal. If two observations share a spelling, splitting by spelling alone
is refused. Undo restores records without restoring old permissions.

The vocabulary prototype lists proposals for review. The retrieval experiment
requires approval. Their agreement tests compare approved records with the same
scope and spelling. The fixture supplies permission decisions and dates. It does
not reconstruct historical approvals or contact providers.

## Evidence is about one occurrence

- A correction is evidence about a particular occurrence: the episode, the place in the transcript (word numbers), what was written before and after, and who changed it.
- A verified mishearing becomes a candidate for review. It never authorises a global replacement.
- A generated subtitle is not independent proof of anything.
- A chronological test never uses a later episode to explain an earlier one: a term's applicable range starts where it first appears, so a spoiler boundary holds.

## Choice and undo

A person can approve, exclude, take back, merge and split within the scope. Each change is a new revision; the original observation stays, and the revision that applied is recorded. Taking back restores the state before it.

The editor checks stay as [GLOSSARY.md](GLOSSARY.md#review-and-release) states: changing three of five matching mentions must survive reflow, and undo must restore the original bytes.

## Synthetic cases before storage

- homonyms: one spelling, two identities — no join; each occurrence asks;
- shared surnames: two families — no join;
- reboot: same title, another show — separate records;
- alternate dub: same show, another performance — separate scope;
- stale lookup: the provider record changed or the permission went — its forms no longer apply;
- spoiler boundary: a term first appears at episode N — nothing from N+1 decides episode N;
- merge and split round trip; exclude and take back; every revision keeps the state before it.

## Rehearsing a reversible import

The [migration proposal](https://github.com/saxlabdev/Captionarr/issues/411#issuecomment-8264470239)
starts with a read-only view of existing personal choices. Run
`python3 -B -m unittest tests.test_study_choice_migration` to exercise this step on temporary databases.
Only the [fixture](../tests/test_study_choice_migration.py) adds the view to the migration sequence.

Select the latest row per name or term and full scope **before** interpreting its text.
For example, a viewer changes Orin to Orrin, then Oren, then resets the choice. Filtering out
SQL NULL values first would restore Oren. The latest row has SQL NULL text, which means
the inherited spelling applies again. An exclusion applies only to its own choice row.
Keep distinct scopes separate even when their visible spellings match.

The fixture checks current choices and lookup behavior with permission on and off, interrupted
steps in both directions, backup integrity and repeated rebuilds. Downgrade removes only the
view. Later choices recorded in the original tables survive. The old reader refuses the trial
version, so a mixed-version deployment would require coordination.

### Refuse a downgrade that would discard history

A second test-only step adds a journal containing revision numbers, actions, actors and reasons.
It represents evidence the older schema cannot retain. It is insufficient to rebuild an identity
or replay a correction. A viewer can undo a batch of edits and get the original text back while
the approval, edit and undo still belong to the history.

Check for any journal row inside the same write transaction that drops the journal and changes
the schema version. In the fixture an empty journal permits rollback. A nonempty one stops the
first down step and leaves the newer version intact. The test inserts a revision from another
connection after the backup finishes. Restoring that backup would discard the later edit.
Keep the newer database and reader together after refusal. Do not clear history to force rollback.

This rehearsal creates no new identity or dub assignments. A lossless downgrade for new edits
remains unproven. Test it on disposable copies before enabling writes.
Keep backups, mappings, private spellings and revision history local. Recheck source permissions
on restore. The trial does not authorize an installation upgrade.

## Not decided here

The storage schema and its migration (a separate proposal, reversible, with privacy boundaries); the editor surface ([#402](https://github.com/saxlabdev/Captionarr/issues/402)); sources, permissions and redistribution (decisions 0012 and 0021 stand); and whether any of it is built at all unless a measured need remains ([#408](https://github.com/saxlabdev/Captionarr/issues/408)).
