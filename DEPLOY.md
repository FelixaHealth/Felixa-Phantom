# Felixa Phantom: online deployment

**The one address for the app is https://www.felixahealth.com/phantom/app/** The website passes that address on to this Railway service. No other address is used: not `phantom.felixahealth.com`, not `phantomapp.felixahealth.com`, and not the Railway address itself. Share, bookmark and link only the one above.

## Railway, the way Phantom runs with the Felixa master (no shared password, nothing kept on the server)

1. In Railway: New Project, Deploy from GitHub repo, `FelixaHealth/Felixa-Phantom`. It builds the `Dockerfile`.
2. Variables (Settings, Variables):
   - `FELIXA_NO_LOCAL_MODEL` = `1`
   - `FELIXA_VAULT` = `1`
   - `FELIXA_MASTER_URL` = `https://www.felixahealth.com/master`
   - `FELIXA_REQUEST_URL` = `https://www.felixahealth.com/phantom` (the link "I need a code: request access" opens it in a new tab, at the request form. The site address alone, or the page address with `#access`, ends up in the same place)
   - `FELIXA_ANTHROPIC_API_KEY` = the Claude API key (console.anthropic.com)
   - `FELIXA_ALLOWED_HOSTS` = the hosts the app answers to (keep it as it is set now; the public address is the one at the top)
   - `FORWARDED_ALLOW_IPS` = `*`
   Leave `FELIXA_PASSWORD` empty. No volume is needed: each visit lives in memory and the person's device keeps the workspace.
3. No custom domain is needed: the website serves the app at `https://www.felixahealth.com/phantom/app/`.
4. Check `https://www.felixahealth.com/phantom/app/health`: `"ok": true`, `"claude_ready": true`.
5. On the master: `HERMIT_CONTRIBUTE=1` and add `https://www.felixahealth.com` to `HERMIT_CONTRIB_ORIGINS`. The website's Phantom button opens `https://www.felixahealth.com/phantom/app/`.
6. Keep one replica.
7. Members: a person opens Phantom with an access code, or with an e-mail, a password and the 6-digit passcode of their authenticator app once an admin of their organisation has invited them. Admins add and remove members in the Members card on the Overview of the Workplace page (below the folders), or in Settings, Members; an invited member opens the link at `/vault/join`. The master keeps the accounts and the invitations and this app keeps nothing about them, so the master has to run its new licence routes for people before this app is updated.


Status: prepared and tested locally with fake models; not yet deployed to Railway.

## Recommended: the light setup with Claude (no model on the server)

A model of its own needs a big, costly machine and is slow on a server's processor. The light setup runs only the web app and sends the reading to Claude through an API key, so a small service is enough (start with 1 GB of memory).

1. In Railway, create a new project from the GitHub repository `FelixaHealth/Felixa-Phantom`. It builds the `Dockerfile`.
2. Add a volume to the service, mounted at `/data`. The database lives there. 1 GB is plenty.
3. Under Variables, add:
   - `FELIXA_NO_LOCAL_MODEL` = `1` (no model server, no download)
   - `FELIXA_ANTHROPIC_API_KEY` = your Claude API key (from console.anthropic.com). Optional: `FELIXA_OPENAI_API_KEY` for the OpenAI engines
   - `FELIXA_PASSWORD` = a strong password of at least 12 characters (everyone who signs in sees every workplace; the username is `felixa`)
4. Deploy, then under Settings, Networking, generate a public domain. Open it by its `https://` address and sign in.
5. Check `https://your-domain/health`: it should show `"ok": true` and `"claude_ready": true`.
6. Create a workplace, press New, add `sample_data/sample_guild_chat.csv`, choose a Claude engine on the last step and tick the box.

Things to know about this setup: your own Claude login (Claude Code) never works here, because the app switches it off whenever a password is set, so a hosted app cannot spend anyone's personal Claude usage. Every Claude check spends tokens from the API key's account. Messages are sent to Anthropic to be read, and the page asks each person to tick a box first. The app has one shared password, not separate accounts. Keep one replica, because the database is SQLite, and back up the volume.

## Checking a deploy

