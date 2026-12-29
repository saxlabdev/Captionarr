# Architecture decisions

Accepted direction from the December 2026 owner interview. The choices below guide implementation. Supporting measurements remain the responsibility of each change.

1. [Independent project and clean installation](0001-transition.md)
2. [Versioned speech, edits and delivery](0002-revisions.md)
3. [Single coordinator and optional providers](0003-processing.md)
4. [Evidence and privacy](0004-evidence.md)
5. [Who may review whom](0005-independent-review.md)
6. [Episodes that already have dub captions](0006-existing-captions.md)
7. [How an episode is identified and stored](0007-identity-store.md)
8. [How a sidecar is staged, replaced and recovered](0008-publication-atomicity.md)
9. [Signs, songs and secondary text priority](0009-presentation-priority.md)
10. [Threat model for the local web UI and API](0010-web-ui-threat-model.md)
11. [Community glossary release files and personal overrides](0011-community-glossary-files.md)
12. [Where glossary spellings may come from, and what may be shipped](0012-glossary-data-sources.md)
13. [What the web interface is built with](0013-web-interface.md)
14. [Who may open Captionarr](0014-administrator-access.md)
15. [Names of a show from ANN and Wikidata](0015-name-lookup.md)
16. [Name correction is on where the lookup is allowed](0016-name-correction-on.md)
17. [The translation decides between two hearings](0017-translation-decides.md)
18. [The names of the library come first, and AniList is a source](0018-names-before-hearing.md)
19. [Review subagents count as independent](0019-review-subagents.md)
20. [A language model repairs the lines, for everybody](0020-repair-for-everybody.md)
21. [Names from a Fandom wiki, for an installation with one user](0021-fandom-name-source.md)
22. [Posters from the operator's own services](0022-posters.md)

To supersede a record, add a dated proposal with status, context, considered options, measurements, risks, tradeoffs, reversal plan, approver and link to the prior record. Preserve the history. Changes to strategy or protected decisions go to the owner.
