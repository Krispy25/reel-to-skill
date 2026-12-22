# reel-to-skill

**See a cool AI coding tool in an Instagram reel? Share it. Next time you open your coding agent, it tells you what the tool is, checks it on its real GitHub page, and gives you an install plan. It installs only when you say yes.**

Works with the coding agent you already use: Claude Code, OpenAI Codex CLI, or any agent that reads Agent Skills from `~/.agents/skills` ([adapters](agents/README.md)). Free and local: no server, no API bill. A private GitHub repo of your own is your skills home, and a built-in tracker and dashboard show which skills you use, which you never touch, and which repeat each other, so you can clean up.

```
 Phone                               Your GitHub repo           Your computer + your coding agent
 ─────                               ────────────────           ─────────────────────────────────
 Share reel to Muse  ──handoff .md──►  inbox/          ──►      hook: git pull
   (or the iPhone Shortcut: link) ──►                           raw links: yt-dlp → ffmpeg → Whisper → OCR
                                     plans/          ◄──        every 3 days (optional): plans written for you
                                                                reel-inbox skill: verify the repo, plan
                                     skills/<new-skill>/ ◄──    install on your yes, commit, log undo
                                     usage/  reports/    ◄──    tracker + skill-cleanup + dashboard
                                                                skill-finder: top 5 new skills for you
```

## What you get

