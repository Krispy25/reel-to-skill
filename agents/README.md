# Agent adapters

reel-to-skill's core (inbox, decoder, handoffs, tracker, dashboard, skill finder, schedule) is the same for every coding agent. An adapter only decides where skills are linked, which hooks are added, how you call a skill by name, and how the scheduled plan run calls the agent. The code is in [`reel_to_skill/agents.py`](../reel_to_skill/agents.py).

Choose one with `./setup.sh --agent <name>` or `reel2skill setup --agent <name>` (saved as `[agent] name` in `reel2skill.toml`). `auto` picks the first agent it finds on the computer.

Formats were checked against each agent's own documentation in December 2026. Agents change quickly; if something stops working, check their docs and `agents.py`.

| | Claude Code (`claude-code`) | OpenAI Codex CLI (`codex`) | Any other agent (`agents`) |
|---|---|---|---|
| Skills folder | `~/.claude/skills` | `~/.agents/skills` | `~/.agents/skills` |
| Call a skill | `/reel-inbox` | `$reel-inbox` (or `/skills`) | the agent's own way |
| Session-start note (new reels, reports due) | yes, hook | yes, hook | no: run `reel2skill status` |
| Usage tracking | every skill run (Skill tool) and `/skill` you type | `$skill` you type, and when the agent reads a `SKILL.md` with a shell command | by hand: `reel2skill log-use <skill>` |
| Hooks file | `~/.claude/settings.json` | `~/.codex/hooks.json` (or `$CODEX_HOME/hooks.json`) | none |
| Scheduled plan run | `claude -p` with a read-only tool list | `codex exec --sandbox workspace-write` | your own `headless_command` |

## Claude Code

- Skills: `~/.claude/skills/<name>/SKILL.md`. Setup links reel-to-skill's skills and your library there.
- Hooks: `SessionStart`, `PreToolUse` on the `Skill` tool, and `UserPromptSubmit`, merged into `~/.claude/settings.json` (a backup is saved first). `reel2skill unsetup` removes only reel-to-skill's entries.
- Scheduled run: `claude -p` with `--allowedTools` limited to Read, Glob, Grep, WebFetch, WebSearch, five `reel2skill` commands (status, show, skills, installs, mark) and writing inside `plans/`. Anything else is denied because nobody is there to approve it.

## OpenAI Codex CLI

Source: OpenAI's Codex docs on skills and hooks (learn.chatgpt.com/docs/build-skills, learn.chatgpt.com/docs/hooks, learn.chatgpt.com/docs/developer-commands).

- Skills: Codex reads user skills from `$HOME/.agents/skills`. Setup links them there. Call one with `$name` or pick it from `/skills`; Codex can also pick one on its own from its description.
- Hooks: written to `~/.codex/hooks.json` as `SessionStart` (matcher `startup|resume`), `PreToolUse` (matcher `^Bash$`) and `UserPromptSubmit`. **Codex runs new hooks only after you trust them:** open Codex and run `/hooks` once after setup (and again if reel-to-skill's hooks change).
- Usage tracking is partial: Codex has no event for "a skill was used". reel-to-skill counts `$skill` mentions you type, and shell commands that read a skill's `SKILL.md`. If Codex loads a skill another way, that use isn't counted; `reel2skill log-use <skill>` fills the gap.
- Scheduled run: `codex exec --sandbox workspace-write --skip-git-repo-check -C <repo> "<prompt>"`. The sandbox lets it write only inside the repo, and commands it runs have no network. The run still commits only `plans/` and `inbox/`; anything else it changes is left uncommitted and named in `.state/plan.log`.

## Any other agent (`agents`)

For agents that read Agent Skills (`SKILL.md` folders) from `~/.agents/skills`. Gemini CLI also reads that folder; note that Google replaced Gemini CLI with Antigravity CLI for unpaid and Google One users on June 18, 2026, so check what your setup reads.

- Skills: linked into `~/.agents/skills` (change it with `[skills] link_dir`).
- No hooks: run `reel2skill status` to see waiting reels, `reel2skill log-use <skill>` to count a use, and `reel2skill report` or `reel2skill dashboard --open` for the report.
- Scheduled run: set `[agent] headless_command` in `reel2skill.toml` to the command that runs your agent unattended. `{prompt_file}` becomes the path of `schedule/plan-prompt.md` and `{repo}` the repo folder, for example:
  ```toml
  [agent]
  name = "agents"
  headless_command = "myagent run --read-only --prompt-file {prompt_file}"
  ```
  Give it the narrowest permissions your agent offers: read files, search the web, and write only inside `plans/`.

## What was tested

- Unit tests cover each adapter's hook entries, the usage parsing for each, the unattended commands (no install permissions) and switching agents.
- Not tested here: running inside a live Claude Code or Codex session, and Codex's `/hooks` trust step.
