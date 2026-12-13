# Daily AI news carousel for Instagram

Every morning at 8:00 AM India time this project:

1. reads the latest stories from the news feeds in `config.json`
2. asks Claude to pick five and write short slide text
3. draws a 7-slide carousel
4. opens an approval request (a "pull request") on GitHub showing the slides and caption

**Merge** the request and it is posted to Instagram. **Close** it and nothing is posted.

## Setup (about 30 minutes, once)

### 1. Put the project on GitHub

Create a **public** repository and push this folder to it. It must be public because Instagram
downloads the slide images from a public web address. Your keys are not in the files; they go in
GitHub's encrypted secrets (step 4). Drafts will be visible to anyone who finds the repository.

In the repository, open **Settings > Actions > General > Workflow permissions**, tick **Allow GitHub
Actions to create and approve pull requests**, and save. The read-only default can stay as it is.

### 2. Get a Claude API key

Create one at https://platform.claude.com under API keys and add some credit. This is billed
separately from a claude.ai subscription.

### 3. Get an Instagram token

1. At https://developers.facebook.com/apps create an app and add the **Instagram** product.
2. Open **Instagram > API setup with Instagram business login**.
3. Add your Business or Creator account. If Meta asks for a tester role, accept the invitation in
   Instagram's settings under website permissions / apps and websites.
4. Click **Generate token** next to the account, log in, and copy the token.

The app needs the `instagram_business_basic` and `instagram_business_content_publish` permissions.
Posting to your own account does not need Meta's App Review.

### 4. Save the secrets

In **Settings > Secrets and variables > Actions**, add:

| Name | Value |
|---|---|
| `ANTHROPIC_API_KEY` | the key from step 2 |
| `INSTAGRAM_TOKEN` | the token from step 3 |
| `SECRETS_PAT` | a GitHub fine-grained token for this repository only, with **Secrets: read and write** |

The Instagram token lasts 60 days. `SECRETS_PAT` lets the third workflow renew it twice a month. When
the GitHub token itself expires, create a new one; GitHub emails you if a renewal fails.

### 5. Make it yours and test

Edit `config.json`: set `handle` to your Instagram name. Then open **Actions > 1. Make today's
draft > Run workflow**. An approval request appears under **Pull requests** in a few minutes.
The first merge is a real public post.

## Settings in `config.json`

| Setting | Meaning |
|---|---|
| `feeds` | News sources. Any site with an RSS feed works |
| `series_name`, `handle`, `hashtags` | Text on the slides and caption |
| `stories_per_post` | Number of stories |
| `max_age_hours` | How old a story may be |
| `mark_as_ai_generated` | Adds Instagram's AI label to the post |
| `model` | Claude model that writes the text |

To change the time, edit `cron` in `.github/workflows/draft.yml`. It uses UTC, which is 5 hours
30 minutes behind India. GitHub may start scheduled jobs some minutes late.

## When something goes wrong

- **No request appeared:** open the failed run under **Actions**; the last lines give the reason.
- **Merged but not posted:** fix the cause, then run **2. Post approved draft** with the date. It
  checks your recent posts first, so it will not post the same carousel twice.
- **A new draft arrives before you approve the old one:** the old request is closed.

## Run on your own PC

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
.venv\Scripts\python -m pytest
.venv\Scripts\python bot.py draft
```

`draft` needs Claude access: run `ant auth login`, or set `ANTHROPIC_API_KEY`.
