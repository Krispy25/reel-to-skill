# The iPhone Shortcut

The Shortcut puts **Reel to Skill** in the Share menu. Tap Share on any reel, pick it, and the link lands in the `inbox/` folder of your private inbox repo. It takes about 5 minutes to build once, using only Apple's Shortcuts app.

There are two versions. Pick one:

- **GitHub (recommended):** works from anywhere, and your computer picks the reel up with `git pull`. Needs one GitHub token.
- **iCloud:** no token. Needs a Mac signed in to the same iCloud account.

## Step 0 (GitHub version only): make a token that can touch just this repo

1. On github.com, open **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Name it `reel-to-skill shortcut`. Pick an expiry (one year is fine; you'll redo this step then).
3. **Repository access:** *Only select repositories* → your private inbox repo (from `reel2skill init-data`).
4. **Permissions → Repository permissions → Contents:** *Read and write*. Leave everything else at *No access*.
5. Generate it and copy the token. It can only read and write files in this one repo, nothing else in your account.

## Build the Shortcut (GitHub version)

Open **Shortcuts**, tap **+**, and name it **Reel to Skill**. Then:

1. Tap the **ⓘ** (details) button: turn on **Show in Share Sheet**. Set **Receives** to **URLs** and **Text** only. Back on the editor, tap the input line at the top and set **If there's no input** to **Get Clipboard** (so you can also copy a link and run it).
2. Add **Get URLs from Input** (input: *Shortcut Input*).
3. Add **Get Item from List** → **First Item**. Long-press its output and rename it `Reel Link`.
4. Add **Format Date** → Date: *Current Date*, Date Format: **ISO 8601**, include time. Rename the output `Shared At`.
5. Add **Format Date** → Date: *Current Date*, Date Format: **Custom**, format `yyyyMMdd-HHmmss`. Rename it `Stamp`.
6. Add **Random Number** between `1000` and `9999`. Rename it `Rand`.
7. Add **Dictionary** with four Text keys:
   | Key | Value |
   |---|---|
   | `url` | `Reel Link` |
   | `caption` | `Shortcut Input` |
   | `shared_at` | `Shared At` |
   | `source` | `ios-shortcut` |
8. Add **Base64 Encode** → input: *Dictionary*, **Line Breaks: None**. (Shortcuts turns the Dictionary into JSON text here.)
9. Add **Get Contents of URL**:
   - URL: `https://api.github.com/repos/YOUR_GITHUB_NAME/YOUR_INBOX_REPO/contents/inbox/` then the `Stamp` variable, `-`, the `Rand` variable, `.json`
   - Method: **PUT**
   - Headers:
     - `Authorization` = `Bearer ` followed by your token
     - `Accept` = `application/vnd.github+json`
     - `X-GitHub-Api-Version` = `2022-11-28`
   - Request Body: **JSON**, two Text fields:
     - `message` = `Add reel`
     - `content` = the *Base64 Encoded* variable
10. Add **Get Dictionary Value** → key `content` in *Contents of URL*.
11. Add **If** *Dictionary Value* **has any value**:
    - inside: **Show Notification** `Saved to your reel inbox`
    - **Otherwise:** **Show Result** *Contents of URL* (this shows GitHub's error, for example a bad token)
12. Done. Open a reel in Instagram → **Share** → **Reel to Skill** (scroll the app row or tap **More** the first time). The first run asks to allow connecting to api.github.com: tap **Always Allow**.

Check it worked: the file appears in your inbox repo's `inbox/` folder on GitHub, and on your computer `reel2skill pull && reel2skill status` lists it.

## Build the Shortcut (iCloud version)

Follow steps 1 to 7 above, then:

8. Add **Text** with the *Dictionary* variable inside it.
9. Add **Save File** → input: *Text*. Turn **Ask Where to Save** off. Destination folder: **Shortcuts**. Subpath: `reel-inbox/` then `Stamp`, `-`, `Rand`, `.json`.
10. Add **Show Notification** `Saved to your reel inbox`.

On your Mac, add the iCloud folder to `reel2skill.toml`:

```toml
[inbox]
dirs = ["inbox", "~/Library/Mobile Documents/iCloud~is~workflow~my~workflows/Documents/reel-inbox"]
```

reel-to-skill moves each file from there into the repo's `inbox/` when your agent starts (or when you run `reel2skill pull`).

## Why Instagram's caption is often empty

Instagram's Share button usually hands over only the link. That's fine: the decoder downloads the post's own description along with the video, so the caption still reaches your agent.

## Sharing the Shortcut with other people (for the project maintainer)

Once your Shortcut works, you can publish it so others don't have to build it:

1. In the Shortcut's details, add **Import Questions** for the GitHub name, the repo name and the token (Shortcuts asks each new user for these when they add it). Replace your own token with an empty value first.
2. Tap **Share → Copy iCloud Link** and put the link in the main README.

Never share a Shortcut that still has your token inside it.
