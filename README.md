# Tech news carousels for Instagram

Every morning and evening a scheduled task in the Claude desktop app:

1. reads the latest stories from the news feeds in `config.json`
2. picks three and writes short slide text
3. draws a 5-slide carousel and uploads it to GitHub

GitHub then opens an approval request (a "pull request") showing the slides and caption.

**Merge** the request and it is posted to Instagram. **Close** it and nothing is posted.

## Setup (about 30 minutes, once)

### 1. Put the project on GitHub

Create a **public** repository and push this folder to it. It must be public because Instagram
downloads the slide images from a public web address. Your keys are not in the files; they go in
GitHub's encrypted secrets (step 4). Drafts will be visible to anyone who finds the repository.

In the repository, open **Settings > Actions > General > Workflow permissions**, tick **Allow GitHub
Actions to create and approve pull requests**, and save. The read-only default can stay as it is.

### 2. Schedule the drafts

The scheduled task lives in the Claude desktop app, under its scheduled tasks. It uses your Claude
plan, so no API key is needed. Your PC must be on with the app open; if it was closed at the
scheduled time, the task runs the next time the app opens.

To run without your PC, get a key at https://platform.claude.com, save it as the GitHub secret
`ANTHROPIC_API_KEY`, and add a `schedule` to `.github/workflows/draft.yml`.

### 3. Get an Instagram token

1. At https://developers.facebook.com/apps create an app with the use case **Manage messaging &
   content on Instagram**, and connect it to a business portfolio.
2. Open **Use cases > Customize > API setup with Unified login**.
3. Under step 1, create a configuration. Its preview shows when tokens expire.
4. Under step 2, add your Business or Creator account as an **Instagram Tester**. Accept the invitation
   on Instagram's website, in the settings under website permissions / apps and websites.
5. Click **Generate token**, log in, and copy the token. Meta shows it only once.

The token needs the `instagram_basic` and `instagram_content_publish` permissions.

### 4. Save the token

In **Settings > Secrets and variables > Actions**, add a secret named `INSTAGRAM_TOKEN` with the token
from step 3. If posting ever fails because the token expired or was revoked, generate a new one and
replace it here.

### 5. Make it yours and test

Under **Actions**, run **3. Check Instagram connection**. It tests the token and never posts.

Edit `config.json`: set `handle` to your Instagram name. Then run the scheduled task once from the
Claude app. An approval request appears under **Pull requests** on GitHub in a few minutes.
The first merge is a real public post.

### 6. Approve from your phone

The page in `docs` shows waiting drafts, lets you edit the caption and add up to 3 collaborators,
and posts or skips them. It is a public page, but it can do nothing without your access key.

1. In **Settings > Pages**, choose **Deploy from a branch**, then `main` and `/docs`, and save.
2. At https://github.com/settings/personal-access-tokens/new create a key for **only this
   repository**, with **Contents** and **Pull requests** set to **Read and write**.
3. On your phone open `https://YOUR-NAME.github.io/REPOSITORY/`, paste the key, and add the page to
   your home screen. `REPO` at the top of `docs/app.js` must name your repository.

The key is kept in that browser and sent only to GitHub. Anyone holding it can post to your
Instagram by approving drafts, so do not share it. If you lose the phone, delete the key on GitHub.

## Settings in `config.json`

| Setting | Meaning |
|---|---|
| `feeds` | News sources. Any site with an RSS feed works |
| `series_name`, `handle`, `hashtags` | Text on the slides and caption |
| `stories_per_post` | Number of stories in each post |
| `editions` | The posts of the day: the hour from which each applies, and its template |
| `max_age_hours` | How old a story may be |
| `mark_as_ai_generated` | Adds Instagram's AI label to the post |
| `model` | Claude model used when writing through the API |

Templates: `white` (off-white and purple, from the Canva design), `canva-red` and `canva-navy` (rebuilt from the Canva account; editing the design in Canva
does not change them), `cards` (navy and mint), `split` (black and orange), `numbers` (purple and lime) and
`front-page` (newspaper, white and red). To change one draft only, edit `template` in its `post.json`.

To change the times, edit the scheduled task in the Claude app.

## A second Instagram page

`pages` in `config.json` holds further pages. `circuits` posts to @_gr_tech_circuits: chip and embedded
news one day and a lesson the next. Settings that a page does not have come from the main page.

- Its drafts use the same commands with the page's name, such as `bot.py brief circuits`, and appear in
  the same list of approval requests and on the same phone page.
- It has its own token. Add the account as an **Instagram Tester**, generate a token next to its name,
  and save it as the secret `INSTAGRAM_TOKEN_CIRCUITS`. Leave `INSTAGRAM_TOKEN` as it is. **3. Check
  Instagram connection** then lists both accounts.
- Lessons may only cite `reference_sites`. Check them before posting: a wrong lesson can damage parts.

## When something goes wrong

- **No request appeared:** check the task's latest run in the Claude app, then the runs under
  **Actions** on GitHub.
- **Merged but not posted:** fix the cause, then run **2. Post approved draft** with the post's
  name, such as `2026-12-17-morning`. It
  checks your recent posts first, so it will not post the same carousel twice.
- **A new draft arrives before you approve the old one:** the old request is closed, except that
  the evening draft leaves the same day's morning request open.

## Run on your own PC

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
.venv\Scripts\python -m pytest
.venv\Scripts\python bot.py brief      # prints the instructions and stories; write .work/draft.json
.venv\Scripts\python bot.py assemble   # checks the text and draws the slides
.venv\Scripts\python bot.py submit     # uploads the draft for approval
```
