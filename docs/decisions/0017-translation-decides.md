# 0017 · The translation decides between two hearings

Accepted by the owner · 28 December 2026 · Extends [decision 0016](0016-name-correction-on.md), which stays

**Decision.** Where an episode is heard a second time for its names, a fixed rule also decides at the other words that differ. The hearing that shares more words with the translated lines of the moment is taken. No model is asked, and nothing leaves the computer for it. It is on wherever name correction is on, and there is no switch of its own.

**Context.** Misheard words were to be repaired by a language model ([#293](https://github.com/saxlabdev/Captionarr/issues/293)). The owner asked whether code and logic could do it instead, and chose this after seeing both results.

**Measurements.** On the same 54 episodes of 11 shows that were used before, each run once by rules that were fixed first. [The record](../benchmarks/2026-12-28-translation-rule.md) has the rest.

| | Word errors | Places right / wrong | Names fixed / broken | More invented names |
| --- | ---: | ---: | ---: | ---: |
| Before | 11,250 | | | |
| **The rule** | **10,955** | 241 / 53 | 73 / 0 | 12 |
| A hosted model | 10,977 | 217 / 39 | 81 / 0 | 5 |

**This goes further than the test.** The plan of [#317](https://github.com/saxlabdev/Captionarr/issues/317), agreed with Hermes, makes the rule a default only after unused shows confirm it, or by a decision of the owner who has seen the result. This is that decision.

| Option | Why, or why not |
| --- | --- |
| **The rule, on** | About as good as the model on words, free, and no dialogue is sent away. **Chosen** |
| The rule, off until unused shows are tested | It needs two such shows, and one is left |
| A hosted model | More careful with names, but it costs money and gets the dialogue. It also missed the limit of its own test |

**Risks and limits.**

- About one choice in six that changes the errors is wrong, and a show that nobody tested can get worse.
- More names are invented: 12 in 54 episodes.
- An episode without a second hearing gains nothing. That is one without a translation, without names, or where the lookup is not allowed.

**Going back.** Take the permission back on the page Access, which ends name correction too, or let `Episode.correct` use `second.Names` again. The first hearing is stored unchanged. The test on unused shows stays necessary before 1.0. If the rule fails there, it goes off for everybody until the owner decides anew.