1. Open `/health`. It shows how the app is set up: `"access"` (`master`, `password` or `open`), `"vault"`, `"claude_ready"`, and `"engine_host"` (`cloudflare` when the Ollama on the owner's Mac is reached through the tunnel, `remote` for another service, `local` for a model in the container).
2. The first lines of the Railway deploy log hold one line, `Felixa Phantom config: ...`, that says the same, with each key shown only as `set` or `NOT set`. A key is never printed.
3. Ask Felixa uses the engine the Felixa master assigned to the organisation: `claude` needs `FELIXA_ANTHROPIC_API_KEY` on this service, `local` needs the Ollama model reachable. When the assigned engine is not ready, it answers from the result statements without a model, so it never fails.
4. Request access on the website form, approve it in the Master, enter the mailed code in the app. Keep one replica.

## The Phantom engine (Ollama) and the testing logins

**The model.** Phantom engine = `qwen2.5:32b`. It is the only local model Hermit has measured (Tracks: 0.57 against 0.80 for Claude Sonnet and 0.76 for Haiku, on 24 made-up chats), and it is the base the Training Lab teaches. Hermit's own server default is `qwen2.5:14b` (about 10 GB of memory; 32b needs about 20 GB or a GPU). Use 14b only until a machine with enough memory is ready. Train in the Training Lab, then load the trained model under the same name or set `FELIXA_LOCAL_MODEL` to its new name.

**Where it runs (no tunnel).** A second Railway service from the image `ollama/ollama`, with a volume at `/root/.ollama` and at least 24 GB of memory (a GPU host is much faster: on a processor alone a 32b check takes minutes). After the first start, open its shell once and run `ollama pull qwen2.5:32b`. Do not give this service a public domain: Phantom reaches it on Railway's private network.

On the Phantom service set:
- `FELIXA_OLLAMA_URL` = `http://<ollama-service-name>.railway.internal:11434`
- `FELIXA_LOCAL_MODEL` = `qwen2.5:32b`
- remove `FELIXA_NO_LOCAL_MODEL` (the local engine is then offered again)

With a remote `FELIXA_OLLAMA_URL` the Phantom container starts no model server and downloads nothing. The Felixa master chooses per organisation whether it reads with Claude (API key) or with the Phantom engine.

**Where it runs (your Mac through a Cloudflare Tunnel).** Instead of a second Railway service, Phantom can use the Ollama that runs on your own Mac. The tunnel on the Mac carries raw TCP to Ollama (its ingress is `tcp://127.0.0.1:11434`), and Cloudflare Access lets in only clients that carry a service token. The Phantom image includes `cloudflared`; with `FELIXA_OLLAMA_CF_HOST` set, `cftunnel.py` runs `cloudflared access tcp` and hands `127.0.0.1:11434` to Ollama on the Mac, so the container starts no model server and downloads nothing.

On the Mac: Ollama runs, the model is pulled, and `cloudflared tunnel run` serves the tunnel (for example `ollama.felixa.download`, ingress `tcp://127.0.0.1:11434`), with an Access application for that hostname and a Service Auth policy for a service token. The same tunnel and token serve Hermit.

On the Phantom service in Railway set (the token is a secret: copy it between Railway services without printing it):
- `FELIXA_OLLAMA_CF_HOST` = the tunnel hostname, for example `ollama.felixa.download`
- `FELIXA_OLLAMA_CF_ID` = the service token Client ID
- `FELIXA_OLLAMA_CF_SECRET` = the service token Client Secret
- `FELIXA_OLLAMA_URL` = `http://127.0.0.1:11434` (or unset)
- `FELIXA_LOCAL_MODEL` = the model pulled on the Mac
- remove `FELIXA_NO_LOCAL_MODEL`

(For an HTTP tunnel ingress, `FELIXA_OLLAMA_URL=https://<hostname>` with the same ID and secret also works: Phantom sends them as `CF-Access-Client-Id` and `CF-Access-Client-Secret` headers.)

The Mac must stay awake with `cloudflared` and Ollama running. When it is off, the Phantom engine is unavailable and the other engines still work.

**Testing logins.** Your Claude login (Claude Code) and the OpenAI engines stay in the app for testing. The Claude login needs Claude Code installed and signed in on the same machine as the app, so it works on your own computer and not in a Railway container; on Railway use `FELIXA_ANTHROPIC_API_KEY` (and `FELIXA_OPENAI_API_KEY` for OpenAI). The paying customers use the API keys. Messages go to Claude or OpenAI only when the person ticks the box.

## With a model on the server


1. Push this directory to a private GitHub repository.
2. Create a Railway service from that repository (it builds the `Dockerfile`).
3. Attach a persistent volume at `/data`. Allow at least 10 GB for the model, the database and temporary files.
4. Set `FELIXA_PASSWORD` to a strong unique password of at least 12 characters (the launcher refuses a shorter one). The username defaults to `felixa` (`FELIXA_USERNAME` overrides it).
5. Give the service enough RAM for the model. The hosted default is `qwen2.5:3b`: start with 8 GB and check memory and latency. Set `FELIXA_LOCAL_MODEL` to use another model (`qwen2.5:7b` needs more RAM). The launcher downloads that model and starts the web app on the same one.
6. Deploy and generate an HTTPS domain. Only the web port is exposed; Ollama listens on loopback.
7. Wait for `/health` to show `local_model_ready: true`, then run an analysis on `sample_data/sample_guild_chat.csv` and download the PDF.

Sign-in needs https. The session cookie is `Secure`, so a browser keeps it only on an https page (or at `http://127.0.0.1` on the same computer): open the app by the https domain from step 6. Over a plain-http address the app accepts the right password, the browser drops the cookie and the sign-in form comes back; the form shows a notice when that happens. A proxy of your own in front of the app has to pass the original `Host` header on, or the app refuses the sign-in form as a request from another site.

This is one password-protected, shared workspace, not separate customer accounts: everyone who signs in sees every analysis. Keep one service replica, because the database is SQLite. Back up the volume. A backup holds whatever the database held when it was taken, including messages deleted since: Delete evidence and results (see the README) does not reach into backups or snapshots of the volume.

Wrong passwords are slowed down the same way at the sign-in form and for HTTP Basic: a client address that sends five wrong ones in a row has to wait 2 seconds before its next try, then 4, 8 and so on up to 5 minutes, and is answered with a 429 and a `Retry-After` header (nothing sleeps, so a flood of bad attempts does not slow the app for anyone else). Someone who is already signed in is not held up. The count is per address as the app sees it: if the platform's proxy hides visitors' addresses, every visitor shares one count, so set `FORWARDED_ALLOW_IPS` to the proxy's address and uvicorn reads the visitor's address from `X-Forwarded-For`. A sign-in lasts 30 days (`FELIXA_SESSION_DAYS` changes it), so the password is typed about once a month on each browser, and it survives a restart or a new deployment: the database keeps only a hash of each session and when it ends. `POST /logout` ends it at once. Changing nothing else, a browser's own password manager can fill the form, because it names its fields.

The app limits the size of a request itself: an upload may carry 75 MB of files in all, a paste about 17 MB and any other form 2 MB (see the README). A request that declares more is refused with a 413 before it is read, and one that declares nothing is cut off at the limit, so a huge or hostile transfer cannot fill the container's temporary folder. A body limit at the proxy would only be a second layer.

The first launch downloads the model (about 2 GB for the default `qwen2.5:3b`, about 4.7 GB for `qwen2.5:7b`). The app stays available during the download, and `/health` reports when the model is ready. The startup script refuses to run without a password of at least 12 characters and, on Railway, without a volume.

CPU inference is slow. A full run rates three units per model call, so 300 units is 100 calls plus Vibe Check batches of 40 messages. Vibe Check reads at most about 1,000 messages from at most 25 sources, so its cost is bounded however large the upload is. Lower `FELIXA_MAX_RATED_UNITS` if runs take too long. If the model stops answering, Vibe Check tries each batch twice and gives up after three batches in a row, so at most six calls that each wait up to `FELIXA_MODEL_TIMEOUT` (480 seconds by default); lower the timeout on a small instance if you would rather it gave up sooner.

## Your Claude login on a server of your own

The Claude login (Claude Code, no key) is off on a hosted app, because the program and your sign-in live on your own computer. On a server you run yourself you can turn it on: install Claude Code there, sign in once with `claude`, and set `FELIXA_CLAUDE_LOGIN=1`. Everyone who has the app password then uses your login, so share the password only with people you trust with it. On Railway there is no Claude Code, so use the Felixa engine, the word rules or an API key there.

Three switches decide which engines are offered: **Claude login**, **OpenAI login** and **OpenAI API key**. A switch that is off removes those engines from every list. The Settings page does not show them. The OpenAI login runs the Codex program signed in with your ChatGPT account (`codex login`), under the same rules as the Claude login: your own computer only, read-only, an empty folder, no API key variables; `FELIXA_CODEX_LOGIN` and `FELIXA_CODEX_CLI_PATH` work like their Claude twins, and `FELIXA_CODEX_MODEL` names a model (otherwise Codex chooses). The API key engines run on `FELIXA_OPENAI_API_KEY`. On a hosted app (password or device vault) the host decides with `FELIXA_CLAUDE_LOGIN` and the presence of the key; `FELIXA_CLAUDE_LOGIN=0` always wins.

## What a check costs

The engine step shows the price of the check on every engine, from the published price lists (Claude prices read from Anthropic's page, dated on screen) and the size of your messages, as a range. The local model and the word rules are free; the Claude login is included in your plan and shows what the same check would cost at API prices. Update the numbers in `prices.py` when the price lists change.

## How long messages are kept, and what stays

The server keeps nothing between visits: a person's workspace lives on their own device (see the device vault). The messages in it, and every result that quotes them (ratings with their reasons, findings, full Vibe Check runs), are deleted for good when the workspace is opened and 30 days have passed since the last upload or check. `FELIXA_RETENTION_DAYS` sets the time in days (0 keeps messages until a person deletes them), and without it the time is 30 days. The Settings page does not show it. A workplace with a task running is never touched. The workspace file is vacuumed after a deletion, so the copy kept on the device gets smaller.

What stays is only numbers: the scores and counts of each Vibe Check and Measures check, and a fixed, versioned record of each check (`check_facts`, see `facts.py`): messages per day, tone counts and means, first-half and second-half means, a member count and the dates. No message text, names or file names. Trends, the forecast and the progress report are built from these, so they keep working after the messages are gone. The numbers of a check are saved before its messages are deleted.

## The progress report

Each workplace's Report page has "Download progress report": one HTML file that reads as a report (how the score moved, where it is heading, what to try next, the table of checks) and carries a machine-readable block of the numbers of every check, with a checksum. The block holds scores, counts and dates only: no messages, no names of people, no file names, no reader or model names. "Add an earlier progress report" on the same page puts those checks back into a workplace, on this device or another, so trends and the forecast continue after a cleared browser, a new phone or a new computer. A file that was changed after it was made, comes from another product or version, holds too many checks or has dates in the future is refused with a plain reason. Checks already in the workplace (same date) are skipped. The server stores nothing of the report.
