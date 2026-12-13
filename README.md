# Daily AI news carousel for Instagram

Every day a scheduled task in the Claude desktop app:

1. reads the latest stories from the news feeds in `config.json`
2. picks five and writes short slide text
3. draws a 7-slide carousel and uploads it to GitHub

GitHub then opens an approval request (a "pull request") showing the slides and caption.

**Merge** the request and it is posted to Instagram. **Close** it and nothing is posted.

## Setup (about 30 minutes, once)

### 1. Put the project on GitHub

Create a **public** repository and push this folder to it. It must be public because Instagram
downloads the slide images from a public web address. Your keys are not in the files; they go in
GitHub's encrypted secrets (step 4). Drafts will be visible to anyone who finds the repository.

In the repository, open **Settings > Actions > General > Workflow permissions**, tick **Allow GitHub
Actions to create and approve pull requests**, and save. The read-only default can stay as it is.

### 2. Schedule the daily draft

The daily task lives in the Claude desktop app, under its scheduled tasks. It uses your Claude
plan, so no API key is needed. Your PC must be on with the app open; if it was closed at the
scheduled time, the task runs the next time the app opens.

To run without your PC, get a key at https://platform.claude.com, save it as the GitHub secret
`ANTHROPIC_API_KEY`, and add a `schedule` to `.github/workflows/draft.yml`.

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
| `INSTAGRAM_TOKEN` | the token from step 3 |
| `SECRETS_PAT` | a GitHub fine-grained token for this repository only, with **Secrets: read and write** |

The Instagram token lasts 60 days. `SECRETS_PAT` lets the third workflow renew it twice a month. When
the GitHub token itself expires, create a new one; GitHub emails you if a renewal fails.

### 5. Make it yours and test

Edit `config.json`: set `handle` to your Instagram name. Then run the scheduled task once from the
Claude app. An approval request appears under **Pull requests** on GitHub in a few minutes.
The first merge is a real public post.

## Settings in `config.json`

| Setting | Meaning |
|---|---|
| `feeds` | News sources. Any site with an RSS feed works |
| `series_name`, `handle`, `hashtags` | Text on the slides and caption |
| `stories_per_post` | Number of stories |
| `max_age_hours` | How old a story may be |
| `mark_as_ai_generated` | Adds Instagram's AI label to the post |
| `model` | Claude model used when writing through the API |

To change the time, edit the scheduled task in the Claude app.

## When something goes wrong

- **No request appeared:** check the task's latest run in the Claude app, then the runs under
  **Actions** on GitHub.
- **Merged but not posted:** fix the cause, then run **2. Post approved draft** with the date. It
  checks your recent posts first, so it will not post the same carousel twice.
- **A new draft arrives before you approve the old one:** the old request is closed.

## Run on your own PC

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
.venv\Scripts\python -m pytest
.venv\Scripts\python bot.py brief      # prints the instructions and stories; write .work/draft.json
.venv\Scripts\python bot.py assemble   # checks the text and draws the slides
.venv\Scripts\python bot.py submit     # uploads the draft for approval
```
