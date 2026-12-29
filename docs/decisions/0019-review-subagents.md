# 0019 · Review subagents count as independent

Accepted by the owner · 29 December 2026 · Changes one rule of [decision 0005](0005-independent-review.md), whose other rules stay · Narrowed by the owner the same day, [see below](#exception)

**Context.** Changes to publication, stored data, spending or scoring needed a reviewer of a different kind, or a person. The owner had to carry each request to another agent by hand, and work waited for it. The owner wants to go on without other agents.

**Decision.** A review subagent counts as an independent reviewer for every change, also if it is of the same kind as the author. These conditions make it one:

- It is started only to review, and had no part in the work.
- It gets the requirements and the exact commits, and not the conversation of the author.
- It reads the change and runs checks itself.
- It posts its review itself and names the agent, session, exact commit and commands run, as every reviewer does. The author does not relay an approval.

## Exception

Added on 29 December 2026, after the owner was asked about it directly: **for publication, stored data and scoring, a review subagent does not count.** They need Claude Code, Codex, Hermes or Antigravity (Gemini) of another kind than the author, or a person. A fault there is hard to undo, or hard to notice. Spending is not in the exception, because only the owner approves it anyway.

The rest of this record is as it was accepted first. The second option below is what holds now, but for spending.

**Options.**

| Option | Why, or why not |
| --- | --- |
| **Review subagents count for every change** | No waiting, and a review of every version. **Chosen** |
| They count except for publication, stored data, spending and scoring | That was the rule. These changes went on waiting for another agent |
| No independent review | Reviews keep finding real faults |

**Evidence.** No measurement compares reviewers of the same kind with those of another kind.

**Risks and tradeoff.** Two agents of one kind are likely to miss the same things, as decision 0005 says. The author also writes the request and so chooses what the reviewer is told. Passing checks, tests on real episodes before a claim about quality, and the decisions that only the owner makes are still required. An agent of another kind may review at any time, and its findings count as before.

**Going back.** The owner can replace this record at any time. Reviews made under it stay valid.