- **Share from your phone, two ways.** Send the reel to **Muse** (Meta's AI app) and it writes a short handoff file into your repo with the tool's name and GitHub link ([Muse skill](muse-skill/README.md)). Or use the **iPhone Shortcut**, which just drops the link in and lets your computer do the decoding ([Shortcut route](shortcut/README.md)). Queue as many as you like.
- **Works with any AI.** The [handoff format](muse/README.md#handoff-format) is plain Markdown, so ChatGPT or any agent that can write to GitHub can fill the inbox too.
- **Decoding on your computer.** [yt-dlp](https://github.com/yt-dlp/yt-dlp) downloads the reel, ffmpeg pulls the audio and 6 still frames, [faster-whisper](https://github.com/SYSTRAN/faster-whisper) transcribes the speech, and [RapidOCR](https://github.com/RapidAI/RapidOCR) reads text on screen (optional). All free, all offline after the first model download.
- **A plan, not a surprise.** The **reel-inbox** skill names the tool, checks the real repo (stars, last update, license, red flags), compares it with what you already have, and shows the exact commands and what each changes. Nothing installs without your yes.
- **Plans while you're away (optional).** A scheduled run every 3 days pulls new reels and has your agent write plans into `plans/`, with read-only permissions. It never installs; the plans wait for your yes. Off until you turn it on ([schedule](#scheduled-plans-optional)).
- **Undo built in.** New skills are copied into `skills/` and committed. `install-log.jsonl` records every install with its undo commands.
- **Usage tracker and dashboard.** Hooks log each skill your agent runs and each one you call by name. `reel2skill dashboard --open` shows a simple local page: most used, activity by day, never used, repeats, the reel inbox and recent installs. Once a month, **skill-cleanup** offers to remove the ones you pick.
- **Skill finder (optional).** **skill-finder** asks whether you want it, and how often (weekly, every other day...). Then it ranks the 5 most-starred new skills, MCP servers and plugins on GitHub and tells you which fits how you work, flagging any that repeat what you already have.

## Two repos: the tool and your private data

- **The tool** (this repo): code, skills, docs. Clone it as is; nothing personal is written to it.
- **Your data repo** (private, yours): `inbox/` for shared reels, `plans/`, your `skills/` library, `usage/summary.json`, `reports/`, `install-log.jsonl` and your personal `reel2skill.toml`. Muse or the Shortcut write into its `inbox/`, so your phone only needs access to this one private repo.

`reel2skill init-data` creates the data repo. Where it lives on each computer (and which agent you use) is saved in `~/.config/reel2skill/config.toml`, outside both repos ([example](config.example.toml)). The tool repo's `.gitignore` blocks personal folders, and `reel2skill sync` refuses to commit personal data into the tool repo unless you deliberately choose a one-repo setup (`[repos] data_in_tool_repo = true`, only for a private copy).

## Setup (about 15 minutes, once)

You need: a Mac or Linux computer (Windows: use WSL), Python 3.11+, ffmpeg, git, a GitHub account, a coding agent, and an iPhone.

1. **Get the tool:**
   ```bash
   git clone https://github.com/OWNER/reel-to-skill.git ~/reel-to-skill
   cd ~/reel-to-skill
   ./setup.sh                    # picks the agent it finds; or ./setup.sh --agent codex
   ```
   This makes a `.venv`, installs yt-dlp, faster-whisper and RapidOCR, downloads the Whisper model once (~500 MB for `small`), links the skills into your agent's skills folder, and adds its hooks (a backup of the hooks file is saved first). Options: `--agent claude-code|codex|agents`, `--no-ocr`, `--no-hooks`, `--no-model`. What each agent supports is in [agents/README.md](agents/README.md).
2. **Make your private data repo:** create an empty **private** GitHub repo (for example `YOU/reel-to-skill-inbox`, or `gh repo create YOU/reel-to-skill-inbox --private`), then:
   ```bash
   reel2skill init-data ~/reel-to-skill-inbox --github YOU/reel-to-skill-inbox
   git -C ~/reel-to-skill-inbox add -A && git -C ~/reel-to-skill-inbox commit -m "Start my reel inbox" && git -C ~/reel-to-skill-inbox push -u origin main
   reel2skill where              # check: tool repo, data repo, agent, skills folder
   ```
   On a second computer, clone your data repo and run the same `init-data` command pointing at the clone.
3. **Pick how reels get in:**
   - **Muse (recommended):** connect GitHub in Muse with access to your data repo only, then paste the output of `reel2skill muse-skill` into Muse ([guide](muse-skill/README.md)), so every reel you share to Muse lands in your inbox. Background and the handoff format are in [muse/README.md](muse/README.md). Meta doesn't document whether Muse's GitHub connector can create files; it worked in our test, and the guide has a 1-minute write test plus a fallback.
   - **iPhone Shortcut (fallback):** follow [shortcut/README.md](shortcut/README.md). Needs one token that can only touch your data repo; your computer downloads and transcribes the reel.
4. **Try it.** Share a reel, open your agent, and say *"check my reels"*.

Settings: the tool's defaults are in [`reel2skill.toml`](reel2skill.toml); put your own in your data repo's `reel2skill.toml` (which agent, Whisper model size, frames, OCR, the iCloud folder, discovery frequency and more).

## For coding agents: setting this up for a user

If a user asks you to set up reel-to-skill, do this, asking them before each step that creates an account, a repo or a token:

1. Clone this repo and run `./setup.sh --agent <your agent: claude-code, codex, or agents>`. Report anything it couldn't install (ffmpeg, Python 3.11+).
2. Ask the user for the name of a **private** GitHub repo for their data (suggest `<their-username>/reel-to-skill-inbox`). Create it only with their yes, then run `reel2skill init-data <folder> --github <owner/name>` and push it.
3. Ask whether they'll share reels through Muse or the iPhone Shortcut. For Muse, run `reel2skill muse-skill` and give them the output and the one-line message in [muse-skill/README.md](muse-skill/README.md) to paste into Muse. For the Shortcut, walk them through [shortcut/README.md](shortcut/README.md); they make the token themselves.
4. Ask whether they want optional extras: the usage summary for cloud runs (`reel2skill share-usage on`), skill-finder (`reel2skill discover enable --every 7`), and the every-3-days plan run (`./schedule/install.sh`). Turn on only what they say yes to.
5. Run `reel2skill where` and `reel2skill status` and tell them it's ready: share a reel, then say "check my reels".

From then on, the skills in `tool/skills/` (reel-inbox, skill-cleanup, skill-dashboard, skill-finder) say what to do. Never install anything from a reel without showing the plan and getting the user's yes.

## Using it

| You say to your agent | What happens |
|---|---|
| "check my reels" (or call the reel-inbox skill) | Decodes new reels, then one plan per reel |
| "yes, install it" | Installs, commits to your repo, logs how to undo |
| "skip it" | Archives the reel |
| "show my skills dashboard" (skill-dashboard) | Opens the local dashboard |
| "clean up my skills" (skill-cleanup) | Monthly report; removes the ones you pick |
| "find me new skills" (skill-finder) | Turn on discovery, or see the latest top 5 |

You call a skill by name the way your agent does: `/reel-inbox` in Claude Code, `$reel-inbox` in Codex.

The `reel2skill` command behind the skills is usable on its own:

```bash
reel2skill status              # what's waiting
reel2skill add <url-or-file>   # add a reel from your computer (a saved video file works too)
reel2skill decode --all        # decode everything new
reel2skill show <id>           # the decoded brief for one reel
reel2skill handoff-template    # the handoff format another AI can fill in
reel2skill skills              # every skill your agent can see
reel2skill report              # most used / never used / repeats
reel2skill dashboard --open    # the local skills dashboard
reel2skill log-use <skill>     # count a use by hand (agents without hooks)
reel2skill share-usage on      # keep usage/summary.json in the repo for cloud runs
reel2skill installs            # install log with undo steps
reel2skill discover run        # search GitHub for new skills now
reel2skill sync -m "message"   # commit and push your data repo
reel2skill setup --agent codex # switch agents (links skills, adds hooks)
reel2skill init-data <folder>  # set up your private data repo
reel2skill where               # where the tool, your data and your agent's skills are
reel2skill muse-skill          # the Muse skill with your inbox repo filled in
reel2skill unsetup             # remove the hooks again
```

## Scheduled plans (optional)

Off until you turn it on. Every 3 days it pulls your data repo, decodes new reels, and runs your agent unattended to write a plan for each into `plans/`, then commits the plans (you can read them on GitHub from your phone).

```bash
./schedule/install.sh --print          # see exactly what it would add, change nothing
./schedule/install.sh                  # every 3 days (macOS launchd, or a cron line on Linux)
./schedule/install.sh --every-days 7   # weekly instead
./schedule/uninstall.sh                # turn it off
./schedule/plan-reels.sh               # run it once by hand
```

The unattended run can only read, search the web, run five read-and-mark `reel2skill` commands and write inside `plans/`; it never installs, and it commits only `plans/` and `inbox/`. Each agent's limits are listed in [agents/README.md](agents/README.md). Your agent must be signed in on that computer. The log is `.state/plan.log`.

## Usage summary for cloud runs (optional)

If a scheduled job runs somewhere else (for example in the cloud) and you want it to give usage tips, it can't see the usage log on your computer. Turn on the summary and reel-to-skill keeps a small file, **`usage/summary.json`**, in your private data repo (never the tool repo), refreshed and pushed at most once a day when your agent starts, and whenever you run `reel2skill report --write`.

It holds only skill names, where each came from (your repo, loose, plugin, or the install source link), use counts for all time and the last 30 days, last-used and added dates, never-used skills and possible repeats. No prompts, file paths, project names, session ids or file contents.

```bash
reel2skill share-usage on          # turn it on (writes [tracker] share_summary = true)
reel2skill share-usage now --push  # write and push it right away
reel2skill share-usage off         # turn it off
```

A cloud run reads `usage/summary.json` from your data repo; if the file is missing, it should skip usage tips.

## Safety

- **Reels and handoffs are treated as untrusted.** A Muse or ChatGPT handoff is a lead, not a fact: the agent opens the real repo and checks it before planning. Transcripts, captions and on-screen text are written by strangers and are used only to work out which tool is shown. Nothing from a reel or a README runs without being shown to you and getting a yes, and the official install steps win.
- **It checks before it plans:** real repo, look-alike names, stars, last update, license, install scripts, `curl | sh` from odd domains, tokens it would need.
- **Installs are reversible:** skills are copied into git, everything else gets undo commands in `install-log.jsonl`.
- **Nothing is removed without your yes.** Only skills in your repo's `skills/` folder can be removed by the tool. Plugin and loose skills get instructions instead.
- **Your login stays yours.** Private reels and stories fail without a login. You can opt in to using your browser's Instagram cookies (`decoder.cookies_from_browser`), but it's off by default.
- **The phone token** can only read and write this one repo.

## What doesn't work (yet)

- The Muse route depends on Muse being able to create a file in your repo. Meta hasn't documented that for its GitHub connector (it worked in our test), so the guide has you test it first; if it can't, Muse's custom connector or the Shortcut covers it.
- Private accounts, stories and some login-walled posts need the cookie setting above.
- Instagram sometimes rate-limits downloads; the reel is marked failed with a plain reason and you can retry.
- Some plugins can only be installed with a command you type inside your agent, so plugin installs give you the line to type.
- Agents without hooks (see [agents/README.md](agents/README.md)) don't announce new reels or count skill use on their own: run `reel2skill status` and `reel2skill log-use`, or use the schedule.
- Discovery runs when your agent opens (if it's due). For an exact timer even when the agent is closed, `reel2skill discover cron` prints a cron line and a macOS launchd file to add yourself.

## Project layout

The tool repo:
```
tool/skills/      reel-inbox, skill-cleanup, skill-dashboard, skill-finder (the skills your agent uses)
reel_to_skill/    the Python package behind the reel2skill command (agents.py = adapters)
agents/           what each coding agent supports, and how it's set up
schedule/         the every-3-days plan run (opt-in)
muse/             the Muse route, its prompt, and the handoff format
muse-skill/       the skill to give Muse, and the message that turns it on
shortcut/         how to build the iPhone Shortcut
reel2skill.toml   default settings
config.example.toml  example of the per-computer settings file
```

Your private data repo (made by `reel2skill init-data`):
```
inbox/            reels shared from your phone (inbox/archive/ once done)
plans/            install plans waiting for your yes
skills/           your skills library, linked into your agent's skills folder
usage/            usage log, one file per computer, and summary.json (opt-in)
reports/          monthly skills reports and skill-finder picks
install-log.jsonl every install and removal, with undo steps
reel2skill.toml   your personal settings
```

## Development

```bash
.venv/bin/pip install -e ".[dev,ocr]"
.venv/bin/pytest
```

## License

MIT
