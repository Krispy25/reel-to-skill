# Muse skill: reel to skill

This folder holds a skill for **Muse**, Meta's AI app. Once Muse has it, you just share a reel with Muse and it does the rest: it works out which tool the reel shows, finds the tool's real GitHub repo, and saves a handoff note into your repo's `inbox/`. Your coding agent on your computer then checks the repo and plans the install, and only installs on your yes.

The skill is in [SKILL.md](SKILL.md). The note format is the same handoff format described in [../muse/README.md](../muse/README.md#handoff-format).

## Before you start

- Muse's **GitHub connector** must be connected, with access to your private inbox repo (Muse → Settings → Connectors → GitHub, then *Only select repositories*).
- Check that Muse can write to it once (the 1-minute test in [../muse/README.md](../muse/README.md#2-check-that-muse-can-write-a-file)). In our test on December 23, 2026, Muse created the file.
- Get the skill with your own inbox repo filled in: run `reel2skill muse-skill` (or `reel2skill muse-skill --repo owner/name`). If you copy `SKILL.md` by hand, replace `OWNER/INBOX-REPO` near the top with your inbox repo.

## Turn the skill on in Muse

Open a new Muse chat and send this one line, with the **whole output of `reel2skill muse-skill`** (your filled-in SKILL.md) pasted right after it (including the part between the `---` lines at the top):

```
Save this as my "reel-to-skill" skill, use it every time I share a reel, and remember it for future conversations:
```

Everything Muse needs is inside that text: your inbox repo, the note format, how to name files, the Tools listed section and the safety rules. Muse should confirm it saved the skill. If it asks to allow the GitHub connector to create files, allow it.

### Updating the skill

When `SKILL.md` changes (for example, on December 23, 2026: the **Tools listed** section for posts that list many tools, and naming files after the tool instead of the date), send this line with the new `reel2skill muse-skill` output after it:

```
Replace my "reel-to-skill" skill with this new version and keep using it:
```

## Try it

1. In Instagram, tap **Share** on a reel that shows an agent skill or MCP server, and send it to Muse (or copy the link and paste it into a Muse chat).
2. Muse should reply with one line naming the tool and saying the note is saved.
3. On GitHub, you'll see a new file in `inbox/` named after the tool, like `inbox/context7.md` (or `inbox/context7-2.md` if that name was taken).
4. Open your coding agent on your computer and say **check my reels**.

## If something goes wrong

- **Muse asks what you want instead of acting:** say "use the reel-to-skill skill". If it keeps forgetting, send the activation message again.
- **Muse can't save the file:** it will show you the note. Copy it into a new file in `inbox/` on GitHub yourself, or use the [iPhone Shortcut](../shortcut/README.md) instead.
- **Muse picked the wrong repo:** that's fine. Your coding agent checks the repo itself before planning anything and will tell you if it doesn't match.

## What we don't know yet

How Muse stores and triggers saved skills isn't documented by Meta. The activation message above follows how Muse is commonly described as taking skills (paste the skill, ask it to use it for a topic and remember it). If Muse doesn't pick it up automatically, saying "use the reel-to-skill skill" with the reel always works.
