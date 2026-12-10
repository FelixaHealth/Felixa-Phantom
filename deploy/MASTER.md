# Phantom and the master

The master is Hermit's owner dashboard. For Phantom it handles onboarding, payments and delivery of access, and nothing else.

**Phantom never sends results to the master.** No messages, names, scores, flags, charts or counts from an analysis leave the Phantom server except to Claude for reading (with the person's tick). The master holds who the customer is, what they bought and whether it is paid, nothing about what they analysed.

How it works (the same as Hermit):
1. A person asks for access on `www.felixahealth.com/phantom`. You get an e-mail and the request appears in the Master.
2. In the Master you approve it with a setup: reader (`claude` or `local`), options, caps for 7 / 30 / 365 days, trial, price. The person gets the code by e-mail.
3. They open Phantom (phone, installed app or website), enter the code once per device and use it. The device keeps the token and the workspace; this server keeps nothing between visits.
4. Phantom asks the master for the status at the start of a visit and every few minutes, and tells it only "one analysis used" (a number and a reference). Payments are written by hand in the Master's ledger; a pause or an ended trial shows the "Access paused" screen, and the person can still download their backup.

Settings: `FELIXA_MASTER_URL` (the master address), `FELIXA_REQUEST_URL` (the request page: "I need a code" opens it in a new tab, at the request form).

Training sharing (opt-in, like Hermit): the browser sends a chat straight to the master, after the person agreed and ticked the rights box. Phantom's server only hands the chat text to the browser on that tap and keeps nothing. For this the master must allow Phantom's address: add `https://phantom.felixahealth.com` to `HERMIT_CONTRIB_ORIGINS` on the master and set `HERMIT_CONTRIBUTE=1`. The option "teach" in the organisation's setup switches it on or off per customer.

Lost code and passkey: "I lost my code" on the sign-in page asks the master to e-mail a new code to the contact address of the organisation (same answer for any address, so no one can look up customers; 3 codes per organisation per hour). The master needs `https://phantom.felixahealth.com` in `HERMIT_CONTRIB_ORIGINS` (also used by the licence routes). A passkey is an optional lock on one device: the phone or computer asks for fingerprint, face or PIN before it opens the workspace. It stays on the device; nothing about it is sent to a server.
