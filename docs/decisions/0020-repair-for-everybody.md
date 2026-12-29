# 0020 · A language model repairs the lines, for everybody

Accepted by the owner · 29 December 2026 · Replaces, where they differ, the offline default in [Product](../../PRODUCT.md), [Providers](../PROVIDERS.md) and [Quality](../QUALITY.md), and the end of C38 in the [roadmap](../ROADMAP.md) · Two exceptions to [Providers](../PROVIDERS.md) accepted by the owner the same day, [see below](#exceptions)

**Decision.** Every subtitle line goes to a language model at OpenRouter, ten at a time, with the translation of the same moment and the names of the episode. What comes back replaces the line if its length is similar. There is no switch. **Without a key for OpenRouter and the permission on the page Access, no subtitle is made,** and the reason is shown.

## Exceptions

Added on 29 December 2026, after the owner was asked about them directly: **two rules of [Providers](../PROVIDERS.md) do not hold for this provider.** The rest of that page holds as written.

- **No capability probe.** The admission order says no step may be skipped or reordered. No synthetic clip is sent before the first episode; the answer is checked instead: whole, one line for each line, and of similar length (0.6 to 1.5 times the line).
- **The ledger is made with the library.** `paid_request` is created by the migration with the rest of the library, not as a step of its own when the provider is enabled. Its down step drops the table, so a downgrade and then an upgrade starts the three limits from zero; the backup taken before the change keeps the rows.

**Context.** The owner asked for the best of DubTitlerr and for one clear default before anything becomes a choice. Its repair had never been tested here. Only a model that picks between two hearings had been, and it did not pass.

**Options.**

| Option | Why, or why not |
| --- | --- |
| **Always on, and it stops when something is missing** | Everybody gets the subtitles that were measured. **Chosen** |
| Always on, and it goes on without repair | Worse subtitles, and nobody would notice why |
| A switch | Hardly anybody finds one, and two setups have to be measured |
| DubTitlerr's own repair | About 2,900 lines of code that choose lines and refuse answers. The short version scored as well or better |

**Evidence.** [The test](../benchmarks/2026-12-29-line-repair.md): word error 6.62% to 6.33% and names right 87.8% to 93.3% on 54 episodes of 11 used shows. Unseen shows are not tested yet.

**Limits.** At most 0.05 dollars for an episode, 2 dollars in a day and 10 dollars in 30 days. An episode of 25 minutes costs about 0.003 dollars. The author chose these numbers, and the owner can change them.

**Risks and tradeoff.**

- **A paid service is part of the default,** and there is no complete offline path any more. Hearing stays on your own computers.
- **The lines and their translation leave the computer.** Only providers that say they do not keep them are used. OpenRouter also sees the internet address.
- **The model can write a wrong word that sounds right.** The heard words stay in the store.
- **The model can be withdrawn or change its price.** Then nothing new is made until another one is measured. Finished subtitles stay.

**Going back.** Remove the step in `tools/demonstrate_episode.py`. The heard words are kept, so subtitles can be made again without hearing anything.
