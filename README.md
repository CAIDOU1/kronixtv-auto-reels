# KronixTV Daily Automated Instagram Reels (100% Free)

Generates and auto-posts 5 localized `1080x1920` football fixture Reels every day using:
- **GitHub Actions** (free daily scheduler + Ubuntu runner)
- **football-data.org** (free fixture API — Champions League, Premier League, LaLiga, Serie A, Bundesliga, Ligue 1, etc.)
- **GitHub Pages** (free public HTTPS video hosting required by Instagram's API)
- **Meta Instagram Graph API** (free official API — no Composio or Zapier paid plan needed)

---

## Step-by-Step Setup (One-Time Only)

### Step 1: Create a Free GitHub Repo & Upload These Files
1. Go to https://github.com/new and create a **Public** repo (e.g., `kronixtv-auto-reels`).
2. Upload all files/folders from this ZIP into the repo (including the hidden `.github/workflows/daily_reels.yml` folder).
3. Go to **Settings → Pages**:
   - Under **Source**, choose **Deploy from a branch**.
   - Select branch `main` and folder `/docs`, then click **Save**.
4. Wait ~1 minute. GitHub Pages will now host your rendered MP4s at:
   `https://YOUR_USERNAME.github.io/kronixtv-auto-reels/reels/kronixtv_uk.mp4`

### Step 2: Get Your Free Football API Key
1. Register for a free account at https://www.football-data.org/client/register
2. Copy the API token emailed to you.
3. In your GitHub repo, go to **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `FOOTBALL_DATA_API_KEY`
   - Value: *(paste your token)*

### Step 3: Connect Your 5 Instagram Accounts (Meta Free Official API)
For **each** of the 5 accounts (`@kronixtv.ma`, `.fr`, `.de`, `.es`, `.uk`):
1. Make sure the Instagram account is switched to **Professional (Creator or Business)** in the Instagram app.
2. Link each Instagram account to a **Facebook Page** (free; you can create one page per account in Facebook Settings → Linked Accounts).
3. Create a free developer app at https://developers.facebook.com/apps/ (Type: **Business**).
4. Add the **Instagram Graph API** product to the app.
5. Open **Graph API Explorer** (`https://developers.facebook.com/tools/explorer/`):
   - Select your app, generate a User Access Token with permissions:
     - `instagram_basic`
     - `instagram_content_publish`
     - `pages_show_list`
     - `pages_read_engagement`
   - Convert it to a **long-lived (60-day) token** (or a **never-expiring System User token** inside Meta Business Suite → Settings → System Users — recommended so it never expires!).
6. Query `GET /me/accounts?fields=name,instagram_business_account` to copy each account's **`instagram_business_account.id`**.

### Step 4: Add Your Encrypted Secrets to GitHub
Go to **Settings → Secrets and variables → Actions → New repository secret** and add:
- `IG_USER_ID_MA` and `IG_ACCESS_TOKEN_MA`
- `IG_USER_ID_FR` and `IG_ACCESS_TOKEN_FR`
- `IG_USER_ID_DE` and `IG_ACCESS_TOKEN_DE`
- `IG_USER_ID_ES` and `IG_ACCESS_TOKEN_ES`
- `IG_USER_ID_UK` and `IG_ACCESS_TOKEN_UK`

*(Secrets are encrypted — even on a Public repo, nobody can see them.)*

### Step 5: Test & Turn On Auto-Posting
1. Go to the **Actions** tab → **Daily KronixTV Instagram Reels** → **Run workflow**.
2. Once you confirm the 5 MP4s appear cleanly in `docs/reels/` and on your GitHub Pages URL, go to **Settings → Secrets and variables → Actions → Variables** tab:
   - Click **New repository variable**
   - Name: `ENABLE_PUBLISH`
   - Value: `true`
3. Done! From now on, every day at **08:00 UTC**, GitHub Actions will fetch today's matches, render all 5 localized Reels with your music, host them on GitHub Pages, and auto-post each one to its matching Instagram account.
