# 0021 · Names from a Fandom wiki, for an installation with one user

Accepted by the owner · 29 December 2026 · Changes the Fandom rule of [decision 0015](0015-name-lookup.md) and [decision 0012](0012-glossary-data-sources.md), for one kind of installation only

**Decision.** An installation whose operator is also its only user may read the names of a show from that show's public Fandom wiki, after a permission of its own on the page Access, off until given. Only page names are read: no article text, no image, no list goes into the repository, a release or another installation. An installation with more than one user does not get this source.

**Context.** [Decision 0015](0015-name-lookup.md) refused Fandom because the host's terms forbid a robot or retrieval program reading its content; [decision 0012](0012-glossary-data-sources.md) holds the rule for glossary sources. That was written for a product other people install. The owner here is the only user of his installation, and accepted the conflict himself on 29 December 2026. The name correction passed with names from fan-wiki page names ([record](../benchmarks/2026-12-25-name-corrections.md)) and with the shipped ANN and Wikidata lookup ([record](../benchmarks/2026-12-26-name-sources.md)).

**Rules.**

- **Permission.** A share of its own in [`captionarr/sharing.py`](../../captionarr/sharing.py), named on the page Access and off until given: the recipient is the show's wiki, and what is sent is its address.
- **Which wiki.** The operator names the wiki for the show. No search by title: Fandom's site search answers a program with a browser challenge (checked 29 December 2026), and 0015 already forbade guessing by title.
- **What is read.** Page names under the wiki's character categories (`api.php`, `list=categorymembers`); no article text.
- **Where it stays.** `show_name` with `service = 'fandom'`, like the other sources; `lookup.forget("fandom")` deletes it.

**Risks and tradeoff.**

- **The terms still forbid it.** This record does not say otherwise: it records that the owner takes that on for an installation with one user, and that the source is offered to nobody else.
- **The host may block or change.** Then the source rests and says so like any other.
- **Fan lists hold minor names and fan spellings;** they go through the same selection and review as every other name.
- **Not measured yet:** what Fandom adds over ANN + Wikidata + AniList on the used shows. The count-only test comes first ([#337](https://github.com/saxlabdev/Captionarr/issues/337)).

**Going back.** Take the permission away and forget the service; nothing else changes.
