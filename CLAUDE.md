# Claude Code

Start with [AGENTS.md](AGENTS.md). For a pipeline change, link the issue to a measurable behavior in [Quality](docs/QUALITY.md). State the inputs, before and after results, affected shows, regression risks and fallback. Ask an independent reviewer to reproduce the key case. For other work, follow the same shared workflow.

## Superpowers

- AGENTS.md, docs/DEVELOPMENT.md, owner decisions and tools/check_ci.py outrank its skills.
- Don't commit its designs or plans (docs/superpowers/) without the owner's approval.
- Its review subagents are independent reviewers under the conditions in AGENTS.md. Never merge a branch locally into next or main; use a PR into next.
- Don't install Procoder.
