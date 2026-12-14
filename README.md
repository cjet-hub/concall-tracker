# Concall tracker

Search any company listed on India's NSE, and see what management said on its latest earnings calls: what changed in their guidance, which promises they kept, and which questions they avoided. Every claim comes with the exact quote and a link to the page it came from.

**[See the live site](https://earningscall-tracker.streamlit.app/)**. It shows the companies analysed so far. If it's asleep, click the wake-up button and give it a minute.

![Guidance changes for one company, with the quote behind each one](docs/guidance.jpg)

## What it does

- **Finds the call documents.** Transcripts, presentations and results filings come from NSE's announcements feed, with Screener as a backup.
- **Reads them with Claude.** Each call is compared with the one before it.
- **Checks the reading.** A separate script looks up every quote in the transcript. Anything it can't find is marked "unverified" on the page.
- **Shows the changes.** Guidance is marked new, raised, maintained, cut or quietly dropped. Promises are marked delivered, on track, delayed, missed or not mentioned.

It also lists red flags, analyst themes, dodged questions, key numbers and how the tone moved since the last call. The viewer has light and dark modes and works on a phone.

| Company page | Results season | On a phone |
|---|---|---|
| ![Company page](docs/company.jpg) | ![Results season table](docs/season.jpg) | ![Guidance changes on a phone](docs/phone.jpg) |

## How it works

```
NSE filings  ->  PDF text, page by page  ->  Claude reads the call  ->  quote checker  ->  JSON files  ->  viewer
                          (pipeline, runs on your computer)                                 (data/)      (Streamlit)
```

The pipeline and the viewer are separate. The viewer never scrapes a site or calls an AI itself; it only shows the JSON files in `data/`. On your own computer it also has an **Analyse** button, which starts the pipeline as a separate program. The hosted version has no such button and only shows companies that have already been analysed.

### How the quotes are checked

Claude must give a word-for-word quote and page number for every guidance item, promise, red flag and tone claim. The checker, which is ordinary code and not AI, then confirms that:

- the quote is in the transcript (a wrong page number is corrected)
- guidance and promises were said by management, not by an analyst asking a question
- the figures shown appear in the quoted words

If something fails, Claude gets one chance to correct it. Whatever still fails stays visible, marked "unverified".

This proves the words were said. It does not prove the judgement is right: whether a target counts as "cut" or "quietly dropped" is Claude's reading, and can differ between runs. Open the quote before relying on it.

## Run it on your computer

You need Windows, [Python 3.12](https://www.python.org/downloads/), and [Claude Code](https://claude.com/claude-code) installed and signed in. Reading calls uses your Claude plan's allowance.

Double-click `start-tracker.bat`. The first time, it sets itself up, which takes a few minutes. Your browser then opens at `http://localhost:8511`.

Search for a company and press **Analyse latest 2 calls**. Allow roughly 2 to 4 minutes per call. **Go deeper** reads the last 6 quarters. **Follow** adds the company to your watchlist.

### From the command line

Run these in the project folder:

```powershell
.\.venv\Scripts\python.exe tracker.py analyse DIXON
```

| Command | What it does |
|---|---|
| `analyse TICKER` | Read a company's latest 2 calls (`--calls 6` for more) |
| `add TICKER` / `remove TICKER` / `list` | Manage the watchlist |
| `check` | Look for new documents from watchlist companies |
| `daily` | Check the watchlist, read new calls and email them |
| `email TICKER` | Preview the email (`--send` really sends it) |
| `status` | Show what is saved for each quarter |
| `companies` | Refresh the list of NSE companies |

### Emails and the daily check (optional)

1. Copy `.env.example` to `.env`.
2. Fill in your [Resend](https://resend.com) API key and your email address. `.env` is never uploaded to GitHub.
3. In Windows Task Scheduler, create a basic task that runs `run_daily.bat` once a day.

You get one email per new call, with the five-point summary, guidance changes, red flags and missed promises. Without a Resend key, the daily check still reads new calls and just doesn't email.

## Good to know

- **Not every company has calls.** Many smaller companies don't hold them or don't publish transcripts. The page says so when none are found.
- **Transcripts arrive late.** Until one is filed after results, the season page shows "Waiting".
- **The guidance arrow is a simple count** of targets raised against targets cut or quietly dropped. It doesn't weigh which target matters more.
- **It goes easy on the sites.** It waits at least 4 seconds between requests, never downloads the same file twice, and stops if a site refuses.
- **What is in this repository.** The analysis, with short quotes and links to the original filings. PDFs and full transcripts stay on the computer that ran the pipeline.

## Project layout

| Path | Contents |
|---|---|
| `tracker.py` | The command line |
| `pipeline/` | Finding, downloading, reading and checking calls, and the email |
| `pipeline/sources/` | One file per country. A US source would be added here |
| `viewer/` | The Streamlit app |
| `data/` | The results, one folder per company |
| `tests/` | Run with `.\.venv\Scripts\python.exe -m unittest discover tests` |

## Disclaimer

A personal research tool, not investment advice. The summaries are written by AI and can be wrong. Check the original filing before acting on anything here.
