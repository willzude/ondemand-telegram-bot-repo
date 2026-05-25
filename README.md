# Telegram OnDemand Assistant

A Telegram bot that turns an [OnDemand](https://on-demand.io) AI agent into a personal assistant you can chat with from your phone. Send any message to the bot and it forwards it to your agent — which can search the web, read your inbox, and use any other tool you've added in OnDemand — then sends the reply back.

## How it works

```
You (Telegram) ──► Bot (this code) ──► OnDemand agent ──► Tools (web, Gmail, …)
                                            │
You (Telegram) ◄── Bot (this code) ◄────────┘
```

The bot keeps one OnDemand session alive so the agent remembers context across messages. Send `/reset` to start a fresh conversation.

## Prerequisites

- Python 3.10 or newer
- A Telegram account
- An OnDemand account with at least one configured agent

## Setup

### 1. Create your Telegram bot

1. Open Telegram and message [@BotFather](https://t.me/BotFather).
2. Send `/newbot` and follow the prompts (display name, then a username ending in `bot`).
3. BotFather replies with an HTTP API token that looks like `7384756291:AAH...`. Save it.

### 2. Find your Telegram user ID

1. In Telegram, message [@userinfobot](https://t.me/userinfobot).
2. It replies with your numeric ID (e.g. `123456789`). Save it.

This locks the bot to just you — without it, anyone who finds your bot can use it (and burn through your OnDemand quota).

### 3. Get your OnDemand details

From your OnDemand dashboard you need:

- Your **API key**
- Your **agent ID(s)** — the agent(s) you've configured with whatever tools you want (web search, Gmail, etc.)
- The **endpoint ID** of the model your agent uses (e.g. `predefined-claude-4-7-opus`)

### 4. Clone and install

```bash
git clone <this-repo-url>
cd telegram-ondemand-assistant

python3 -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 5. Configure your environment

```bash
cp .env.example .env
```

Open `.env` in any text editor and fill in:

- `TELEGRAM_BOT_TOKEN` — from BotFather
- `TELEGRAM_ALLOWED_USER_ID` — your numeric ID from @userinfobot
- `ONDEMAND_API_KEY` — from OnDemand
- `ONDEMAND_AGENT_IDS` — comma-separated agent IDs
- `ONDEMAND_ENDPOINT_ID` — your model endpoint
- `ONDEMAND_FULFILLMENT_PROMPT` — the system prompt for your agent

### 6. Run

```bash
python bot.py
```

You should see:

```
Starting bot. Press Ctrl-C to stop.
```

Now open Telegram, find your bot, send it `/start`, and start chatting.

## Commands

| Command | What it does |
|---------|--------------|
| `/start` | Welcome message |
| `/help`  | List commands |
| `/reset` | Clear conversation memory and start fresh |

Anything else you send is forwarded to the agent as a query.

## Troubleshooting

**"Missing required env vars"** — check that `.env` exists and the variables it lists are filled in (no quotes around values, no trailing spaces).

**"Sorry, this bot is private."** — your Telegram ID doesn't match `TELEGRAM_ALLOWED_USER_ID`. Double-check it using @userinfobot.

**Bot doesn't reply at all** — make sure `python bot.py` is still running. The bot uses long polling, so if the script stops, the bot goes silent.

**Replies take a long time** — that's normal for tool calls (especially web search and Gmail). The bot shows a "typing…" indicator while waiting. Calls can take 30+ seconds.

**Got "Query failed: 401"** — your OnDemand API key is invalid or unset.

**Got "Query failed: 404"** — your agent ID is wrong, or the agent doesn't exist in your OnDemand workspace.

## Deploying to OnDemand Serverless (24/7 hosting)

Running locally is great for testing, but for an always-on bot you'll want to deploy it. The cleanest path — and the one the Udemy course follows — is OnDemand's own **Serverless Applications** platform. Everything stays in one ecosystem: the agent, the bot, the dashboard.

### How webhook mode works

When deployed, the bot stops *polling* Telegram for messages and instead receives them via *webhook*: Telegram pushes each message to a public URL. That URL is what OnDemand Serverless gives you when you deploy.

The code already supports both modes automatically:
- `WEBHOOK_URL` env var **blank** → polling mode (local dev)
- `WEBHOOK_URL` env var **set** → webhook mode (production)

### Step 1 — Push this repo to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/<your-username>/<repo-name>.git
git push -u origin main
```

Double-check `.env` is **not** in the commit (it's gitignored, but verify with `git status`).

### Step 2 — Create the Serverless Repository in OnDemand

In the OnDemand dashboard, go to **Tools & Deployment → Serverless Applications → Repository → Create Repository**:

- **Repository name** — anything you like
- **Repository platform** — GitHub (or Bitbucket if that's where you pushed)
- **Repository visibility** — Public or Private (matching your GitHub setup)
- **Repository URL** — `https://github.com/<your-username>/<repo-name>` (no `/src`, no trailing slash)
- **Access token** — a GitHub Personal Access Token (PAT). Required even for public repos if you want auto-deploys on push.

### Step 3 — Create the Configuration

Go to **Configuration → Create Configuration**:

- **Application name** — lowercase, no spaces, 5–50 characters (e.g. `telegram-assistant`)
- **Repository** — pick the one you just created
- **Branch name** — `main`
- **Automatic Build** — enable if you want pushes to GitHub to auto-redeploy
- **Dockerfile Path** — `Dockerfile` (the file at the repo root)

Wait for the configuration to reach status **Succeeded** before continuing.

### Step 4 — Create the Endpoint

Go to **Endpoints → Create Endpoint**:

- **Configuration** — pick the configuration you just created
- **Endpoint name** — lowercase, no spaces, 5–32 characters (e.g. `telegram-bot`)
- **Compute Class** — 1 vCPU is plenty for this workload
- **Instances Count** — 1
- **Target Port** — `8080` (must match `PORT` below)
- **Environment Variables** — add every variable from your `.env` file **except** `WEBHOOK_URL` for now (we'll come back to it). Key ones:
  - `TELEGRAM_BOT_TOKEN`
  - `TELEGRAM_ALLOWED_USER_ID`
  - `ONDEMAND_API_KEY`
  - `ONDEMAND_EXTERNAL_USER_ID`
  - `ONDEMAND_AGENT_IDS`
  - `ONDEMAND_ENDPOINT_ID`
  - `ONDEMAND_FULFILLMENT_PROMPT`
  - `ONDEMAND_TEMPERATURE`
  - `ONDEMAND_TOP_P`
  - `PORT=8080`

Deploy the endpoint. OnDemand will give you a public HTTPS URL once it's running.

### Step 5 — Set WEBHOOK_URL and redeploy

1. Copy the public URL OnDemand gave you (looks something like `https://telegram-bot-abc123.on-demand.io`).
2. Edit the endpoint's environment variables and add `WEBHOOK_URL` set to that URL (no trailing slash).
3. Redeploy / restart the endpoint so it picks up the new env var.

### Step 6 — Register the webhook with Telegram

Telegram doesn't know your bot has a public URL yet. Tell it:

1. On your local machine, edit `.env` and add the `WEBHOOK_URL` you got from OnDemand.
2. Run:
   ```bash
   python set_webhook.py
   ```
3. You should see `✅ Webhook registered.`

You only need to do this once. (Run it again if your public URL ever changes.)

### Step 7 — Test on Telegram

Send a message to your bot. It should reply just like it did locally — except now it works whether your laptop is on or off.

### Troubleshooting deployment

**Endpoint won't start** — check the log viewer in the OnDemand dashboard. Most common cause: a required env var is missing.

**Webhook registered but bot doesn't reply** — verify the `WEBHOOK_URL` env var matches the actual public URL exactly. Check the endpoint logs for incoming requests.

**`Bad Request: bad webhook` when running `set_webhook.py`** — usually means `WEBHOOK_URL` has a typo or trailing slash, or your endpoint isn't actually publicly reachable yet.

**Want to go back to local polling?** Just stop messaging the bot through the deployment, run `python bot.py` locally, and you'll see your local instance pick up messages instead. To fully switch off webhook mode, run a `deleteWebhook` call to Telegram — easiest way is in a browser: `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/deleteWebhook`

## Project layout

```
.
├── bot.py                # Telegram bot entry point (polling + webhook modes)
├── ondemand_client.py    # OnDemand API wrapper
├── set_webhook.py        # One-off: register webhook with Telegram after deploy
├── Dockerfile            # Container build for OnDemand Serverless
├── requirements.txt      # Python dependencies
├── .env.example          # Template for your secrets
├── .env                  # Your actual secrets (gitignored)
├── .gitignore
└── README.md
```

## Security

The `.env` file contains your API keys and is excluded from git via `.gitignore`. **Never commit `.env`**. If you accidentally do, rotate every key immediately.

When deployed to OnDemand Serverless, env vars are configured in the dashboard, not in a file — keeping secrets out of the repo entirely.

## Next steps

- Add more tools to your OnDemand agent (calendar, Notion, custom APIs) — no code change needed here, the bot will use them automatically.
- Enable Auto Build on your OnDemand Serverless repository so `git push` triggers a redeploy.