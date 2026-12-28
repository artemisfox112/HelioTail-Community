# HelioTail Agent Planner

A standalone planning skill for software changes with multiple contributors. No HelioTail installation, API key, or network connection is required by the skill itself.

Open [SKILL.md](SKILL.md) and give its instructions to your agent, or copy that file into a skill folder named `heliotail-agent-planner` in a compatible client. Ask in your own language.

> Plan a change to retry failed imports with two developers. Both need the shared importer. Here are the files, current test command and a failing example. Give me the work map, separate prompts and handoff checks. Do not edit anything.

Expect one owner for the shared importer, parallel work only after agreeing on error semantics, and an integration check that retries cannot duplicate successful records. With no file inventory, the first step should be read-only discovery. With one developer, expect sequential work.

The output is a plan. The skill does not start agents or execute generated commands. Review ownership and tests before assigning work. Model output may vary.

## Rebuild the free package

From this directory, run `python -m zipfile -c heliotail-agent-planner.zip SKILL.md LICENSE.txt`. Only the skill and license belong in the upload.

MIT license. See [LICENSE.txt](LICENSE.txt).
