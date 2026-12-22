# Hosted dashboard data

`build_data.py` turns your private data repo into five small JSON files that a hosted dashboard page can read:

| File | Rows |
| --- | --- |
| `skills.json` | each skill in `usage/summary.json`: uses, uses in the last 30 days, last used, flags |
| `usage_info.json` | one row: when the summary was written, uses logged, skill count |
| `inbox.json` | each reel note in `inbox/` (waiting) and `inbox/archive/` (done), with how many tools it lists |
| `plans.json` | each plan in `plans/` |
| `repeats.json` | groups of skills the summary thinks overlap |

```sh
python3 -I page/build_data.py <your data repo folder> <output folder>
```

Standard library only. It reads `usage/summary.json`, `inbox/` and `plans/`, writes only to the output folder, and leaves out reel links, captions, prompts and paths.

Usage rows stay empty until your computer shares a usage summary (`reel2skill share-usage on`, then `reel2skill share-usage now --push`).
