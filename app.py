"""Felixa Phantom: web app.

Upload or paste any communication. Felixa Phantom rates 13 observable communication signals, writes
evidence-linked guidance, and runs Vibe Check: friendliness, sentiment, toxicity, flagged messages,
trend and forecast. Everything runs on a local Ollama model; no cloud API or key is used.
"""
import atexit
import base64
import contextlib
import contextvars
import csv
import datetime
import hashlib
import zipfile
import io
import json
import logging
import math
import os
import re
import secrets
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, List, Optional
from html import escape as html_escape
from urllib.parse import quote, unquote, urlsplit

from fastapi.exceptions import RequestValidationError
from fastapi import Depends, FastAPI, File, Form, Path as PathParam, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException

import actview
import alongside
import analysis
import bei_charts
import communities
import organization
import confidential
import config
import dashboard
import deescalation
import incidents
import radar
import high_risk
import safety_module
import sentiment_phases
import flagged
import detail
import measures
import hermit_safety
import licence
import vault
from starlette.concurrency import run_in_threadpool
import timeframes
import ask
import demo_data
import envsetup
import runsettings
import pipeline
import prices
import track
import updater
import report
import recordings
import rules
import report_export
import store
import cloud
import linkfetch
import progress_report
import voice
import text_data
import whisper_models
import workplace
from model import local_model_ready, local_models, local_server_answers
import vibe_check
from vibe_check import SENSITIVITY_LABELS, ingest
from vibe_check.common import long_date, parse_ts

log = logging.getLogger('bei')
BASE_DIR = config.BASE_DIR
app = FastAPI(title=config.PRODUCT, docs_url=None, redoc_url=None, openapi_url=None)

SESSION_COOKIE = '__Host-felixa_session'
SESSION_SECONDS = 30 * 24 * 60 * 60            # a sign-in lasts 30 days, so the password is typed about once a month; FELIXA_SESSION_DAYS changes it


def session_seconds() -> int:
    try:
        days = float(os.getenv('FELIXA_SESSION_DAYS', ''))
        return max(60, int(days * 86400)) if days > 0 else SESSION_SECONDS
    except ValueError:
        return SESSION_SECONDS
MAX_QUEUED_JOBS = 5


# ---- sign-in -----------------------------------------------------------------------
class Throttled(Exception):
    """A client has sent too many wrong passwords and has to wait; `wait` is the seconds that are left."""

    def __init__(self, wait):
        super().__init__(wait)
        self.wait = wait


class SignIn:
    """What the server remembers about signing in, kept in one place so that the sign-in form and HTTP Basic obey the same rules.
    Guessing: attempt() is the only place a username and password are compared. A client (an address) may send a few wrong passwords;
    from the fifth in a row each one makes it wait longer (WAITS) before it is looked at again, and while it waits attempt() raises
    Throttled without comparing anything, so that a right guess is not told from a wrong one. Nothing sleeps: a throttled request is
    answered at once, so a flood of bad sign-ins cannot tie up the threads that serve everyone else. Only time clears a client's count
    (FORGET_SECONDS without a wrong password), not a sign-in that works: behind a shared address, a script using Basic could otherwise
    send one between the guesses of someone else.
    Sessions: the cookie holds a random token and nothing computed from the password, and the server keeps the only record of it (a
    hash of the token, and when it ends). Signing out deletes the record, and a cookie that someone captured says nothing about the
    password. The records are kept in the database as well as in memory, so a restart (a new deploy) does not sign anyone out."""

    WAITS = (0, 0, 0, 0, 2, 4, 8, 16, 32, 64, 128, 256, 300)       # seconds to wait after the 1st, 2nd ... wrong password in a row; the last repeats
    FORGET_SECONDS = 15 * 60
    MAX_CLIENTS = 10_000                                           # clients with wrong passwords remembered; the quietest are forgotten first
    MAX_SESSIONS = 10_000                                          # sessions kept; the oldest end first

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.failures = OrderedDict()       # client -> (wrong passwords in a row, when the last came); the longest quiet first
        self.sessions = OrderedDict()       # sha256 of a session token -> when it ends; the oldest first, so the ended ones come first too

    def attempt(self, client, username, password):
        """True when the username and password are the configured ones. Raises Throttled while the client has to wait."""
        expected = os.getenv('FELIXA_PASSWORD', '')
        with self.lock:
            now = self.clock()
            count, last = self.failures.get(client, (0, 0.0))
            if count and now - last > self.FORGET_SECONDS:
                count = 0
            wait = last + self.WAITS[count - 1] - now if count else 0
            if wait > 0:
                raise Throttled(math.ceil(wait))
            signed_in = bool(expected) & secrets.compare_digest(username.encode(), os.getenv('FELIXA_USERNAME', 'felixa').encode()) \
                & secrets.compare_digest(password.encode(), expected.encode())
            if not signed_in:
                self.failures.pop(client, None)                    # put back last, so the table stays in order of the last wrong password
                if len(self.failures) >= self.MAX_CLIENTS:
                    self.failures.popitem(last=False)
                self.failures[client] = (min(count + 1, len(self.WAITS)), now)
            return signed_in

    @staticmethod
    def session_key(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def start_session(self):
        """Records a new session and returns the token for its cookie."""
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = self.clock()
            dropped = []
            while self.sessions and (len(self.sessions) >= self.MAX_SESSIONS or next(iter(self.sessions.values())) <= now):
                dropped.append(self.sessions.popitem(last=False)[0])
            self.sessions[self.session_key(token)] = now + session_seconds()
        self._keep(lambda: (store.session_drop(*dropped) if dropped else None, store.session_save(self.session_key(token), time.time() + session_seconds())))
        return token

    @staticmethod
    def _keep(action):
        """Runs a database step of a session. A failure never stops a sign-in: the session then lives in memory only, as before."""
        try:
            return action()
        except Exception:
            log.warning('could not keep a session in the database')

    def valid_session(self, token):
        key = self.session_key(token)
        with self.lock:
            ends = self.sessions.get(key)
            if ends is not None:
                if ends > self.clock():
                    return True
                self.sessions.pop(key, None)                         # over: gone from memory and from the database
                self._keep(lambda: store.session_drop(key))
                return False
        left = self._keep(lambda: store.session_ends(key))           # not in memory: a session that began before a restart
        if left is None:
            return False
        with self.lock:
            self.sessions[key] = self.clock() + max(0.0, left - time.time())
        return True

    def end_session(self, token):
        key = self.session_key(token)
        with self.lock:
            self.sessions.pop(key, None)
        self._keep(lambda: store.session_drop(key))


sign_in = SignIn()


def client_of(request):
    """The address that stands for the sender of a request in the count of wrong passwords. Behind a proxy it is the proxy's, unless
    uvicorn is told to trust the proxy's X-Forwarded-For (FORWARDED_ALLOW_IPS), which it then puts in request.client itself."""
    return request.client.host if request.client else ''


def basic_credentials(request):
    """The (username, password) of an Authorization: Basic header, or None when there is none or it is malformed."""
    try:
        scheme, token = request.headers.get('authorization', '').split(' ', 1)
        username, password = base64.b64decode(token, validate=True).decode().split(':', 1)
    except (ValueError, UnicodeError):
        return None
    return (username, password) if scheme.lower() == 'basic' else None


LOGIN_SCRIPT = """if (window.isSecureContext === false) {document.getElementById('plain-http').hidden = false;
    document.getElementById('username').setAttribute('aria-describedby', 'plain-http');}"""


def login_page(error=False, wait=0):
    """The sign-in page: after a wrong password with `error`, and with `wait` (seconds) when the client has to wait before another try.
    The session cookie is Secure and __Host- prefixed, which a browser keeps only on an https page or at a localhost address. Opened over
    plain http at a LAN address or a host name, the right password was accepted and the browser then dropped the cookie, so the form came
    back with no word of why. Whether the browser will keep it is exactly window.isSecureContext, which the server cannot know (behind a
    proxy that ends https it sees http), so every version of the page carries a notice that a script shows when that is false."""
    notice = ''
    if wait:
        notice = f'Too many incorrect attempts. Please try again in {wait} second{"" if wait == 1 else "s"}.'
    elif error:
        notice = 'Incorrect username or password. Please try again.'
    message = f'<p role="alert">{notice}</p>' if notice else ''
    return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in | Felixa Phantom</title>
    <link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
    <link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#f5efe0"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Felixa"><script src="/pwa.js" defer></script>
    <style>body{margin:0;color:#fff;font:17px system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;
    background:#242e22}
    main{box-sizing:border-box;padding:24px;width:min(380px,92vw);text-align:center}
    .logo{display:block;width:min(150px,46vw);height:min(150px,46vw);margin:0 auto 6px}.flogo{object-fit:cover}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
    .tag{margin:0 0 20px;font-size:15px;color:#e6efe8;text-wrap:balance}form{text-align:left}
    input[type=text],input[type=password]{box-sizing:border-box;width:100%;padding:13px 15px;margin:0 0 10px;font:inherit;border-radius:12px;border:1px solid rgba(255,255,255,.25);background:rgba(0,0,0,.28);color:#fff}
    input::placeholder{color:rgba(255,255,255,.6)}input:focus{outline:2px solid #fbe9a6}
    .keep{display:flex;align-items:center;gap:8px;font-size:14px;margin:6px 2px 14px}.keep input{width:18px;height:18px;margin:0;accent-color:#e8c14e}
    button{box-sizing:border-box;width:100%;padding:13px;font:700 17px system-ui,sans-serif;border-radius:12px;cursor:pointer;color:#2a1d03;border:1px solid #9a7008;
    background:linear-gradient(180deg,#fbe9a6 0%,#e8c14e 38%,#b8860b 52%,#e9c65c 78%,#f7e29a 100%);box-shadow:inset 0 1px 0 rgba(255,255,255,.75),0 4px 12px rgba(0,0,0,.35)}
    [role=alert]{background:rgba(0,0,0,.3);color:#ffe3a0;padding:10px 14px;border-radius:10px;font-size:15px;margin:0 0 12px}
    #plain-http{background:rgba(0,0,0,.3);color:#ffe3a0;padding:12px 16px;border-radius:10px;font-size:15px;text-align:left}</style></head>
    <body><main><img class="logo flogo" src="/logo-anim.webp?v=2" alt="Felixa Phantom" width="150" height="150"><h1 class="sr">Sign in</h1>
    <p class="tag">Felixa Phantom monitors your environment to keep people safe online.</p>
    <p id="plain-http" role="alert" hidden>Sign-in needs a secure connection. This page is open over plain http, so your browser would not keep
    your sign-in and you would land back here. Open the app over https, or on the computer that runs it at http://127.0.0.1 (same port).</p>""" + message + """
    <form method="post" action="/login"><label class="sr" for="username">Username</label>
    <input id="username" name="username" type="text" placeholder="Username" autocomplete="username" required autofocus>
    <label class="sr" for="password">Password</label><input id="password" name="password" type="password" placeholder="Password" autocomplete="current-password" required>
    <label class="keep"><input type="checkbox" name="keep" value="1" checked> Keep me signed in</label>
    <button type="submit">Sign in</button></form></main>
    <script>""" + LOGIN_SCRIPT + """</script></body></html>""",
                        status_code=429 if wait else 401 if error else 200, headers={'Retry-After': str(wait)} if wait else None)


@app.get('/login', response_class=HTMLResponse)
def login_get():
    return login_page()


@app.post('/login')
def login_post(request: Request, username: str = Form(''), password: str = Form(''), keep: str = Form('')):
    try:
        signed_in = sign_in.attempt(client_of(request), username, password)
    except Throttled as slow:
        return login_page(wait=slow.wait)
    if not signed_in:
        return login_page(error=True)
    response = RedirectResponse('/', status_code=303)
    response.set_cookie(SESSION_COOKIE, sign_in.start_session(), max_age=session_seconds() if keep else None, secure=True, httponly=True, samesite='strict', path='/')
    return response


# the key on the passkey buttons: the same key as on the Hermit sign-in, drawn in the button's own text colour
KEY_ICON = ('<svg class="kicon" viewBox="0 0 76 36" width="34" height="16" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="14" cy="18" r="11"/><circle cx="14" cy="12.4" r="3"/><circle cx="9.1" cy="20.8" r="3"/><circle cx="18.9" cy="20.8" r="3"/><path d="M25 18H71M30 12v12M71 18v10M63 18v8M55 18v11M47 18v7"/></g></svg>')


def vault_page(error='', paused=''):
    """The page where a visit opens its workspace: from this device (a script sends it) or a new one."""
    message = f'<p role="alert">{error}</p>' if error else ''
    lic = licence.enabled()
    ask = licence.request_url()
    ask_link = f'<a class="file" href="{html_escape(ask, quote=True)}" target="_blank" rel="noopener">I need a code: request access</a>' if ask else ''      # a new tab: the code page stays open for the code
    terms_link = f'<a class="tm-link" href="{html_escape(licence.terms_url(), quote=True)}" target="_blank" rel="noopener">Terms</a>' if lic else ''
    code_box = ('''<div id="lic-setup" class="si" hidden><h1 class="sr">Felixa Phantom</h1><p id="su-days" class="sr">Try Phantom free. No card needed.</p>
    <button type="button" id="su-go" class="pri">Start free trial</button>
    <div class="or" id="su-or"><span>or</span></div>
    <button type="button" id="su-req" class="alt"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#ffd21f" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4h16v12H9l-5 4z"/><path d="M8 8.5h8M8 12h5"/></svg><span>Request access</span></button>
    <button type="button" id="su-dl" class="alt"><img src="/apple-touch-icon.png" alt="" width="44" height="44" style="border-radius:10px"><span>Install app</span></button><div id="su-steps" class="steps" hidden></div>
    <a class="back" href="https://www.felixahealth.com/phantom/">\u2190 Back to the website</a></div>
    <form id="lic-trial" hidden novalidate><h1 class="lk-h">Start free trial</h1><p id="su-trial-p">Your trial starts now. You can add people later.</p>
    <label class="fl" for="su-name">Your name</label><input id="su-name" autocomplete="name" maxlength="80">
    <label class="fl" for="su-mail">Your e-mail</label><input id="su-mail" type="email" autocomplete="email" maxlength="120">
    <label class="fl" for="su-org">Organisation name (optional)</label><input id="su-org" autocomplete="organization" maxlength="80">
    <div class="hr"><button type="submit" id="su-start" class="pri">Start free trial</button><button type="button" id="su-back">Back</button></div></form>
    <form id="lic-login" class="si sg" hidden novalidate><h1 class="lk-h" title="Use at least 12 characters.">Create account</h1>
    <div class="lx"><input id="lg-mail" type="email" readonly aria-label="E-mail"><b class="ic" title="Your e-mail"><svg viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg></b></div>
    <div class="lx"><input id="lg-pw" type="password" autocomplete="new-password" placeholder="Password" aria-label="Password"><button type="button" class="ic" id="lg-eye" aria-label="Show password" title="Show password"><svg viewBox="0 0 24 24"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg></button><u id="lg-bar"></u></div>
    <div id="lg-agree"></div><p class="lg-note" id="lg-about" hidden><b class="i">i</b> About these terms</p>
    <div class="hr"><button type="submit" id="lg-go" class="pri">Create account</button><button type="button" id="lg-skip" hidden>Continue</button></div></form>
    <form id="lic-ask" class="si sg" hidden novalidate><h1 class="lk-h">Set up Phantom</h1><p>Tell the Felixa team who you are. You get a code once they approve.</p>
    <label class="fl" for="rq-name">Your name</label><input id="rq-name" autocomplete="name" maxlength="80" style="letter-spacing:0">
    <label class="fl" for="rq-mail">Your e-mail</label><input id="rq-mail" type="email" autocomplete="email" maxlength="120" style="letter-spacing:0">
    <label class="fl" for="rq-org">Organisation</label><input id="rq-org" autocomplete="organization" maxlength="80" style="letter-spacing:0">
    <label class="fl" for="rq-note">Note (optional)</label><input id="rq-note" maxlength="300" style="letter-spacing:0">
    <fieldset id="rq-opts" class="opts" hidden></fieldset>
    <div id="rq-confirm" class="ask-box" role="alert" hidden><span id="rq-confirm-t"></span><button type="button" id="rq-yes">Yes, send it</button><button type="button" class="file" id="rq-no">No</button></div>
    <div class="hr"><button type="submit" id="rq-go" class="pri">Continue</button><button type="button" id="rq-back">Back</button></div></form>
    <div id="lic-wait" class="si sg" hidden><h1 class="lk-h">Set up Phantom</h1><p id="wt-p">Your request was sent. Waiting for the Felixa team to approve it. You can leave this page open or come back later.</p>
    <p class="lk-msg" id="wt-msg" role="status" aria-live="polite"></p>
    <div id="wt-cancel" class="ask-box" role="alert" hidden><span>Cancel your request? You can send a new one later.</span><button type="button" id="wt-yes">Yes, cancel it</button><button type="button" class="file" id="wt-no">No, keep waiting</button></div>
    <div class="hr"><button type="button" id="wt-check" class="pri">Check now</button><button type="button" id="wt-stop">Cancel the request</button></div></div>
    <div id="lic-code" class="si sg" hidden><h1 class="lk-h">Enter your code</h1><p id="lic-code-p">Write the code your administrator gave you.</p>
    <label class="fl" for="lic-input">Code</label><input id="lic-input" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="14">
    <div class="hr"><button type="button" id="lic-go" class="pri">Activate</button><button type="button" id="lic-code-back">Back</button><button type="button" id="mem-open" hidden>Sign in</button></div><button type="button" id="lic-lost-open" hidden>I lost my code</button><span hidden>''' + ask_link + '''</span></div>
    <form id="lic-member" class="si" hidden novalidate><h1 class="lk-h">Sign in</h1>
    <p id="mem-who" hidden><i></i><span id="mem-who-mail"></span><button type="button" class="lnk" id="mem-notyou">Not you?</button></p>
    <input id="mem-mail" type="email" autocomplete="username" placeholder="Email" aria-label="Email">
    <div class="lx"><input id="mem-pw" type="password" autocomplete="current-password" placeholder="Password" aria-label="Password"><button type="button" class="ic" id="mem-eye" aria-label="Show password" title="Show password"><svg viewBox="0 0 24 24"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg></button></div>
    <div class="mo"><label class="keep"><input type="checkbox" id="mem-keep" checked> Keep me signed in</label><button type="button" class="lnk" id="mem-forgot">Forgot password?</button></div>
    <button type="submit" id="mem-go" class="pri">Sign in</button>
    <button type="button" id="mem-pk" class="alt"><svg viewBox="0 0 24 24"><circle cx="8" cy="12" r="3.5"/><path d="M11.5 12H21M17 12v3M20 12v2"/></svg><span>Sign in with a passkey</span></button>
    <div class="or"><span>or</span></div>
    <button type="button" id="mem-back" class="alt"><svg viewBox="0 0 24 24"><path d="M3 8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a2 2 0 0 0 0-4z"/><path d="M8 12h.01M12 12h.01M16 12h.01"/></svg><span>Use an access code</span></button>
    <p class="mem-links"><button type="button" class="lnk" id="mem-trial">Start free trial</button><button type="button" class="lnk" id="mem-req">Request access</button></p><button type="button" id="mem-set" hidden>Back</button></form>
    <form id="lic-forgot" class="si sg" hidden novalidate><h1 class="lk-h">Forgot password</h1><p>Write the e-mail of your Phantom account. We send a link to choose a new password.</p>
    <label class="fl" for="fg-mail">E-mail</label><input id="fg-mail" type="email" autocomplete="email">
    <p class="lk-msg" id="fg-msg" role="status" aria-live="polite"></p>
    <div class="hr"><button type="submit" id="fg-go" class="pri">Send link</button><button type="button" id="fg-back">Back</button></div></form>
    <form id="lic-passcode" class="si sg" hidden novalidate><h1 class="lk-h">One more step</h1><p>Enter the 6 digits from your authenticator app.</p>
    <label class="fl" for="mem-code">Passcode</label><input id="mem-code" inputmode="numeric" autocomplete="one-time-code" maxlength="6">
    <div class="hr"><button type="submit" id="mem-code-go" class="pri">Continue</button><button type="button" id="mem-code-back">Back</button></div></form>
    <div id="lic-lost" class="si sg" hidden><h1 class="lk-h">I lost my code</h1><p>Enter the e-mail address you asked for access with. If it is on file, a new code is on its way.</p>
    <label class="fl" for="lic-mail">E-mail</label><input id="lic-mail" type="email" autocomplete="email" style="letter-spacing:0">
    <div class="hr"><button type="button" id="lic-lost-go" class="pri">E-mail me a new code</button><button type="button" id="lic-lost-back">Back</button></div></div>
    <div id="lic-pk" class="si sg" hidden><h1 class="lk-h">Signed in</h1><p class="lk-b">Lock this device with a passkey?</p>
    <p>Next time your fingerprint, face or PIN opens your workspace. Your device checks it is you.</p>
    <button type="button" id="lic-pk-yes" class="lk-key">''' + KEY_ICON + '''Set up a passkey</button>
    <button type="button" class="lnk" id="lic-pk-no">Not now</button><p id="lic-pk-msg" class="lk-msg" role="status" aria-live="polite"></p></div>
    <div id="lic-paused" class="si sg" hidden><p id="lic-why"></p><a class="file" id="lic-backup" href="/vault/export?download=1" hidden>Download my backup</a>
    <button type="button" id="lic-again">Enter a new code</button><button type="button" id="lic-ask-full">Ask for full access</button></div>
    <div id="lic-terms" class="si sg" hidden><h1 class="lk-h">Terms</h1><p id="tm-intro"></p>
    <input id="tm-mail" type="email" autocomplete="email" maxlength="200" placeholder="Your e-mail" aria-label="Your e-mail" hidden>
    <div id="tm-boxes"></div><div id="tm-notes"></div>
    <div class="hr"><button type="button" id="tm-go" class="pri" disabled>Accept and Continue</button><button type="button" id="tm-back">Back</button></div></div>
    <style>
#vault-msg:empty{display:none}
#tm-boxes{display:grid;gap:10px;margin:12px 0}.si label.tm-box{display:grid!important;grid-template-columns:22px 1fr;gap:10px;margin:0!important;padding:12px;border:1px solid rgba(255,255,255,.3);border-radius:12px;font:400 15px/1.5 system-ui,sans-serif!important;color:#fff!important;cursor:pointer}
.si .tm-box input{width:20px!important;height:20px!important;min-height:0!important;padding:0!important;margin:1px 0 0!important;accent-color:#e8c14e}.tm-box a{margin-left:6px;color:#ffe81a;white-space:nowrap}
.si #tm-notes p{margin:0 0 8px!important;font-size:13px!important;line-height:1.45!important;color:#c9c9c9!important}
/* Sign in and Create account: the same design as Hermit (same sizes, same order; only the colours differ) */
html:has(main[data-vault-open]){background:#09080B!important}
main[data-vault-open] img.sil-logo{animation:none!important}
main[data-vault-open]{width:min(340px,calc(100vw - 32px))!important;padding:0!important;gap:10px!important}
main[data-vault-open] img.sil-logo{height:84px!important;width:auto!important;object-fit:contain!important;margin:0 auto 2px!important}
#lic-member,#lic-login{display:flex!important;flex-direction:column!important;gap:10px!important}#lic-member[hidden],#lic-login[hidden]{display:none!important}
#lic-member h1.lk-h,#lic-login h1.lk-h{margin:0 0 -4px!important;text-align:center!important;font:700 14px/1 system-ui,sans-serif!important;letter-spacing:.16em!important;text-transform:uppercase!important;color:#C6F58A!important;-webkit-text-fill-color:#C6F58A!important}
#lic-login h1.lk-h{cursor:help}#lic-login h1.lk-h:after{content:"i";display:inline-grid;place-items:center;width:16px;height:16px;margin-left:8px;vertical-align:middle;border-radius:50%;border:1px solid rgba(215,210,201,.35);color:#9FB09A;-webkit-text-fill-color:#9FB09A;font:600 10px/1 system-ui;letter-spacing:0;text-transform:none}
#lic-member input,#lic-login input[type=email],#lic-login input[type=password],#lic-login input[type=text]{box-sizing:border-box!important;width:100%!important;min-height:44px!important;height:44px!important;padding:0 44px 0 14px!important;border-radius:12px!important;border:1px solid rgba(215,210,201,.26)!important;background:rgba(16,24,15,.85)!important;color:#F2F2EA!important;font:400 14px system-ui,sans-serif!important;box-shadow:inset 0 1px 3px rgba(0,0,0,.35)}
#lic-member input:focus,#lic-login input:focus{border-color:rgba(215,210,201,.5)!important;outline:none!important}#lic-login input[readonly]{color:#9FB09A!important}
#lic-member .lx,#lic-login .lx{position:relative}
#lic-member .ic,#lic-login .ic{position:absolute!important;right:0!important;top:0!important;width:44px!important;height:44px!important;min-height:0!important;display:grid!important;place-items:center!important;padding:0!important;margin:0!important;background:none!important;border:0!important;box-shadow:none!important;color:#9FB09A!important;cursor:pointer}
#lic-member .ic:hover,#lic-login button.ic:hover{color:#7BDC4A!important}#lic-member svg,#lic-login .ic svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#lic-login .lx u{position:absolute;left:14px;right:14px;bottom:5px;height:2px;border-radius:2px;background:rgba(255,255,255,.08);overflow:hidden;text-decoration:none;pointer-events:none}
#lic-login .lx u:after{content:"";display:block;height:100%;width:var(--w,0%);background:linear-gradient(90deg,#4DBB2B,#C6F58A);border-radius:2px;transition:width .15s}
#lic-member .mo{display:flex!important;justify-content:space-between;align-items:center;margin:0 2px}#lic-member .keep{display:flex!important;align-items:center;gap:8px;margin:0!important;font:400 12.5px system-ui,sans-serif!important;color:#E6E3DC!important;cursor:pointer}#lic-member .keep input{appearance:none;-webkit-appearance:none;width:16px!important;height:16px!important;min-height:0!important;padding:0!important;margin:0!important;border-radius:5px!important;border:1.5px solid #7BDC4A!important;background:transparent!important;display:grid;place-items:center;box-shadow:none;cursor:pointer}#lic-member .keep input:checked{background:#7BDC4A!important}#lic-member .keep input:checked:after{content:"";width:4px;height:8px;border:solid #0c1a07;border-width:0 2px 2px 0;transform:rotate(45deg) translate(-1px,-1px)}
#lic-member .lnk{width:auto!important;min-height:0!important;padding:0!important;margin:0!important;background:none!important;border:0!important;box-shadow:none!important;font:400 12.5px system-ui,sans-serif!important;color:#C6F58A!important;text-decoration:underline!important;text-underline-offset:3px}
#lic-member #mem-go,#lic-login #lg-go{width:100%!important;min-height:44px!important;height:44px!important;margin:0!important;border-radius:999px!important;border:0!important;font:700 14px system-ui,sans-serif!important;color:#0c1a07!important;background:linear-gradient(180deg,#C6F58A 0%,#7BDC4A 50%,#4DBB2B 100%)!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.55),inset 0 -2px 0 rgba(0,0,0,.18),0 8px 20px rgba(0,0,0,.45)!important}
#lic-member #mem-go:active,#lic-login #lg-go:active{transform:translateY(1px)}#lic-login #lg-go:disabled{opacity:.45;box-shadow:none!important;cursor:not-allowed}
#lic-member .alt{width:100%!important;min-height:44px!important;height:44px!important;margin:0!important;padding:0 14px!important;border-radius:999px!important;border:1px solid rgba(123,220,74,.6)!important;background:transparent!important;color:#F2F2EA!important;font:600 14px system-ui,sans-serif!important;gap:9px!important;display:flex!important;align-items:center!important;justify-content:center!important}
#lic-member .alt svg{stroke:#7BDC4A}
#lic-member .or{display:flex!important;align-items:center!important;gap:12px!important;margin:0!important;color:#9FB09A!important;font:400 12px system-ui,sans-serif!important}#lic-member .or:before,#lic-member .or:after{content:"";flex:1;height:1px;background:rgba(123,220,74,.35)}#lic-member .or span{padding:0!important;background:none!important}
#lic-member .mem-links{display:flex!important;flex-direction:row!important;justify-content:center;flex-wrap:wrap;gap:4px 14px;margin:2px 0 0!important}
#mem-who{margin:-2px 0 2px!important;display:flex;align-items:center;justify-content:center;gap:8px;font:400 12.5px system-ui,sans-serif!important;color:#9FB09A!important}#mem-who i{width:7px;height:7px;border-radius:50%;background:#7fd68a;box-shadow:0 0 6px #7fd68a}
#lic-member #mem-pk{order:5}#lic-member #mem-go{order:4}#lic-member .mo{order:3}#lic-member .or{order:6}#lic-member #mem-back{order:7}#lic-member .mem-links{order:8}
#lic-member.back #mem-pk{order:1;border:0!important;color:#0c1a07!important;font-weight:700!important;background:linear-gradient(180deg,#C6F58A 0%,#7BDC4A 50%,#4DBB2B 100%)!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.55),inset 0 -2px 0 rgba(0,0,0,.18),0 8px 20px rgba(0,0,0,.45)!important}
#lic-member.back #mem-pk svg{stroke:#0c1a07}#lic-member.back .lx{order:2}#lic-member.back #mem-who{order:0}#lic-member.back h1{order:-1}
#lic-member.back #mem-go{background:transparent!important;color:#F2F2EA!important;box-shadow:none!important;border:1px solid rgba(123,220,74,.6)!important}#lic-member.back .or{display:none!important}
#lg-agree{display:grid;gap:6px}
#lg-agree label.ck{display:flex!important;align-items:flex-start;gap:10px;margin:0!important;padding:6px 10px;border-radius:10px;border:1px solid rgba(215,210,201,.18);background:rgba(16,24,15,.85);font:400 12px/1.3 system-ui,sans-serif!important;color:#F2F2EA!important;cursor:pointer}
#lg-agree .ck input{appearance:none;-webkit-appearance:none;flex:none;width:16px!important;height:16px!important;min-height:0!important;margin:1px 0 0!important;padding:0!important;border-radius:5px!important;border:1.5px solid #7BDC4A!important;background:transparent!important;display:grid;place-items:center;cursor:pointer;box-shadow:none}
#lg-agree .ck input:checked{background:#7BDC4A!important}#lg-agree .ck input:checked:after{content:"";width:4px;height:8px;border:solid #0c1a07;border-width:0 2px 2px 0;transform:rotate(45deg) translate(-1px,-1px)}
#lg-agree .ck.all{border-color:rgba(123,220,74,.45);font-weight:600!important}#lg-agree .ck span{flex:1}#lg-agree .ck .rd{color:#C6F58A;text-decoration:none;font-size:14px;line-height:1.2}
.si p.lg-note{margin:0!important;display:flex;gap:8px;justify-content:center;align-items:center;font:400 11.5px system-ui,sans-serif!important;color:#9FB09A!important;cursor:help}
.lg-note .i{display:inline-grid;place-items:center;width:16px;height:16px;border-radius:50%;border:1px solid rgba(215,210,201,.35);font:600 10px/1 system-ui;font-style:normal}
.tm-link{display:none!important;margin:0 0 8px!important;font:400 11.5px system-ui,sans-serif!important;color:#9FB09A!important}main:has(#lic-login:not([hidden])) .tm-link{display:none}
#lic-member #mem-go,#lic-member #mem-pk,#lic-member .alt{width:auto!important;align-self:center!important;padding:0 28px!important}
#lic-member{width:min(280px,100%)!important;margin:0 auto!important}
.tm-link{display:block;margin:6px 0 12px;text-align:center;color:#ffe81a;font:400 14px system-ui,sans-serif}main:has(#lic-terms:not([hidden])) .tm-link{display:none}
main[data-vault-open]{width:min(560px,100%);padding:0 16px;display:flex;flex-direction:column;gap:12px}main[data-vault-open] .logo{width:min(56vw,30vh,240px);height:auto;margin:14px auto 12px}
#lic-code,#lic-member,#lic-passcode,#lic-lost,#lic-forgot,#lic-ask,#lic-wait,#lic-setup,#lic-trial,#lic-login{display:flex;flex-direction:column;gap:12px;text-align:left}
.si{display:flex!important;flex-direction:column!important;gap:0!important;text-align:left!important}
.si h1{margin:18px 0 14px!important;font:800 36px/1.15 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;letter-spacing:0!important;text-transform:none!important;color:#fff2c8!important;background:none!important;-webkit-text-fill-color:#fff2c8!important}
.si label{display:block!important;margin:14px 0 8px!important;font:700 18px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;color:#fff!important}
.si input{box-sizing:border-box!important;width:100%!important;min-height:58px!important;padding:8px 16px!important;border-radius:14px!important;border:2px solid #6e6e6e!important;background:#0d0d0d!important;color:#fff!important;font:400 18px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;letter-spacing:0!important;text-align:left!important;box-shadow:none!important;margin:0!important}
.si input:focus,.si input:focus-visible{border-color:#ffe81a!important;outline:none!important}
.si .pwhead{display:flex!important;justify-content:space-between!important;align-items:center!important}.si .pwhead label{margin:14px 0 8px!important}.si .pwhead .lnk{margin:14px 0 8px!important}
.si .lnk{width:auto!important;margin:0!important;padding:0!important;background:none!important;border:0!important;box-shadow:none!important;color:#ffe81a!important;font:400 18px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;text-decoration:underline!important;text-underline-offset:4px!important;cursor:pointer}
.si .pwwrap{position:relative!important}.si .pwwrap input{padding-right:60px!important}
.si .eye{position:absolute!important;right:6px!important;top:0!important;bottom:0!important;width:50px!important;margin:0!important;padding:0!important;border:0!important;background:none!important;box-shadow:none!important;color:#fff!important;display:flex!important;align-items:center!important;justify-content:center!important;cursor:pointer}
.si .pri,.si .alt,.si .back{display:flex!important;align-items:center!important;justify-content:center!important;gap:14px!important;box-sizing:border-box!important;width:100%!important;flex:none!important;min-height:64px!important;margin:0!important;padding:8px 16px!important;border-radius:999px!important;color:#fff!important;font:700 24px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;text-decoration:none!important;cursor:pointer;box-shadow:none!important}
.si .pri{margin-top:28px!important;border:2px solid #ffb02e!important;background:linear-gradient(180deg,#c98a35 0%,#6f4413 100%)!important}
.si .alt{margin-top:14px!important;min-height:58px!important;font-size:22px!important;border:2px solid #e9cf3a!important;background:transparent!important}
.si .back{margin-top:22px!important;border:0!important;background:none!important;color:#d8d8d8!important;font-size:20px!important}
.si .or{display:flex!important;align-items:center!important;gap:18px!important;margin:22px 0 8px!important;color:#d8d8d8!important;font:700 22px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important}
.si .or:before,.si .or:after{content:'';flex:1;height:2px;background:#8a8a8a}
.si .msg,.si .lk-msg{min-height:0!important;margin:12px 0 0!important;font-size:16px!important}.si .msg:empty{display:none!important}
.si button:disabled{opacity:.5}.si[hidden],.si [hidden]{display:none!important}
.sil{display:none}
@media(max-width:600px),(max-height:800px){
}
body:has(#lic-member:not([hidden]),#lic-setup:not([hidden]),.sg:not([hidden])){background:linear-gradient(180deg,#100F13 0%,#09080B 100%) fixed!important;align-content:center!important;place-items:center!important}
main img.logo{display:none!important}
.sil{display:none!important}
.flogo{object-fit:cover}
.sil-logo{display:block!important;width:auto!important;height:150px!important;object-fit:contain!important;margin:14px auto 6px!important}@keyframes flo{0%,100%{transform:translateY(0)}50%{transform:translateY(-5px)}}@media (prefers-reduced-motion:reduce){.sil-logo{animation:none}}
@media(max-width:600px),(max-height:800px){.sil-logo{width:auto!important;height:120px!important;margin:0 auto 4px!important}}
.sg h1{margin:10px 0 6px!important;font:700 24px/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif!important;letter-spacing:0!important;text-transform:none!important;color:#fff2c8!important}
.sg p{margin:0 0 8px!important;font-size:16px!important;line-height:1.45!important;color:#e6e6e6!important}
.sg label{margin:10px 0 5px!important;font-size:16px!important}
.sg input,.sg select,.sg textarea{min-height:46px!important;font-size:16px!important;padding:6px 14px!important;border-radius:12px!important}
.sg .hr{display:flex!important;gap:10px!important;flex-wrap:wrap!important;margin-top:14px!important}
.sg .hr>button,.sg>button,.sg>a.file{flex:1 1 140px;box-sizing:border-box;min-height:48px;padding:8px 14px;border-radius:999px;border:2px solid #f5c518;background:transparent;color:#fff;font:700 17px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;cursor:pointer;text-align:center;text-decoration:none;display:flex;align-items:center;justify-content:center}
.sg .hr>button.pri{border-color:#e2a92c;color:#1a1204;font-weight:800;background:linear-gradient(180deg,#ffe9a0 0%,#f0bf4a 45%,#b9801f 100%)}
.sg .hr>button[hidden],.sg>button[hidden]{display:none!important}
.sg .hr>button{margin:0!important;min-height:48px!important;font-size:17px!important}
.sg .hr>button.pri,.si.sg .pri,.si.sg form>.pri{margin:0!important;min-height:48px!important;font-size:18px!important;color:#1a1204!important;font-weight:800!important;border:2px solid #e2a92c!important;background:linear-gradient(180deg,#ffe9a0 0%,#f0bf4a 45%,#b9801f 100%)!important}
.sg>button,.sg>a.file{flex:none!important;width:100%!important;margin:8px 0 0!important;min-height:46px!important}
.sg>button.lnk{width:auto!important;min-height:0!important;background:none!important;border:0!important}
.sg form>.pri{margin-top:14px!important;min-height:48px!important;font-size:18px!important}
.sg .lk-key{margin-top:8px}.sg .lnk{align-self:center;margin-top:6px!important;color:#f5c518!important;font-size:16px!important}
.si .sr{position:absolute!important;width:1px!important;height:1px!important;margin:-1px!important;padding:0!important;overflow:hidden!important;clip:rect(0 0 0 0)!important;white-space:nowrap!important;border:0!important}
/* the sign-in column: one width for every control, air that grows with the screen (the same design as Hermit) */
main[data-vault-open]{--gap:clamp(12px,1.8dvh,16px);--tall:52px}
main[data-vault-open]:has(#lic-member:not([hidden]),#lic-login:not([hidden])){width:min(360px,calc(100vw - 40px))!important;margin:20px 0}
body main[data-vault-open] img.sil-logo.flogo{height:clamp(76px,13dvh,120px)!important;margin:0 auto clamp(4px,1.2dvh,12px)!important}
main[data-vault-open] #lic-member,main[data-vault-open] #lic-login{width:100%!important;gap:var(--gap)!important}
main[data-vault-open] #lic-member h1.lk-h,main[data-vault-open] #lic-login h1.lk-h{margin:0 0 clamp(4px,1.4dvh,14px)!important;font:700 clamp(24px,3.4dvh,28px)/1.15 system-ui,sans-serif!important;letter-spacing:-.01em!important;text-transform:none!important;color:#F6F4EF!important;-webkit-text-fill-color:#F6F4EF!important}
main[data-vault-open] #lic-member input:not([type=checkbox]),main[data-vault-open] #lic-login input:not([type=checkbox]){height:var(--tall)!important;min-height:var(--tall)!important;border-radius:14px!important;font-size:16px!important;padding:0 52px 0 16px!important}
main[data-vault-open] #lic-member .ic,main[data-vault-open] #lic-login .ic{width:52px!important;height:var(--tall)!important}
main[data-vault-open] #lic-member #mem-go,main[data-vault-open] #lic-member #mem-pk,main[data-vault-open] #lic-member .alt,main[data-vault-open] #lic-login #lg-go{width:100%!important;height:var(--tall)!important;min-height:var(--tall)!important;align-self:stretch!important;padding:0 20px!important;font-size:16px!important}
main[data-vault-open] #lic-member .alt,main[data-vault-open] #lic-member.back #mem-go{box-shadow:inset 0 1px 0 rgba(255,255,255,.09),inset 0 -2px 0 rgba(0,0,0,.35)!important}
main[data-vault-open] #lic-member .mo{margin:0 4px!important;padding:2px 0}main[data-vault-open] #lic-member .keep{font-size:14px!important}main[data-vault-open] #lic-member .keep input{width:18px!important;height:18px!important}
main[data-vault-open] #lic-member .lnk{font-size:14px!important;padding:6px 0!important}
main[data-vault-open] #mem-who{display:inline-flex;align-self:center!important;flex-wrap:wrap;justify-content:center;max-width:100%;box-sizing:border-box;margin:calc(-1 * clamp(4px,1.4dvh,14px)) 0 6px!important;padding:8px 14px!important;gap:10px;border:1px solid rgba(215,210,201,.2);border-radius:999px;font-size:13.5px!important;overflow-wrap:anywhere}
main[data-vault-open] #mem-who .lnk{font-size:13.5px!important;padding:0!important}
main[data-vault-open] #lic-member #mem-back{margin-top:clamp(4px,1.4dvh,14px)!important}
main[data-vault-open] #lic-member.back .lx{order:3}main[data-vault-open] #lic-member.back .mo{order:4}main[data-vault-open] #lic-member.back #mem-go{order:5}
main[data-vault-open] #lic-member.back:has(#mem-pk:not([hidden])) .or{display:flex!important;order:2}
main[data-vault-open] #lic-member.back:not(:has(#mem-pk:not([hidden]))) #mem-go{border:0!important;color:#0c1a07!important;background:linear-gradient(180deg,#C6F58A 0%,#7BDC4A 50%,#4DBB2B 100%)!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.55),inset 0 -2px 0 rgba(0,0,0,.18),0 8px 20px rgba(0,0,0,.45)!important}
main[data-vault-open] #lic-member .mem-links{margin:clamp(8px,2.4dvh,22px) 0 0!important;gap:8px 28px}
@media(min-width:600px) and (min-height:700px){main[data-vault-open]:has(#lic-member:not([hidden]),#lic-login:not([hidden])){width:440px!important;box-sizing:border-box;padding:36px 40px 28px!important;border:1px solid rgba(255,255,255,.08);border-radius:28px;background:rgba(255,255,255,.025);box-shadow:0 24px 60px rgba(0,0,0,.35)}}
@media(max-height:680px){main[data-vault-open]{--gap:9px;--tall:46px}body main[data-vault-open] img.sil-logo.flogo{height:60px!important;margin:0 auto!important}main[data-vault-open] #lic-member h1.lk-h{margin-bottom:4px!important;font-size:22px!important}main[data-vault-open] #mem-who{margin-top:-4px!important;padding:5px 12px!important}main[data-vault-open] #lic-member #mem-back{margin-top:2px!important}main[data-vault-open] #lic-member .mem-links{margin-top:4px!important}main[data-vault-open]:has(#lic-member:not([hidden]),#lic-login:not([hidden])){margin:8px 0}}
@media(min-width:600px) and (min-height:700px) and (max-height:860px){main[data-vault-open]{--tall:48px;--gap:12px}body main[data-vault-open] img.sil-logo.flogo{height:80px!important}main[data-vault-open] #lic-member .mem-links{margin-top:6px!important}}

#lic-forgot .lk-msg{margin:0;min-height:0}
#lic-code[hidden],#lic-member[hidden],#lic-passcode[hidden],#lic-lost[hidden],#lic-forgot[hidden]{display:none!important}
#lic-code p,#lic-member p,#lic-passcode p,#lic-lost p,#lic-forgot p{margin:0;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#e9ece2}
#lic-code h1.lk-h,#lic-member h1.lk-h,#lic-passcode h1.lk-h,#lic-lost h1.lk-h,#lic-forgot h1.lk-h{margin:6px 0 0;font:800 22px/1.25 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#fff2c8;-webkit-text-fill-color:#fff2c8;background:none;filter:none;text-transform:uppercase;letter-spacing:.04em}
#lic-trial .fl,#lic-login .fl,#lic-ask .fl,#lic-code .fl,#lic-member .fl,#lic-passcode .fl,#lic-lost .fl,#lic-forgot .fl{display:block;margin:8px 0 6px;font-size:15px;font-weight:700;color:#d3d8cc}
#lic-code input,#lic-member input,#lic-passcode input,#lic-lost input,#lic-forgot input,#lic-trial input,#lic-login input,#lic-ask input:not([type=checkbox]){width:100%;min-height:46px;padding:8px 12px;border-radius:10px;border:1.5px solid rgba(255,255,255,.35);background:rgba(0,0,0,.28);color:#fff;font:16px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;letter-spacing:0;text-align:left}
#lic-trial input:focus-visible,#lic-login input:focus-visible,#lic-ask input:focus-visible,#lic-code input:focus-visible,#lic-member input:focus-visible,#lic-passcode input:focus-visible,#lic-lost input:focus-visible,#lic-forgot input:focus-visible{outline:2px solid #ffd21f;outline-offset:2px}
.hr{display:flex;flex-wrap:wrap;gap:8px;margin-top:24px}
.hr button{flex:1 1 150px;box-sizing:border-box;width:auto;min-height:46px;margin:0;padding:8px 16px;border-radius:999px;border:1.5px solid rgba(255,255,255,.35);background:transparent;color:#fff;font:700 16px -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;box-shadow:none;cursor:pointer}
.hr button.pri{border-color:#ffd04a;background:linear-gradient(180deg,rgba(255,208,74,.55),rgba(255,208,74,.25))}
.hr button:disabled{opacity:.5;cursor:not-allowed}
</style>''') if lic else ''
    if paused:
        message = f'<p role="alert">{paused}</p>'
    return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Opening your workspace | Felixa Phantom</title>
    <link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
    <link rel="stylesheet" href="/static/welcome.css"><script src="/static/theme.js"></script>
    <link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#f5efe0"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Felixa"><script src="/pwa.js" defer></script>
    <style>body{margin:0;color:#fff;font:17px system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;
    background:#242e22}
    main{box-sizing:border-box;padding:24px;width:min(400px,92vw);text-align:center}.logo{display:block;width:min(260px,70vw);height:auto;margin:0 auto 10px}
    p{line-height:1.5;color:#eef6f0;margin:0 0 14px}[role=alert]{background:rgba(0,0,0,.3);color:#ffe3a0;padding:10px 14px;border-radius:10px;font-size:15px}
    button,.file{box-sizing:border-box;display:block;width:100%;padding:13px;margin:10px 0 0;font:700 17px system-ui,sans-serif;border-radius:12px;cursor:pointer;text-align:center;color:#2a1d03;border:1px solid #9a7008;
    background:linear-gradient(180deg,#fbe9a6 0%,#e8c14e 38%,#b8860b 52%,#e9c65c 78%,#f7e29a 100%);box-shadow:inset 0 1px 0 rgba(255,255,255,.75),0 4px 12px rgba(0,0,0,.35)}
    .file{background:rgba(0,0,0,.25);color:#fff;border-color:rgba(255,255,255,.4);box-shadow:none}.file input{display:none}[hidden]{display:none!important}
    .big{display:flex;align-items:center;gap:14px;text-align:left;text-decoration:none;box-sizing:border-box;width:100%;margin:12px 0 0;padding:16px 18px;border-radius:18px;cursor:pointer;color:#fff;font:700 19px system-ui,sans-serif;background:rgba(0,0,0,.45);border:1px solid rgba(255,255,255,.3);box-shadow:none}
    .big svg{flex:none;width:26px;height:26px}.big small{display:block;margin-top:3px;font:400 15px/1.4 system-ui,sans-serif;color:#d6e6dc}.big.ask{border-color:#ffd04a;background:rgba(40,28,6,.55)}
    select{box-sizing:border-box;width:100%;margin-top:10px;padding:13px;border-radius:12px;border:0;background:#f4f2ec;font:600 17px system-ui,sans-serif;color:#222}
    .pill{display:block;box-sizing:border-box;width:100%;margin:14px 0 0;padding:15px;border-radius:999px;text-align:center;text-decoration:none;cursor:pointer;color:#fff;font:700 18px system-ui,sans-serif;background:rgba(40,28,6,.55);border:1px solid #ffd04a}
    .pill.quiet{background:transparent;border-color:rgba(255,255,255,.25);font-size:16px;font-weight:600;padding:12px}.pill.plain{background:transparent;border-color:rgba(255,255,255,.35)}.steps{text-align:left;font-size:15.5px;line-height:1.5;margin-top:10px;color:#eef6f0}.steps ol{margin:8px 0;padding-left:22px}
    fieldset.opts{border:0;margin:6px 0 0;padding:0;text-align:left}fieldset.opts legend{font:700 16px system-ui,sans-serif;color:#fff2c8;padding:0 0 6px}label.opt{display:flex;gap:10px;align-items:flex-start;padding:8px 0;font:400 15px/1.35 system-ui,sans-serif}label.opt input{width:auto;margin:3px 0 0}label.opt .ot{flex:1}label.opt small{display:block;color:#d6e6dc}label.opt .op{white-space:nowrap;color:#ffd04a;font-size:14px}
    .ask-box{margin:12px 0;padding:12px 14px;border-radius:12px;background:rgba(0,0,0,.35);color:#ffe3a0;text-align:left}
    #vault-msg:empty{display:none}button[disabled]{opacity:.6;cursor:default}
    .lk-h{margin:18px 0 10px;font:800 25px/1.1 'Arial Rounded MT Bold','Trebuchet MS',system-ui,sans-serif;letter-spacing:.12em;text-transform:uppercase;background:linear-gradient(180deg,#fff6b8 0%,#ffd04a 50%,#ffb02e 100%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 2px 2px rgba(0,0,0,.4))}
    .lk-b{font-weight:700;color:#fff;margin-bottom:6px}button.lk-key{display:flex;align-items:center;justify-content:center;gap:12px;margin-top:18px}.lk-key svg{flex:none;width:34px;height:16px}
    button.lnk{width:auto;margin:16px auto 0;padding:6px 4px;background:none;border:0;box-shadow:none;color:#ffe9a0;font:600 15px system-ui,sans-serif;text-decoration:underline;text-underline-offset:3px}
    .lk-msg{min-height:22px;margin:14px 0 0;font-size:15px;color:#ffe3a0}
    input{box-sizing:border-box;width:100%;padding:13px;border-radius:12px;border:0;background:#f4f2ec;font:600 18px system-ui,sans-serif;letter-spacing:2px;text-align:center;color:#222}</style></head>
    <body>""" + (BASE_DIR / 'templates' / '_welcome.html').read_text(encoding='utf-8') + """<main data-vault-open""" + (f' data-licence="1" data-master="{licence.master()}"' if lic else '') + """><img class="sil-logo flogo" src="/static/felixa-logo.webp" alt="Felixa" width="99" height="150"><video class="sil" muted loop playsinline disablepictureinpicture aria-label="Felixa" width="360" height="252"></video><img class="logo" src="/logo-side.png" alt="Felixa Phantom" width="260" height="221">
    <p id="vault-msg">Opening your workspace.</p>""" + message + """
    <div id="vault-choose" hidden>
    <button type="button" id="vault-new">Start a new workspace</button>
    <label class="file">Restore from a backup file<input type="file" id="vault-file" accept=".zip,.phantom"></label></div>""" + code_box + terms_link + """</main>
    <script src="/static/felixa-infinity.js?v=""" + templates.env.globals['asset_v'] + """"></script><script src="/static/felixa-form.js?v=""" + templates.env.globals['asset_v'] + """"></script><script src="/static/vault.js?v=""" + templates.env.globals['asset_v'] + """"></script>""" + (f'<script src="/static/member.js?v={templates.env.globals["asset_v"]}"></script>' if lic else '') + """<script src="/static/welcome-parallel.js" defer></script><script src="/static/welcome.js" defer></script></body></html>""", status_code=200)


@app.get('/vault/open', response_class=HTMLResponse)
def vault_open_get(request: Request, paused: int = 0):
    if not vault.enabled():
        return RedirectResponse('/', status_code=303)
    why = ''
    if paused:
        visit = vault.get(request.cookies.get(vault.COOKIE, ''))
        why = (visit.gate.st.get('message') if visit and visit.gate else '') or 'Access is paused.'
    return vault_page(paused=why)


@app.post('/vault/activate')
async def vault_activate(request: Request):
    """The code from the Felixa team, passed on to the master. The device token that comes back goes to the browser and is not kept here."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    try:
        code = str((await request.json()).get('code', ''))[:40]
    except ValueError:
        code = ''
    if not code.strip():
        return JSONResponse({'error': 'Enter your code.'}, status_code=400)
    status, answer = licence.activate(code)
    if status == 200 and answer.get('token'):
        return JSONResponse({'token': answer['token'], 'status': licence.summary(answer)})
    why = {404: 'This code is not valid or has run out.', 429: 'Too many tries. Try again later.', 0: 'The Felixa team cannot be reached. Try again soon.'}
    return JSONResponse({'error': why.get(status, 'The code could not be used.')}, status_code=400 if status else 503)


def _profile_in(b: dict) -> dict:
    """The form's profile (goals, group size, admins, devices, features) goes on to the master, which keeps only what is valid. Only a small object passes."""
    p = b.get('profile')
    return {'profile': p} if isinstance(p, dict) and len(json.dumps(p)) <= 3000 else {}


@app.post('/vault/signup')
async def vault_signup(request: Request):
    """A new organisation starts its free trial. The master sets it up; the device token that comes back goes to the browser and is not kept here."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    try:
        b = await request.json()
    except ValueError:
        b = {}
    b = b if isinstance(b, dict) else {}
    body = {k: str(b.get(k, '')).strip()[:120] for k in ('org_name', 'contact_name', 'contact_email', 'region', 'workplace')}
    status, answer = licence.signup({**body, 'want_code': True, **_profile_in(b)})
    if status == 201 and (answer.get('code') or answer.get('mailed')):           # the code is mailed to the address; with no mail set up at the master it is shown on the screen
        return JSONResponse({'mailed': bool(answer.get('mailed')), **({'code': str(answer['code'])} if answer.get('code') else {})})
    if status == 201 and answer.get('token'):
        return JSONResponse({'token': answer['token'], 'status': licence.summary(answer)})
    why = {400: 'The Felixa team did not accept these details. Check them.', 403: 'Self set-up is switched off. Ask for access instead.',
           409: 'That e-mail already has an organisation. Choose Back, then "I have a code".', 429: 'Too many tries. Wait a little and try again.',
           0: 'The Felixa team cannot be reached. Try again soon.'}
    return JSONResponse({'error': why.get(status, 'That did not work. Try again.')}, status_code=400 if status else 503)


def _clean_options(v) -> list[str] | None:
    if v in (None, ''):
        return []
    if not isinstance(v, list) or len(v) > 20:
        return None
    out = [x for x in v if isinstance(x, str) and re.fullmatch(r'[a-z]{2,20}', x)]
    return out if len(out) == len(v) and len(set(out)) == len(out) else None


@app.get('/vault/options')
async def vault_options():
    """The choices of the request form, from the master (the page cannot call the master itself)."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    status, answer = licence.options()
    return JSONResponse(answer if status == 200 and isinstance(answer, dict) else {}, status_code=200 if status == 200 else 503)


@app.post('/vault/request')
async def vault_request(request: Request):
    """Someone asks the Felixa team for access. Only the form's fields go on; the master decides."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    b = await json_dict(request)
    body = {k: str(b.get(k, '')).strip()[:300] for k in ('name', 'email', 'org_name', 'note')}
    opts = _clean_options(b.get('options'))
    if opts is None:
        return JSONResponse({'error': 'The Felixa team did not accept these details.'}, status_code=400)
    if opts:
        body['options'] = opts
    body.update(_profile_in(b))
    status, answer = licence.request_access(body)
    if status == 201 and answer.get('request_id'):
        return JSONResponse({'request_id': str(answer['request_id']), 'poll_secret': str(answer.get('poll_secret', ''))})
    why = {400: 'The Felixa team did not accept these details. Check them.', 429: 'Too many requests. Wait a little and try again.',
           0: 'The Felixa team cannot be reached. Try again soon.'}
    return JSONResponse({'error': why.get(status, 'That did not work. Try again.')}, status_code=400 if status else 503)


@app.post('/vault/request/poll')
async def vault_request_poll(request: Request):
    """Has the Felixa team answered the request? Approved carries the code."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    b = await json_dict(request)
    rid, secret = str(b.get('id', '')), str(b.get('secret', ''))
    if not re.fullmatch(r'[A-Za-z0-9-]{4,24}', rid) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', secret):
        return JSONResponse({'status': 'unknown'}, status_code=404)
    status, answer = licence.request_poll(rid, secret)
    if status == 200 and answer.get('status') == 'approved' and answer.get('code'):
        return JSONResponse({'status': 'approved', 'code': str(answer['code'])})
    if status == 200 and answer.get('status') == 'denied':
        return JSONResponse({'status': 'denied'})
    if status == 200:
        return JSONResponse({'status': 'pending'})
    if status == 404:
        return JSONResponse({'status': 'unknown'}, status_code=404)
    return JSONResponse({'status': 'unreachable'}, status_code=503)


async def json_dict(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def master_fail(status: int, answer: dict):
    """The master's own plain words for a refusal (or ours when it said none); 503 when it cannot be reached."""
    if status == 0:
        return JSONResponse({'error': 'The Felixa team cannot be reached. Try again soon.'}, status_code=503)
    return JSONResponse({'error': str(answer.get('error') or 'That did not work. Try again.')[:200], 'code': answer.get('code')}, status_code=status if 400 <= status < 500 else 502)


def member_signed_in(status: int, answer: dict):
    """The passcode step, or the device token for the browser: the same thing the code gives, plus who the person is."""
    if status == 200 and answer.get('step') == 'code' and answer.get('ticket'):
        return JSONResponse({'step': 'code', 'ticket': answer['ticket']})
    if status == 200 and answer.get('token'):
        return JSONResponse({'token': answer['token'], 'status': licence.summary(answer), 'you': answer.get('you')})
    return master_fail(status if status != 200 else 502, answer)


@app.post('/vault/member/signin')
async def vault_member_signin(request: Request):
    """A person signs in with e-mail and password. The master checks them; nothing about people is kept here."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    return member_signed_in(*await run_in_threadpool(licence.member_signin, str(body.get('email', ''))[:200], str(body.get('password', ''))[:200]))


@app.post('/vault/member/forgot')
async def vault_member_forgot(request: Request):
    """Forgot password: the master mails a link; this app only passes the address on."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    status, answer = await run_in_threadpool(licence.member_forgot, str(body.get('email', ''))[:200])
    if status == 200:
        return JSONResponse({'ok': True, 'mail': answer.get('mail', True)})
    return JSONResponse({'error': 'Too many tries. Wait a little and try again.' if status == 429 else 'That did not work. Try again in a minute.'}, status_code=429 if status == 429 else 503)


@app.post('/vault/member/setup')
async def vault_member_setup(request: Request):
    """The first login of a new trial: e-mail (the contact's) and a password, made at the master with this device's token."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    token = request.headers.get('x-phantom-licence', '')
    status, answer = await run_in_threadpool(licence.member_setup, token, str(body.get('password', ''))[:200])
    if status == 200 and answer.get('ok'):
        return JSONResponse({'ok': True})
    msg = str(answer.get('error', '')) if status in (400, 409) else ''
    return JSONResponse({'error': msg or ('Sign in with the code again.' if status == 401 else 'That did not work. Try again in a minute.')}, status_code=status if status in (400, 401, 409) else 503)


@app.post('/vault/member/code')
async def vault_member_code(request: Request):
    """The passcode of the person's authenticator app."""
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    return member_signed_in(*await run_in_threadpool(licence.member_code, str(body.get('ticket', ''))[:600], str(body.get('code', ''))[:20]))


@app.get('/vault/join', response_class=HTMLResponse)
def vault_join_page(request: Request):
    """Where the link of an invitation lands: the person chooses a password and adds the app to their authenticator."""
    if not (licence.enabled() and vault.enabled()):
        return RedirectResponse('/', status_code=303)
    return templates.TemplateResponse(request=request, name='join.html', context={'request': request})


@app.post('/vault/member/invitation')
async def vault_member_invitation(request: Request):
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    status, answer = await run_in_threadpool(licence.invitation, str(body.get('token', ''))[:200])
    if status == 200:
        return JSONResponse({k: answer.get(k) for k in ('email', 'organization', 'min_password', 'passcode')})
    return master_fail(status, answer)


@app.post('/vault/member/accept')
async def vault_member_accept(request: Request):
    if not licence.enabled():
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    body = await json_dict(request)
    status, answer = await run_in_threadpool(licence.accept, str(body.get('token', ''))[:200], str(body.get('password', ''))[:200])
    if status == 200:
        return JSONResponse({k: answer[k] for k in ('ok', 'email', 'organization', 'secret', 'uri') if k in answer})
    return master_fail(status, answer)


@app.post('/vault/open')
async def vault_open_post(request: Request):
    """Starts a visit. The body is the workspace file kept on the device (or empty for a new workspace)."""
    if not vault.enabled():
        return JSONResponse({'error': 'vault_off'}, status_code=404)
    declared = request.headers.get('content-length')
    if declared and declared.isdigit() and int(declared) > vault.max_bytes() + 4096:
        return JSONResponse({'error': 'The workspace file is too large.'}, status_code=413)
    body = b''
    async for chunk in request.stream():
        body += chunk
        if len(body) > vault.max_bytes() + 4096:
            return JSONResponse({'error': 'The workspace file is too large.'}, status_code=413)
    vault.close(request.cookies.get(vault.COOKIE, ''))
    gate = None
    if licence.enabled():
        device = request.headers.get('x-phantom-licence', '')[:200]
        status, answer = licence.status(device) if device else (401, {})
        if status == 0:
            return JSONResponse({'error': 'The Felixa team cannot be reached. Try again soon.'}, status_code=503)
        if status in (401, 403, 404) or (status == 200 and answer.get('product') not in (None, licence.PRODUCT)):
            return JSONResponse({'error': 'code_needed'}, status_code=401)          # the master does not know this device (any more): only now is the saved activation dropped
        if status != 200:                                                           # busy, restarting or limiting: the device keeps its activation and tries again
            return JSONResponse({'error': 'The Felixa team cannot be reached. Try again soon.'}, status_code=503)
        gate = licence.Gate(device, answer, time.monotonic())
        if gate.locked:
            return JSONResponse({'error': 'paused', 'status': licence.summary(answer)}, status_code=402)
        if answer.get('terms'):                                                     # the Felixa agreement is accepted before a workspace opens
            status, terms = licence.terms(device)
            if status != 200:
                return JSONResponse({'error': 'The Felixa team cannot be reached. Try again soon.'}, status_code=503)
            if terms.get('needed'):
                return JSONResponse({'error': 'terms_needed', 'terms': terms}, status_code=409)
    try:
        trial = bool(gate and not body and gate.st.get('state') == 'trial')            # a new workspace of a trial starts with the demo in it, ready to explore
        token = vault.open_session(body or None, gate, demo_data.load if trial else None, demo_data.renew)
    except ValueError as why:
        return JSONResponse({'error': str(why)}, status_code=400)
    response = JSONResponse({'ok': True, 'status': licence.summary(gate.st) if gate else None})
    response.set_cookie(vault.COOKIE, token, max_age=None, secure=True, httponly=True, samesite='strict', path='/')
    return response


@app.get('/vault/terms-text')
async def vault_terms_text(request: Request):
    """The words of the agreement for the Create account screen: the same text the accept screen shows, from the master."""
    device = request.headers.get('x-phantom-licence', '')[:200]
    if not licence.enabled() or not device:
        return JSONResponse({'needed': False})
    status, answer = await run_in_threadpool(licence.terms, device)
    return JSONResponse(answer if status == 200 and isinstance(answer, dict) else {'needed': False})


@app.post('/vault/terms')
async def vault_terms(request: Request):
    """"Accept and Continue" of the Felixa agreement, passed on to the master, which keeps the record and sends the copy."""
    device = request.headers.get('x-phantom-licence', '')[:200]
    if not licence.enabled() or not device:
        return JSONResponse({'error': 'licence_off'}, status_code=404)
    try:
        b = await request.json()
        body = {'boxes': b.get('boxes'), 'email': str(b.get('email') or '')[:200]}
        if b.get('training'):                    # the optional box about training was ticked
            body['training'] = str(b['training'])[:100]
        if b.get('sharing') is True:             # this device said yes before: an empty box does not undo that
            body['sharing'] = True
    except (ValueError, AttributeError):
        return JSONResponse({'error': 'Tick all three boxes to continue.'}, status_code=400)
    status, answer = await run_in_threadpool(licence.accept_terms, device, body)
    if status == 200:
        shared = answer.get('training')          # the optional box was ticked: the sharing token is for this device's browser, and nothing is kept here
        return JSONResponse({'ok': True, **({'training': shared} if isinstance(shared, dict) else {})})
    return JSONResponse({'error': answer.get('error') or 'The Felixa team cannot be reached. Try again soon.'}, status_code=status or 503)


@app.get('/vault/export')
def vault_export(request: Request, download: int = 0):
    """The workspace as a small file for the device to keep. 304 while it has not changed since the device's last copy."""
    visit = vault.get(request.cookies.get(vault.COOKIE, '')) if vault.enabled() else None
    if visit is None:
        return JSONResponse({'error': 'vault_closed'}, status_code=401)
    etag = '"' + visit.rev() + '"'
    if not download and request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers={'ETag': etag, 'Cache-Control': 'no-store'})
    mark = config.WORKSPACE.set(str(visit.folder))
    try:
        data = vault.export_blob(visit)
    finally:
        config.WORKSPACE.reset(mark)
    headers = {'ETag': etag, 'Cache-Control': 'no-store'}
    if download:
        headers['Content-Disposition'] = 'attachment; filename="FelixaPhantom_workspace.zip"'
    return Response(data, media_type='application/zip', headers=headers)


@app.post('/vault/close')
def vault_close(request: Request):
    """Ends the visit and deletes the server's copy at once. The copy on the device stays."""
    vault.close(request.cookies.get(vault.COOKIE, ''))
    response = JSONResponse({'ok': True})
    response.delete_cookie(vault.COOKIE, secure=True, httponly=True, samesite='strict', path='/')
    return response


@app.post('/logout')
def logout(request: Request):
    sign_in.end_session(request.cookies.get(SESSION_COOKIE, ''))
    response = RedirectResponse('/login', status_code=303)
    response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite='strict', path='/')
    return response


# Scripts may only come from this origin's /static files, plus the one inline script of the sign-in page (named by its hash, since
# /static needs a sign-in). Inline styles stay allowed: the report and sign-in pages carry their own <style>.
def script_hash(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


# The Vibe Check charts ship their own small script inline (the hover tooltips); it is allowed by its hash, so nothing else inline can run.
CSP = ("default-src 'self'; media-src 'self' data:; script-src 'self' 'wasm-unsafe-eval' " + script_hash(LOGIN_SCRIPT) + ' ' + script_hash(vibe_check.JS) + "; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")


def csp() -> str:
    """The page rules. With a master set, the browser may also talk to that one address (training sharing goes there from the device)."""
    base = licence.master()
    parts = urlsplit(base) if base else None
    origin = f'{parts.scheme}://{parts.netloc}' if parts and parts.netloc else base          # the master may live under a path (www.example.com/master); the rule names the site
    return CSP.replace("img-src", f"connect-src 'self' {origin}; img-src", 1) if origin else CSP


def harden(response, path, request=None):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Content-Security-Policy'] = csp()
    if request is not None and request.headers.get('x-forwarded-proto', request.url.scheme).split(',')[0].strip().lower() == 'https':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    if not path.startswith(('/static/', '/whisper-models/', '/text-data/')):   # speech model and language files hold nothing private: a device keeps them
        response.headers['Cache-Control'] = 'no-store'
    return response


LOCAL_HOSTS = {'127.0.0.1', 'localhost', '[::1]'}
HOST_HEADER = re.compile(r'(\[[0-9a-f:]+\]|[a-z0-9.-]+)(?::\d{1,5})?')


def unexpected_host(request):
    """True when the Host header names something other than this computer or a name in FELIXA_ALLOWED_HOSTS. Without a password
    that is how DNS rebinding looks: a hostile site whose name now points at 127.0.0.1. The raw header is parsed here because
    libraries read a malformed one differently."""
    match = HOST_HEADER.fullmatch(request.headers.get('host', '').lower())
    listed = {h.strip().lower() for h in os.getenv('FELIXA_ALLOWED_HOSTS', '').split(',') if h.strip()}
    allowed = LOCAL_HOSTS | {h for h in listed if not h.startswith('*.')}
    suffixes = tuple(h[1:] for h in listed if h.startswith('*.'))             # '*.trycloudflare.com' lets a whole family of names in, for a tunnel whose name changes
    return not match or (match.group(1) not in allowed and not (suffixes and match.group(1).endswith(suffixes)))


def cross_site(request):
    """True for a write that a page on another site started. A browser says so in Sec-Fetch-Site and Origin. An Origin of
    'null' (sandboxed frames, https-to-http form posts) matches no host, so it is refused too. Scripts such as curl send
    neither header and pass."""
    if request.method in ('GET', 'HEAD', 'OPTIONS'):
        return False
    if request.headers.get('sec-fetch-site', 'same-origin') not in ('same-origin', 'none'):
        return True
    host = request.headers.get('host', '').lower()
    origin = request.headers.get('origin', '').lower()
    return bool(origin) and origin not in ('http://' + host, 'https://' + host)


# ---- request size ------------------------------------------------------------------------
UPLOAD_PATH = re.compile(r'/analysis/\d+/(?:upload|raw-csv|add-voice)')
PASTE_PATH = re.compile(r'/analysis/\d+/add-text')
RECORDING_PATH = re.compile(r'/analysis/\d+/recordings')


def body_limit(path):
    """The most bytes the body of a request to this path may hold: MAX_UPLOAD_FILES files of the full size and the form fields that go
    with them on the routes that take files, one field as large as a file (what read_paste accepts) on the paste route, a small form
    on every other. A path that matches neither pattern (a trailing slash, say) gets the smallest limit, so a mistake here refuses
    too much, never too little. Read when called, like the settings it is made of, so a test can patch them."""
    if UPLOAD_PATH.fullmatch(path):
        return config.MAX_UPLOAD_BYTES * config.MAX_UPLOAD_FILES + config.MAX_FORM_BYTES
    if PASTE_PATH.fullmatch(path):
        return config.MAX_UPLOAD_BYTES + config.MAX_FORM_BYTES
    if RECORDING_PATH.fullmatch(path):
        return recordings.MAX_AUDIO_BYTES + config.MAX_FORM_BYTES
    return config.MAX_FORM_BYTES


class BodyTooLarge(MultiPartException):
    """Raised into the app when a body of undeclared length passes its limit while the app is reading it. A MultiPartException because the
    Starlette that requirements.txt pins closes the files it has spooled only on an error of that kind: any other leaves a half-received
    file open, and unlinked on disk, until the next garbage collection."""


async def refuse_body(scope, receive, send, close=False):
    """Sends the 413 for BodyLimit. The connection is closed after it only when a body was cut off in mid-stream, to stop the sender: a
    browser that declared too large a body is let finish sending it (the server reads and drops what is left), because a connection
    closed under a sender can reset before the sender has read the answer."""
    text = (f'That request is too large. A file may be up to {config.MAX_UPLOAD_BYTES // 1_000_000} MB and one upload '
            f'{config.MAX_UPLOAD_BYTES * config.MAX_UPLOAD_FILES // 1_000_000} MB in all; save a long paste as a .txt file and import it.')
    await HTMLResponse(text, status_code=413, headers={'Connection': 'close'} if close else None)(scope, receive, send)


class BodyLimit:
    """Answers a request whose body is too large with a 413 before anything reads it. Starlette parses a form before the route runs and
    spools every file in it to disk, so the 15 MB check in ingest_files came after a 400 MB upload had been received in full. /login,
    which anyone can reach, parses a form as well, and the Starlette that requirements.txt pins buffers an urlencoded field in memory
    without a limit. A body with a declared length over its limit is refused unread. A body with none (chunked, so not a browser's) is
    counted as the app reads it and cut off at the limit; FastAPI turns that failed read into a 400 of its own, so whatever the app
    answers after the cut is dropped and the 413 is sent in its place.
    It is added before the sign-in middleware, which makes it the innermost, and must stay inside it. That middleware answers a visitor
    without reading the body and lets /login, which is open to everyone, through to be covered here. It is also a BaseHTTPMiddleware,
    which wraps an error raised from the receive() beneath it in an ExceptionGroup: with BodyLimit outside it, the form parser would get
    that group in place of the error, and the pinned Starlette would not close the files it had spooled. It adds the security headers to
    the 413 as well."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        limit = body_limit(scope['path'])
        declared = Request(scope).headers.get('content-length', '')
        if declared.isdecimal() and int(declared) > limit:
            return await refuse_body(scope, receive, send)
        seen, cut = 0, False

        async def counted():
            nonlocal seen, cut
            message = await receive()
            seen += len(message.get('body', b''))
            if seen > limit:
                cut = True
                raise BodyTooLarge('The request body is too large.')
            return message

        async def unless_cut(message):
            if not cut:
                await send(message)

        try:
            await self.app(scope, counted, unless_cut)
        except Exception:                                   # BodyTooLarge, or what a layer of the app made of it
            if not cut:
                raise
        if cut:
            await refuse_body(scope, receive, send, close=True)


app.add_middleware(BodyLimit)


PUBLIC_ICONS = {'/favicon.ico': 'favicon.ico', '/favicon.svg': 'favicon.svg', '/apple-touch-icon.png': 'apple-touch-icon.png', '/logo.png': 'logo_wide.png', '/logo-side.png': 'logo_side.png', '/logo-video-poster.webp': 'felixa-logo-poster.webp', '/logo-anim.webp': 'felixa-logo-anim.webp',
                '/icon-192.png': 'icon-192.png', '/icon-512.png': 'icon-512.png', '/manifest.webmanifest': 'manifest.webmanifest',
                '/icon-maskable-192.png': 'icon-maskable-192.png', '/icon-maskable-512.png': 'icon-maskable-512.png', '/sw.js': 'sw.js', '/pwa.js': 'pwa.js'}


VAULT_OPEN = ('/vault/', '/health', '/static/', '/login', '/logout')          # what works with no workspace open


@app.middleware('http')
async def device_vault(request: Request, call_next):
    """With FELIXA_VAULT=1 every request works on the visit's own workspace folder; without one, a page sends the person to open theirs."""
    if not vault.enabled():
        return await call_next(request)
    path = request.url.path
    if path in PUBLIC_ICONS or path.startswith(VAULT_OPEN):
        return await call_next(request)
    visit = vault.get(request.cookies.get(vault.COOKIE, ''))
    if visit is None:
        if request.method == 'GET' and 'text/html' in request.headers.get('accept', 'text/html'):
            return RedirectResponse('/vault/open?next=' + quote(path if path.startswith('/') and not path.startswith('//') else '/', safe='/') + ('&trial=1' if request.query_params.get('trial') == '1' else '') + ('&start=1' if request.query_params.get('start') == '1' else ''), status_code=303)
        return JSONResponse({'error': 'vault_closed'}, status_code=401)
    gate = visit.gate
    if gate is not None:
        if not await run_in_threadpool(gate.refresh, time.monotonic()):          # the master no longer knows this device
            vault.close(request.cookies.get(vault.COOKIE, ''))
            return RedirectResponse('/vault/open', status_code=303) if request.method == 'GET' else JSONResponse({'error': 'vault_closed'}, status_code=401)
        if gate.locked:
            if request.method == 'GET' and 'text/html' in request.headers.get('accept', 'text/html'):
                return RedirectResponse('/vault/open?paused=1', status_code=303)
            return JSONResponse({'error': 'paused', 'message': gate.st.get('message')}, status_code=402)
        need = licence_feature(request.method, path)
        if need and not gate.allows(need):
            return HTMLResponse('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Not included</title>'
                                '<body style="font:17px system-ui;max-width:420px;margin:12vh auto;padding:0 20px"><h2>Not included in your plan</h2>'
                                '<p>This part of Felixa Phantom is not switched on for your organisation. Ask the Felixa team to add it.</p><p><a href="/">Back</a></p></body>', status_code=403)
    mark, gmark = config.WORKSPACE.set(str(visit.folder)), CURRENT_GATE.set(gate)
    try:
        return await call_next(request)
    finally:
        CURRENT_GATE.reset(gmark)
        config.WORKSPACE.reset(mark)


CURRENT_GATE = contextvars.ContextVar('phantom_gate', default=None)


def contrib_master() -> str:
    """The master address for training sharing, or '' when it is off for this visit (no master, or the option is not switched on in the organisation's setup)."""
    gate = CURRENT_GATE.get()
    return licence.master() if licence.enabled() and gate is not None and gate.allows('teach') and gate.st.get('state') in ('trial', 'active') else ''


def members_on() -> bool:
    """Settings shows the people of the organisation when this visit has a licence."""
    return CURRENT_GATE.get() is not None


LICENCE_FEATURES = ((re.compile(r'^/analysis/[^/]+/(run-ai|run-vibe)$'), 'analysis'), (re.compile(r'^/new$'), 'analysis'),
                    (re.compile(r'^/analysis/[^/]+/(add-link|add-voice|add-transcript|add-text|upload|raw-csv|recordings|recordings/[0-9]+/include)$'), 'upload'),
                    (re.compile(r'^/analysis/[^/]+/track/escalation'), 'heated'), (re.compile(r'^/analysis/[^/]+/track/empathy'), 'empathy'),
                    (re.compile(r'^/analysis/[^/]+/vibe$'), 'vibe'), (re.compile(r'^/analysis/[^/]+/sentiment$'), 'sentiment'), (re.compile(r'^/analysis/[^/]+/alerts$'), 'badges'),
                    (re.compile(r'^/analysis/[^/]+/track/'), 'tracks'), (re.compile(r'^/analysis/[^/]+/(safety|radar)'), 'highrisk'),
                    (re.compile(r'^/analysis/[^/]+/(report\.pdf|flagged\.csv)$'), 'pdf'),
                    (re.compile(r'^/analysis/[^/]+/share\.json$'), 'teach'))


def licence_view():
    """This visit's licence as Settings shows it (plain status only), or None when the app runs without one."""
    gate = CURRENT_GATE.get()
    if gate is None:
        return None
    st = licence.summary(gate.st)
    until = st.get('paid_until') or st.get('trial_ends')
    st['until'] = time.strftime('%Y-%m-%d', time.gmtime(until)) if isinstance(until, (int, float)) else ''
    return st


def licence_feature(method: str, path: str):
    """The option of the master's setup a request needs, or None."""
    for pattern, key in LICENCE_FEATURES:
        if pattern.match(path):
            return key
    return None


@app.middleware('http')
async def protect_online_workspace(request: Request, call_next):
    path = request.url.path
    if path == '/health':
        return harden(await call_next(request), path, request)
    if path in PUBLIC_ICONS:                                            # the tab icon and the logo must load on the sign-in page too
        return harden(FileResponse(BASE_DIR / 'static' / PUBLIC_ICONS[path], media_type='application/manifest+json' if path.endswith('.webmanifest') else None, headers={'Cache-Control': 'no-cache' if path in ('/sw.js', '/pwa.js') else 'public, max-age=86400'}), '/static/', request)
    if cross_site(request):
        return harden(HTMLResponse('Invalid request origin.', status_code=403), path, request)
    password = os.getenv('FELIXA_PASSWORD', '')
    if not password and licence.enabled() and vault.enabled():           # access is the master's code and the visit's own workspace: no shared password
        if unexpected_host(request):
            return harden(HTMLResponse('Unexpected host name. List it in FELIXA_ALLOWED_HOSTS.', status_code=400), path, request)
        return harden(await call_next(request), path, request)
    if not password:
        if os.getenv('FELIXA_REQUIRE_AUTH') == '1':
            return harden(HTMLResponse('Set FELIXA_PASSWORD before opening this workspace.', status_code=503), path, request)
        if unexpected_host(request):
            return harden(HTMLResponse('Unexpected host name. Without a password this workspace answers only to localhost names. '
                                       'To open it under another name, list that name in FELIXA_ALLOWED_HOSTS.', status_code=400), path, request)
        return harden(await call_next(request), path, request)
    valid = sign_in.valid_session(request.cookies.get(SESSION_COOKIE, ''))
    given = None if valid else basic_credentials(request)
    if given:
        try:
            valid = sign_in.attempt(client_of(request), *given)
        except Throttled as slow:
            return harden(login_page(wait=slow.wait), path, request)
    if not valid and path != '/login':
        return harden(RedirectResponse('/login', status_code=303), path, request)
    return harden(await call_next(request), path, request)


# ---- templates and helpers -----------------------------------------------------------
app.mount('/static', StaticFiles(directory=BASE_DIR / 'static'), name='static')
from vibe_check.common import long_date as _long_date  # noqa: E402
templates = Jinja2Templates(directory=str(BASE_DIR / 'templates'))
templates.env.filters['long'] = lambda d: _long_date(d.isoformat())
templates.env.filters['shown_goal'] = workplace.shown_goal
templates.env.globals.update(
    env_view=lambda aid: envsetup.view(store.get_analysis(aid)), communities=communities, pf_tile=communities.tile, lu=communities.lucide, spark=organization.spark_points, tone=organization.tone,
    terms_url=licence.terms_url, org_name=store.org_name, org_look=organization.organization, look_icons=store.ICONS, look_colors=store.COLORS, shown=store.shown_color, vault_on=vault.enabled, password_on=lambda: bool(os.getenv('FELIXA_PASSWORD')), contrib_master=contrib_master, members_on=members_on, licence_view=licence_view, demo_loaded=demo_data.loaded, product=config.PRODUCT, product_long=config.PRODUCT_LONG, version=config.VERSION, with_problems=pipeline.WITH_PROBLEMS,
    unit_limit=config.max_units, max_file_mb=config.MAX_UPLOAD_BYTES // 1_000_000, max_upload_mb=config.MAX_UPLOAD_BYTES * config.MAX_UPLOAD_FILES // 1_000_000,
    asset_v=hashlib.sha1(b''.join((BASE_DIR / 'static' / f).read_bytes() for f in ('style.css', 'app.js', 'actions.js', 'actions.css', 'felixa-form.js', 'welcome.css', 'welcome.js', 'welcome-parallel.js', 'guide.js', 'guide.css', 'vault.js', 'member.js', 'voice-browser.js', 'radar.js', 'device-read.js', 'chatdb.js', 'flatten.js', 'recorder.js', 'whisper/worker.js', 'whisper/speakers.js', 'whisper/live.js', 'whisper/alert.js', 'report.js', 'report-page.js', 'who.js'))).hexdigest()[:8])

if vault.enabled():                      # the device vault: nothing is kept on the server, every visit gets a private workspace (see vault.py)
    vault.wipe_all()

    def _sweep_vault():
        while True:
            time.sleep(60)
            with contextlib.suppress(Exception):
                vault.sweep()
    threading.Thread(target=_sweep_vault, daemon=True).start()
    atexit.register(vault.wipe_all)            # a stopped server leaves no workspace behind
else:
    store.init_db()
    store.interrupt_stale_jobs()
    config.sweep_uploads()


def redirect(url, msg=None):
    response = RedirectResponse(url, status_code=303)
    if msg:     # a one-shot flash cookie, not a URL parameter: nobody can link to a message and a reload does not repeat it
        response.set_cookie('flash', quote(msg), max_age=60, httponly=True, samesite='lax')
    return response


def check_steps_rail(a):
    """The side bar of a workplace page: New analytics and its steps, always open. The first step asks before it replaces the messages already loaded."""
    aid = a['id']
    first = f'/analysis/{aid}/check/1' if not store.count_units(aid) else f'/analysis/{aid}/workspace#new'
    steps = [{'num': n, 'label': label, 'href': first if n == 1 else f'/analysis/{aid}/check/{n}', 'state': 'todo'} for n, label in workplace.CHECK_STEPS]
    return {'steps': steps, 'foot': None, 'setup': False}


def current_workplace(row, names):
    """The workplace the side bar and the top bar are about: the one on the page, else the most recently touched. None before the first one exists."""
    if row is not None and row['status'] != 'draft' and row['id'] in {w['id'] for w in names}:
        wid = row['id']
    elif names:
        wid = names[0]['id']
    else:
        return None
    a = store.get_analysis(wid)
    name = next(w['name'] for w in names if w['id'] == wid)
    return {'id': wid, 'name': name, 'units': store.count_units(wid), 'has_results': report.has_results(analysis.metrics_for(wid), store.latest_vibe(wid)),
            'initial': ((a['user_name'] or name or 'F').strip()[:1] or 'F').upper()}


def render(request, name, **context):
    flash = request.cookies.get('flash')
    row = context.get('a')
    if 'rail' not in context:
        context['rail'] = check_steps_rail(row) if row is not None and row['status'] != 'draft' else {'steps': [], 'foot': None, 'setup': False}
    names = store.workplace_names()
    response = templates.TemplateResponse(request=request, name=name, context={'request': request, 'msg': unquote(flash) if flash else None,
                                                                              'top_workplaces': names, 'safety_on': safety_module.AVAILABLE, 'cur': current_workplace(row if row is not None else context.get('focus'), names), 'update_ready': updater.cached_newer(), **context})
    if flash:
        response.delete_cookie('flash')
    return response


class PageError(Exception):
    def __init__(self, status, heading, message, back=None):
        self.status, self.heading, self.message, self.back = status, heading, message, back


def not_found():
    raise PageError(404, 'Analysis not found', 'This analysis does not exist. It may have been removed, or the link may be mistyped.')


def error_response(request, status, heading, message, back=None):
    accept = request.headers.get('accept', '')
    if 'application/json' in accept and 'text/html' not in accept:
        return JSONResponse({'detail': message}, status_code=status)
    focus = None                                                           # an error page keeps the side menu of the workplace it was about, so the menu never changes under the person
    m = re.match(r'/analysis/(\d+)(?:/|$)', request.url.path)
    if m and int(m.group(1)) < 2 ** 63:
        try:
            focus = store.get_analysis(int(m.group(1)))
        except Exception:
            focus = None
    try:
        names = store.workplace_names()
    except Exception:       # a visit with no workspace yet (the hosted vault) has no tables: the error page still opens, with an empty menu
        names = []
    return templates.TemplateResponse(request=request, name='error.html', status_code=status, context={
        'request': request, 'status': status, 'heading': heading, 'message': message, 'back': back,
        'top_workplaces': names, 'safety_on': safety_module.AVAILABLE, 'cur': current_workplace(focus, names), 'update_ready': updater.cached_newer(), 'rail': {'steps': [], 'foot': None, 'setup': False}})


@app.exception_handler(PageError)
def page_error_handler(request, exc):
    return error_response(request, exc.status, exc.heading, exc.message, exc.back)


@app.exception_handler(StarletteHTTPException)
def http_error_handler(request, exc):
    if exc.status_code == 404:
        return error_response(request, 404, 'Page not found', 'There is nothing at this address.')
    if exc.status_code == 405:
        return error_response(request, 405, 'Not available this way', 'This address cannot be opened like that.')
    return error_response(request, exc.status_code, 'Something went wrong', str(exc.detail))


@app.exception_handler(RequestValidationError)
def validation_error_handler(request, exc):
    if any(e.get('loc', ('',))[0] == 'path' for e in exc.errors()):
        return error_response(request, 404, 'Page not found', 'That address is not valid.')
    return error_response(request, 422, 'We could not read that request', 'Some of the information sent was missing or not valid.')


AnalysisId = Annotated[int, PathParam(ge=1, le=2 ** 63 - 1)]                       # SQLite integers are 64-bit; a larger id cannot exist, so it is a 404


def report_context(aid, what):
    ctx = report.build(aid)
    if not ctx:
        not_found()
    if not ctx['has_results']:
        raise PageError(404, 'No results yet', f'Run a check on the environment page to create this {what}.',
                        back=(f'/analysis/{aid}/workspace', 'Open the workspace'))
    return ctx


def run_extras(aid, a=None) -> dict:
    """What the result pages and exports add: the "breaks policy" matches (none when the plan has no High Risk) and the settings the last check used."""
    a = a or store.get_analysis(aid)
    gate = licence_gate()
    record = store.run_record(a)
    allowed = gate is None or gate.allows('highrisk')                        # a check that kept no matches (an older one) is not matched on these pages: Policies does it
    kept = allowed and record is not None and 'found' in record
    return {'marks': envsetup.marks(aid) if kept else None, 'used': runsettings.used(a), 'unmatched': allowed and not kept}


# ---- creating a workplace ----------------------------------------------------------------
ENV_NAMES = [name for name, _ in workplace.ENVIRONMENTS]
SETUP_LAST = len(workplace.SETUP_STEPS)


def setup_rows(a):
    """What the right-hand panel shows while a workplace is being set up: (icon, label, value) for each answer so far."""
    goals = [g for g in json.loads(a['goals_json'] or '[]') if g] + ([a['goal_text']] if a['goal_text'] else [])
    you = ', '.join(x for x in (a['user_name'], a['user_role']) if x)
    members = f'{int(a["members"]):,}' if str(a['members'] or '').isdigit() else str(a['members'] or '')
    return [('users', 'Kind', a['subject_type']), ('target', 'Environment', a['person_name']), ('users', 'Members', members), ('clock', 'Time zone', a['time_zone']),
            ('gauge', 'Area', a['person_role']), ('chat', 'Chat', a['channel']), *([('users', 'Age', next(x[1] for x in workplace.AGES if x[0] == a['age_group']))] if a['age_group'] else []), ('person', 'You', you), ('check', 'Goals', '; '.join(goals))]


def setup_context(a, step):
    env, env_other = workplace.split_choice(a['subject_type'], ENV_NAMES)
    area, area_other = workplace.split_choice(a['person_role'], workplace.AREAS)
    channels_on, channel_other = workplace.split_channels(a['channel'])
    channels_on = channels_on + ([workplace.OTHER] if channel_other else [])
    role, role_other = workplace.split_choice(a['user_role'], workplace.USER_ROLES)
    goals = [g for g in json.loads(a['goals_json'] or '[]') if g]
    return {'a': a, 'step': step, 'steps': workplace.SETUP_STEPS, 'last': SETUP_LAST, 'environments': workplace.ENVIRONMENTS,
            'areas': workplace.AREAS, 'channels': workplace.CHANNELS, 'discord_url': workplace.DISCORD_BOT_URL, 'roles': workplace.USER_ROLES, 'goal_options': workplace.GOAL_OPTIONS, 'ages': workplace.AGES,
            'env': env, 'env_other': env_other, 'area': area, 'area_other': area_other, 'channels_on': channels_on, 'channel_other': channel_other,
            'role': role, 'role_other': role_other, 'goals': goals, 'goal_other': a['goal_text'] or '', 'time_zones': workplace.time_zones(),
            'members_text': a['members'] or '',
            'summary_title': 'Your environment', 'summary_rows': setup_rows(a),
            'rail': wizard_rail(a['id'], workplace.SETUP_STEPS, f'/analysis/{a["id"]}/step', step,
                                foot={'icon': 'eye', 'label': 'Environment', 'href': f'/analysis/{a["id"]}/workspace'} if a['status'] != 'draft' else None)}


CHIP_WORDS = {'none': 'Low', 'small': 'Low', 'clear': 'Moderate', 'steep': 'High', 'early': 'Early', 'Rare': 'Low', 'Some': 'Moderate', 'Often': 'High'}


def sparkline(values, width=170, height=56):
    """A small line with a soft fill under it, as inline SVG points: (line points, area path). Empty when there is nothing to draw."""
    vals = [float(v) for v in values]
    if len(vals) < 2:
        return '', ''
    top = max(max(vals), 10.0)
    pts = [(2 + (width - 4) * i / (len(vals) - 1), height - 4 - (height - 10) * v / top) for i, v in enumerate(vals)]
    line = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
    area = f'M{pts[0][0]:.1f},{height} L' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in pts) + f' L{pts[-1][0]:.1f},{height} Z'
    return line, area


def home_view(aid):
    """What the Home page shows for one workplace: the Vibe Check, the health score, the sentiment, the four modules, and how many things want a look. None until it has results."""
    ctx = report.build(aid)
    if not ctx:
        return None
    if not ctx['has_results']:                    # the same cards, empty, until the first analysis has run
        return {'ctx': {'answers': [], 'families': None}, 'kpi': {}, 'vibe': None, 'health': None, 'sentiment': None, 'alerts': 0, 'badges': 0, 'flagged': 0, 'read': 0, 'sources': 0,
                'model': '', 'empty': True, 'modules': [{'key': k, 'name': n, 'value': None, 'chip': '', 'tone': 'none', 'line': '', 'area': ''}
                                                         for k, n in (('escalation', 'Heated language'), ('empathy', 'Empathy'), ('passive', 'Passive-aggressive'))]}
    ms, vibe = ctx.get('measures'), ctx['vibe'] if ctx['vibe'] and ctx['vibe'].get('status') == 'ok' else None
    kp = {}
    if ctx.get('measures'):
        kp = {k['key']: k for k in actview.build(ctx, 'previous')['kpis']}
    view = {'ctx': ctx, 'kpi': kp, 'vibe': None, 'health': None, 'sentiment': None, 'modules': [], 'alerts': 0, 'badges': 0, 'flagged': 0, 'read': 0, 'sources': 0, 'model': ctx['a']['model_used'] or ''}
    view['safety'] = safety_module.summary(aid) if (safety_module.AVAILABLE and store.count_units(aid)) else None
    if vibe:
        pct = (vibe.get('sentiment') or {}).get('pct') or {}
        view['flagged'], view['read'], view['sources'] = len(vibe.get('flagged') or []), vibe.get('analyzed_n') or 0, len(vibe.get('sources') or [])
        view['vibe'] = {'percent': round(vibe['score'] * 10), 'label': vibe.get('label', ''), 'score': vibe['score']}
        view['sentiment'] = {'friendly': pct.get('friendly', 0), 'neutral': pct.get('neutral', 0), 'unfriendly': pct.get('unfriendly', 0)}
    if ms:
        h = ms['health']
        view['health'] = {'score': round(h['score']), 'status': h['status'], 'tone': h['tone']}
        o = ms['m']['overall']
        n = o['n'] or 1
        for card in ms['cards']:
            if card['key'] == 'conflict':                              # Conflict is not shown in this app
                continue
            rate_pct = round(100.0 * o[card['kind']] / n)
            line, area = sparkline(card['series'])
            view['modules'].append({'key': card['key'], 'name': card['name'], 'value': rate_pct, 'chip': CHIP_WORDS.get(card.get('word') or card['level'], card['level']), 'tone': card['tone'],
                                    'line': line, 'area': area})
        view['alerts'] = sum(1 for x in ms['alerts'] if x['level'] != 'good')
        view['badges'] = ms['badges_earned']
    return view


@app.get('/ask', response_class=HTMLResponse)
def ask_page(request: Request):
    """Ask Felixa opens on the current workplace; with none, it says where to start."""
    names = store.workplace_names()
    cur = current_workplace(None, names)
    if cur:
        return redirect(f'/analysis/{cur["id"]}/ask')
    return render(request, 'ask.html', a=None, aid=0, suggestions=ask.SUGGESTIONS, ready=False)


@app.get('/analysis/{aid}/ask', response_class=HTMLResponse)
def ask_workplace(request: Request, aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a or a['status'] == 'draft':
        return not_found()
    return render(request, 'ask.html', a=a, aid=aid, suggestions=ask.SUGGESTIONS, ready=ask.facts(aid) is not None)


@app.post('/analysis/{aid}/ask')
async def ask_answer(request: Request, aid: AnalysisId):
    """One question in, one answer out. Nothing is kept: the page holds the conversation and sends the last few turns back with each question."""
    a = store.get_analysis(aid)
    if not a or a['status'] == 'draft':
        return JSONResponse({'error': 'not_found'}, status_code=404)
    try:
        body = await request.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    question = body.get('question')
    if not isinstance(question, str) or not question.strip():
        return JSONResponse({'error': 'Type a question first.'}, status_code=400)
    history = body.get('history') if isinstance(body.get('history'), list) else []
    gate = licence_gate()
    with cloud.metered() as used:
        result = await run_in_threadpool(ask.answer, aid, question, history, gate.st.get('engine') if gate is not None else None)      # the master assigns the engine
    if gate is not None and used and result['by'] == 'engine':
        licence.report_usage(gate.token, used)
    return JSONResponse({'text': result['text'], 'pages': result['pages'], 'by': result['by']}, headers={'Cache-Control': 'no-store'})


@app.get('/', response_class=HTMLResponse)
def index(request: Request, w: int = 0):
    names = store.workplace_names()
    if not w and names:                                # Home is the organization: its communities, its score and the comparisons
        return organization_response(request)
    focus = store.get_analysis(w) if w else None
    cur = current_workplace(focus, names)
    home = home_view(cur['id']) if cur else None
    return render(request, 'index.html', home=home, focus=focus, alert_count=home['alerts'] if home else 0, scope=store.scope(cur['id']) if cur else None)


def organization_response(request):
    items = organization.cards()
    score, change = organization.organization_score(items)
    used = (licence_view() or {}).get('used')                  # the analyses the licence counted; without a licence nothing is counted, so there is no Usage tab
    tab = 'usage' if used and request.query_params.get('tab') == 'usage' else 'overview'
    return render(request, 'organization.html', tab=tab, org=organization.organization(), cards=items, score=score, change=change, total_messages=sum(c['messages'] for c in items),
                  total_folders=sum(c['folders'] for c in items), min_history=organization.MIN_HISTORY)


# Menu entries that are announced but not built. Each opens a page that says so, so no link pretends to work.
SOON = {'predictive': ('Forecast', 'Where an environment\u2019s conversation is heading.'),
        'live': ('Live', 'Felixa Phantom will read new messages as they arrive.'),
        'live-connect': ('Connect', 'Link a chat that is happening now, so new messages arrive by themselves.'),}


@app.get('/analysis/{aid}/radar', response_class=HTMLResponse)
def radar_page(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    return render(request, 'radar.html', aid=aid, data=radar.build(aid), a=store.get_analysis(aid), rail={'steps': [], 'foot': None, 'setup': False})


@app.get('/decipher', response_class=HTMLResponse)
def decipher_page(request: Request):
    return render(request, 'decipher.html', rail={'steps': [], 'foot': None, 'setup': False})


@app.get('/soon/{what}', response_class=HTMLResponse)
def soon_page(request: Request, what: str):
    if what not in SOON:
        raise StarletteHTTPException(404)
    kept = []
    if what == 'live':                # the recordings made in the app are listed here too, newest first
        for w in store.workplace_names(limit=500):
            for r in recordings.listing(w['id']):
                kept.append({'aid': w['id'], 'community': w['name'], 'id': r['id'], 'name': r['name'], 'created': r['created_at'],
                             'length': f"{int(r['seconds'] or 0) // 60}:{int(r['seconds'] or 0) % 60:02d}", 'included': recordings.in_analysis(w['id'], r['name']), 'lines': bool(r['lines'])})
        kept.sort(key=lambda r: r['created'], reverse=True)
    return render(request, 'soon.html', title=SOON[what][0], about=SOON[what][1], kept=kept, rail={'steps': [], 'foot': None, 'setup': False})


@app.get('/organization', response_class=HTMLResponse)
def organization_page(request: Request):
    return organization_response(request)


@app.post('/organization/edit')
async def organization_edit(request: Request):
    """The organization's name, icon and colour, changed on their own."""
    form = await request.form()
    logo = None if form.get('logo') is None else str(form.get('logo'))
    organization.set_organization(form.get('org_name', ''), str(form.get('icon', '')), str(form.get('color', '')), logo)
    return redirect('/organization', 'Name, icon and colour saved.')


# ---- the nine steps of setting an environment up, as in Hermit ---------------------------
SETUP9 = list(enumerate(envsetup.STEPS, 1))


def setup_engine(a):
    """The engine an AI step of the setup would ask: the one a check of this environment starts on. Returns (engine, label, provider or '', what stops it)."""
    engine = forced_engine({**dict(a), 'engine': None})
    gate = licence_gate()
    why = ''
    if rules.is_rules(engine):
        why = engine_words('Word rules has no AI. Choose an AI engine in Settings.')
    elif gate is not None and not (gate.allows('analysis') and licence.engine_allowed(gate.st.get('engine'), engine)):
        why = 'Your plan does not include AI help for this.'
    elif cloud.is_cloud(engine) and not cloud.available(engine):
        why = engine_words(f'{cloud.provider(engine)} is not set up here. Choose another engine in Settings.')
    return engine, engine_label(engine), cloud.provider(engine) if cloud.is_cloud(engine) else '', why


def setup_ask(a, instructions, text, consented):
    """Asks the engine of this environment, under the same consent as a check: nothing goes to another company without the ticked box.
    Returns (answer, what is wrong). A paid read is reported for the bill like any other."""
    engine, _label, provider, why = setup_engine(a)
    if why:
        return '', why
    if provider and not consented:
        return '', 'Tick the box to confirm that this text may be sent to an outside AI service.'
    call = pipeline.engine_call({'engine': engine, 'cloud_ok': int(consented)})
    gate = licence_gate()
    try:
        with cloud.metered() as used:
            answer, _model = call(instructions, text)
    except RuntimeError as e:
        log.warning('setup AI step failed: %s', e)
        return '', 'The AI did not answer. Please try again.'
    if gate is not None and used:
        licence.report_usage(gate.token, used)
    return answer, ''


def setup_page_context(a, n):
    s = envsetup.setup(a)
    env, env_other = workplace.split_choice(a['subject_type'], ENV_NAMES)
    area, area_other = workplace.split_choice(a['person_role'], workplace.AREAS)
    channels_on, channel_other = workplace.split_channels(a['channel'])
    role, role_other = workplace.split_choice(a['user_role'], workplace.USER_ROLES)
    age = 'other' if a['age_group'] == 'unk' and s.get('age_other') else a['age_group'] or ''
    v = envsetup.view(a)
    mine = envsetup.policies(a)['items']
    goals = [g for g in json.loads(a['goals_json'] or '[]') if g]
    ages = {k: l for k, l, _n, _w in workplace.AGES}
    on = len([p for p in mine if p['enabled']])
    review = [('Name', a['person_name'] or '', 1), ('Kind', ' · '.join(x for x in (a['subject_type'], a['person_role'], f'{a["members"]} members' if a['members'] else '') if x), 1),
              ('You', ' · '.join(x for x in (a['user_name'], a['user_role']) if x), 1), ('Goals', '; '.join([workplace.shown_goal(g) for g in goals] + ([a['goal_text']] if a['goal_text'] else [])), 1),
              ('Audience', s['age_other'] if age == 'other' else ages.get(age, 'Not set'), 7), ('Frame', v['frame_text'], 4),
              ('Policies', f'HR-SAFETY + {on} on' + (f' · checklist of {len(s["rules"])} ' + ('confirmed' if s['rules_ok'] else 'not confirmed')), 5),
              ('Sensitivity', dict(envsetup.LEVELS)[v['level']], 7),
              ('Check', f'{len(research_rows(a))} kept', 8)]
    return {'a': a, 'n': n, 'last': len(SETUP9), 'shown': envsetup.SHOWN, 'title': envsetup.TITLES[n - 1], 'about': envsetup.ABOUT[n - 1], 's': s, 'v': v,
            'env': env, 'env_other': env_other, 'area': area, 'area_other': area_other, 'channels_on': channels_on + ([workplace.OTHER] if channel_other else []),
            'channel_other': channel_other, 'role': role, 'role_other': role_other, 'goals': goals, 'age': age, 'review': review,
            'environments': workplace.ENVIRONMENTS, 'areas': workplace.AREAS, 'channels': workplace.CHANNELS, 'roles': workplace.USER_ROLES, 'goal_options': workplace.GOAL_OPTIONS,
            'ages': workplace.AGES, 'time_zones': workplace.time_zones(), 'members_text': a['members'] or '', 'discord_url': workplace.DISCORD_BOT_URL,
            'presets': envsetup.PRESETS, 'frame_kinds': envsetup.FRAME_KINDS, 'modes': envsetup.POLICY_MODES, 'stances': envsetup.STANCES, 'recommended': audience_level(a),
            'research': research_rows(a), 'mine': mine, 'families': envsetup.FAMILIES, 'slots': range(envsetup.SOURCE_SLOTS), 'drafts': s.get('drafts', []), 'engine': setup_engine(a) if n in (5, 8) else None,
            'rail': wizard_rail(a['id'], SETUP9, f'/analysis/{a["id"]}/setup', n)}


def research_rows(a) -> list:
    try:
        rows = json.loads(a['research_json'] or '[]')
        return [r for r in rows if isinstance(r, dict) and r.get('label')]
    except ValueError:
        return []


@app.get('/analysis/{aid}/setup/{n}', response_class=HTMLResponse)
def setup_get(request: Request, aid: AnalysisId, n: int):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    if not 1 <= n <= len(SETUP9):
        return redirect(f'/analysis/{aid}/setup/1')
    if n not in envsetup.SHOWN:
        return redirect(f'/analysis/{aid}/setup/{4 if n == 2 else 7}')
    return render(request, 'setup.html', **setup_page_context(a, n))


def words(form, key, limit=120):
    return ' '.join(str(form.get(key, '')).split())[:limit]


async def setup_save(aid, n, form) -> str:
    """Saves what one step shows. Returns what is wrong; everything that is right is saved all the same."""
    a = store.get_analysis(aid)
    wrong = []
    if n == 1:
        fields = {}
        name = words(form, 'workplace_name', 200)
        if len(name) >= 2:
            fields['person_name'] = name
        else:
            wrong.append('Name the environment first.')
        for key, field, options, label in (('environment', 'subject_type', ENV_NAMES, 'what kind of place this is'), ('area', 'person_role', workplace.AREAS, 'the area it works in'),
                                           ('user_role', 'user_role', workplace.USER_ROLES, 'your role')):
            if form.get(key):
                value, error = workplace.pick(form, key, options, label)
                if error:
                    wrong.append(error)
                else:
                    fields[field] = value
        members, e1 = workplace.read_members(form)
        zone, e2 = workplace.read_time_zone(form)
        wrong += [e for e in (e1, e2) if e]
        if not e1:
            fields['members'] = members
        if not e2:
            fields['time_zone'] = zone or None
        fields['user_name'] = words(form, 'user_name')
        if form.getlist('goals'):
            goals, other, error = workplace.read_goals(form)
            if error:
                wrong.append(error)
            else:
                fields.update(goals_json=json.dumps(goals), goal_text=other)
        else:
            fields.update(goals_json='[]', goal_text='')
        store.update_analysis(aid, **fields)
        preset = next((f for k, _n, f in envsetup.PRESETS if k == form.get('preset')), '')
        if preset and envsetup.setup(a).get('preset') != form.get('preset'):
            envsetup.save_setup(aid, preset=str(form.get('preset')))
            save_frames(aid, [preset])
    elif n == 2:
        channel, error = workplace.pick_channels(form)
        if error and form.getlist('channel'):
            wrong.append(error)
        else:
            store.update_analysis(aid, channel=channel or None)
        store.update_analysis(aid, connection='live' if form.get('connection') == 'live' else 'upload')
    elif n == 3:
        value, other = str(form.get('age_group', '')), words(form, 'age_other')
        if value == 'other' and not other:
            wrong.append('Say what "Other" is first.')
        elif value == 'other' or value in {x[0] for x in workplace.AGES}:
            store.update_analysis(aid, age_group='unk' if value == 'other' else value)
            envsetup.save_setup(aid, age_other=other if value == 'other' else '')
            if a['env_type']:
                store.update_analysis(aid, env_type=envsetup.strictest('unk' if value == 'other' else value, envsetup.frames(a)))
        else:
            wrong.append('Choose the age group of the members.')
    elif n == 4:
        chosen, other = [f for f in form.getlist('frame') if f in envsetup.FRAME_NAMES], words(form, 'frame_other')
        if not chosen:
            wrong.append('Keep at least one frame.')
        elif 'other' in chosen and not other:
            wrong.append('Say what "Other" is first.')
        else:
            save_frames(aid, chosen, other if 'other' in chosen else None)
            picked = form.getlist('kind')
            envsetup.save_setup(aid, frame_kinds={f: [k for k in envsetup.FRAME_KINDS.get(f, []) if f'{f}:{k}' in picked] for f in chosen})
    elif n == 5:
        wrong += await save_written_rules(aid, form)
    elif n == 6:
        chosen, other = [x for x in envsetup.LANGUAGES if x in form.getlist('language')], words(form, 'lang_other')
        if not chosen:
            wrong.append('Keep at least one language.')
        elif 'Other' in chosen and not other:
            wrong.append('Say what "Other" is first.')
        else:
            envsetup.save_setup(aid, languages=chosen, lang_other=other if 'Other' in chosen else '')
    elif n == 7:
        level, reason = str(form.get('level', '')), words(form, 'reason', 300)
        if level == 'low' and not reason:
            wrong.append('Say why before choosing Relaxed.')
        elif level in workplace.LEVELS:
            store.update_analysis(aid, vibe_sensitivity=level, **({'sens_reason': reason} if level == 'low' else {}))
        age, chosen = str(form.get('age_group', '')), [f for f in form.getlist('frame') if f in envsetup.FRAME_NAMES]      # the audience sits on this step too
        if chosen and set(chosen) != set(envsetup.frames(a)):
            save_frames(aid, chosen, envsetup.setup(a).get('frame_other') if 'other' in chosen else None)
        other = words(form, 'age_other')
        if age == 'other' and not other:
            wrong.append('Say what "Other" is first.')
        elif age == 'other' or age in {x[0] for x in workplace.AGES}:
            value, typed = ('unk', other) if age == 'other' else (age, '')
            if value != a['age_group'] or typed != (envsetup.setup(a).get('age_other') or ''):
                store.update_analysis(aid, age_group=value)
                envsetup.save_setup(aid, age_other=typed)
                now = store.get_analysis(aid)
                if now['env_type']:
                    store.update_analysis(aid, env_type=envsetup.strictest(value, envsetup.frames(now)))
    elif n == 8:
        wrong += save_research(aid, form)
        if form.get('go') == 'research':
            wrong += await run_research(aid, form)
    follow = store.get_analysis(aid)
    if follow and (n == 3 or (n == 7 and str(form.get('level', '')) == (a['vibe_sensitivity'] or 'medium'))):      # an untouched level follows a new audience
        follow_audience(aid, a)
    return wrong[0] if wrong else ''


async def save_written_rules(aid, form) -> list:
    s = envsetup.setup(store.get_analysis(aid))
    go = str(form.get('go', ''))
    wrong = []
    mode = str(form.get('policy_mode', s['policy_mode']))
    mode = mode if mode in envsetup.POLICY_MODES else 'No written policy'
    text = str(form.get('policy_text', ''))[:envsetup.POLICY_TEXT_MAX].strip()
    upload = form.get('policy_file')
    if mode == 'Upload a file' and getattr(upload, 'filename', ''):
        read, error = envsetup.read_rules_text(upload.filename, await upload.read(200_000))
        if error:
            wrong.append(error)
        else:
            text = read
    drop = go[4:] if go.startswith('del:') else ''
    rows = []
    for i in range(min(len(form.getlist('rule')), envsetup.RULES_MAX)):
        rule = ' '.join(str(form.getlist('rule')[i]).split())[:160]
        stance = str(form.get(f'stance_{i}', ''))
        if rule and str(i) != drop:
            src = next((r['src'] for r in s['rules'] if r['rule'] == rule), 'Added')
            rows.append({'rule': rule, 'stance': stance if stance in envsetup.STANCES else 'Note only', 'src': src})
    extra = words(form, 'new_rule', 160)
    if extra and go in ('add', 'next', 'back'):
        rows.append({'rule': extra, 'stance': 'Note only', 'src': 'Added'})
    changed = [(r['rule'], r['stance']) for r in rows] != [(r['rule'], r['stance']) for r in s['rules']]
    ok = s['rules_ok'] and not changed
    if go == 'confirm':
        ok = True
    envsetup.save_setup(aid, policy_mode=mode, policy_text=text, policy_other=words(form, 'policy_other'), rules=rows, rules_ok=ok)
    if go == 'detect':
        if not text:
            return wrong + ['Add the text of the rules first.']
        sent = runsettings.scrubber(aid)(text)                       # names become P numbers before any engine reads it
        answer, error = await run_in_threadpool(setup_ask, store.get_analysis(aid), envsetup.RULES_PROMPT, sent, form.get('cloud_ok') == '1')
        found = [] if error else envsetup.parse_rules(answer, sent)
        if error or not found:
            return wrong + [error or 'No rule was found that quotes the text. Add rules by hand.']
        names = {r['rule'].lower() for r in found}
        envsetup.save_setup(aid, rules=found + [r for r in rows if r['rule'].lower() not in names], rules_ok=False)
    return wrong


def save_research(aid, form) -> list:
    """The kept rows of step 8, as edited on the screen; a row added by hand is marked so."""
    old = research_rows(store.get_analysis(aid))
    go = str(form.get('go', ''))
    rows = []
    for i, r in enumerate(old):
        value = words(form, f'value_{i}', 200) if f'value_{i}' in form else r['value']
        if go != f'del:{i}' and value:
            rows.append({**r, 'value': value})
    label, value = words(form, 'new_label', 60), words(form, 'new_value', 200)
    if label and value and go in ('add', 'next', 'back'):
        rows.append({'label': label, 'value': value, 'kind': 'by hand', 'quote': '', 'sources': []})
    drafts = envsetup.setup(store.get_analysis(aid)).get('drafts', [])
    if go == 'keep':                                          # the drafts that stay ticked are kept; a label kept again takes the new value
        ticked = {drafts[int(i)]['label']: drafts[int(i)] for i in form.getlist('keep') if i.isdigit() and int(i) < len(drafts)}
        rows = [r for r in rows if r['label'] not in ticked] + list(ticked.values())
        envsetup.save_setup(aid, drafts=[])
    elif go == 'drop':
        envsetup.save_setup(aid, drafts=[])
    store.update_analysis(aid, research_json=json.dumps(rows[:60]))
    return []


async def run_research(aid, form) -> list:
    """Reads the pasted sources with the engine of the environment. The text is not stored: only the rows, their quotes and the names of the sources."""
    a = store.get_analysis(aid)
    if not a['person_name']:
        return ['Name the environment first.']
    sources = []
    for i in range(envsetup.SOURCE_SLOTS):
        text = str(form.get(f'src_text_{i}', '')).strip()
        upload = form.get(f'src_file_{i}')
        if getattr(upload, 'filename', ''):
            read, error = envsetup.read_rules_text(upload.filename, await upload.read(200_000))
            if error:
                return [error]
            text = (text + '\n' + read).strip()
        family = str(form.get(f'src_family_{i}', ''))
        if text:
            sources.append({'id': f'S{i + 1}', 'family': family if family in envsetup.FAMILIES else envsetup.FAMILIES[0],
                            'name': words(form, f'src_name_{i}', 80), 'text': text[:envsetup.SOURCE_MAX]})
    if not sources:
        return ['Paste the text of a source first.']
    clean = runsettings.scrubber(aid, [x['text'] for x in sources if x['family'] in envsetup.ITEM_FAMILIES])               # names become P numbers before any engine reads them
    sources = [{**x, 'name': clean(x['name']), 'text': clean(x['text'])} for x in sources]
    body = '\n\n'.join(f'[{x["id"]}] {x["family"]}: {x["name"]}\n{x["text"]}' for x in sources)
    answer, error = await run_in_threadpool(setup_ask, a, envsetup.research_prompt(a['person_name']), body, form.get('cloud_ok') == '1')
    if error:
        return [error]
    drafts, error = envsetup.verify_research(answer, sources)
    if drafts:
        envsetup.save_setup(aid, drafts=drafts)
    return [error] if error else []


@app.post('/analysis/{aid}/setup/{n}')
async def setup_post(request: Request, aid: AnalysisId, n: int):
    a = store.get_analysis(aid)
    if not a or not 1 <= n <= len(SETUP9):
        return not_found()
    form = await request.form()
    go = str(form.get('go', 'next'))
    here = f'/analysis/{aid}/setup/{n}'
    if go == 'discard':
        if a['status'] == 'draft':
            store.delete_analysis(aid)
        return redirect('/organization')
    if store.active_job(aid):
        return redirect(here, BUSY_SETTINGS)
    wrong = await setup_save(aid, n, form)
    share_workplace(aid)
    if go == 'back':
        return redirect(f'/analysis/{aid}/setup/{max((x for x in envsetup.SHOWN if x < n), default=1)}')
    if wrong:
        return redirect(here, wrong)
    if go.startswith('goto:') and go[5:].isdigit() and 1 <= int(go[5:]) <= len(SETUP9):      # a step picked in the row of steps: what was changed here is saved first
        return redirect(f'/analysis/{aid}/setup/{go[5:]}')
    if go != 'next':
        return redirect(here)
    if n < len(SETUP9):
        return redirect(f'/analysis/{aid}/setup/{min(x for x in envsetup.SHOWN if x > n)}')
    row = store.get_analysis(aid)
    if not row['person_name']:
        return redirect(f'/analysis/{aid}/setup/1', 'Name the environment first.')
    new = row['status'] == 'draft'
    store.update_analysis(aid, status='ready')
    share_workplace(aid)
    return redirect(f'/analysis/{aid}/workspace' if new else f'/organization?open={aid}', 'Environment saved.')


# ---- policies of an environment ------------------------------------------------------------
@app.get('/policies')
def policies_start(env: str = ''):
    """The Policies button of the organization: the environment in view, else the first one."""
    names = store.workplace_names()
    pick = next((w['id'] for w in names if str(w['id']) == env), None) or (current_workplace(None, names) or {}).get('id')
    if not pick:
        return redirect('/organization', 'Add an environment first.')
    return redirect(f'/analysis/{pick}/policies')


@app.get('/analysis/{aid}/policies', response_class=HTMLResponse)
def policies_page(request: Request, aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    gate = licence_gate()
    view = envsetup.policy_view(aid)
    if gate is not None and not gate.allows('highrisk'):                     # the matches come from High Risk: a plan without it shows the list alone
        view = {**view, 'read': False, 'builtin': [], 'rows': [{**r, 'found': []} for r in view['rows']]}
    return render(request, 'policies.html', a=a, v=view, categories=envsetup.CATEGORIES, names=envsetup.CATEGORY_NAMES, typed='',
                  rail={'steps': [], 'foot': None, 'setup': False})


@app.post('/analysis/{aid}/policies')
async def policies_post(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    do, code = str(form.get('do', '')), str(form.get('id', ''))[:40]
    here = f'/analysis/{aid}/policies'
    if do == 'forget':
        store.forget_person(code)
        return redirect(here, f'Records of {code} deleted.')
    if do == 'toggle':
        envsetup.toggle_policy(aid, code)
        return redirect(here)
    if do == 'remove':
        envsetup.remove_policy(aid, code)
        return redirect(here, f'{code} removed.')
    if do in ('add', 'edit'):
        wrong = envsetup.put_policy(aid, code, form.getlist('categories'), form.get('enabled') == '1', old=code if do == 'edit' else '')
        return redirect(here, wrong or f'{code.strip()} saved.')
    return redirect(here)


@app.post('/analysis/{aid}/verdict')
async def verdict_post(request: Request, aid: AnalysisId):
    """A person's answer to one "breaks policy" candidate: confirmed, dismissed, or taken back."""
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    key, back = str(form.get('key', ''))[:80], str(form.get('back', ''))
    back = back if back in ('results', 'report', 'policies') else 'results'
    envsetup.set_verdict(aid, key, str(form.get('verdict', '')))
    where = f'open={quote(key.split("|")[0])}' if back == 'policies' else 'open=marks#marks'
    return redirect(f'/analysis/{aid}/{back}?{where}')


@app.post('/analysis/{aid}/setting')
async def setting_post(request: Request, aid: AnalysisId):
    """One choice of the environment card: the level, one frame or one language, saved as it is tapped."""
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    form = await request.form()
    field, value = str(form.get('field', '')), str(form.get('value', ''))
    other = ' '.join(str(form.get('other', '')).split())[:120]
    here = f'/organization?open={aid}' if form.get('back') == 'organization' else f'/analysis/{aid}/workspace?'
    if field in ('frame', 'language'):
        here += f'&set={field}'
    here = here.replace('?&', '?').rstrip('?')
    if store.active_job(aid):
        return redirect(here, BUSY_SETTINGS)
    wrong = ''
    if field == 'level' and value in workplace.LEVELS:
        reason = ' '.join(str(form.get('reason', '')).split())[:300] or a['sens_reason']
        if value == 'low' and not reason:
            wrong = 'Say why before choosing Relaxed.'
        else:
            store.update_analysis(aid, vibe_sensitivity=value, **({'sens_reason': reason} if value == 'low' else {}))
    elif field == 'frame' and value in envsetup.FRAME_NAMES:
        chosen = envsetup.frames(a)
        if value == 'other' and value not in chosen and not other:
            wrong = 'Say what Other is.'
        else:
            chosen = [f for f in chosen if f != value] if value in chosen else chosen + [value]
            if not chosen:
                wrong = 'Keep at least one frame.'
            else:
                save_frames(aid, chosen, other if value == 'other' else None)
    elif field == 'language' and value in envsetup.LANGUAGES:
        chosen = envsetup.languages(a)
        if value == 'Other' and value not in chosen and not other:
            wrong = 'Say which language.'
        else:
            chosen = [x for x in chosen if x != value] if value in chosen else chosen + [value]
            if not chosen:
                wrong = 'Keep at least one language.'
            else:
                envsetup.save_setup(aid, languages=[x for x in envsetup.LANGUAGES if x in chosen], **({'lang_other': other} if value == 'Other' and other else {}))
    share_workplace(aid)
    return redirect(here, wrong or None)


def save_frames(aid, chosen, other=None):
    """Keeps the frames, and the strictest as the one the level is worked out from; the level moves with it unless another one was picked."""
    before = store.get_analysis(aid)
    chosen = [f for f, _n in envsetup.FRAMES if f in chosen]
    envsetup.save_setup(aid, frames=chosen, **({'frame_other': other} if other else {}))
    store.update_analysis(aid, env_type=envsetup.strictest(before['age_group'], chosen))
    follow_audience(aid, before)


@app.get('/communities', response_class=HTMLResponse)
def communities_page(request: Request):
    """The Community tab: one row for each community; a row opens that community's folder in the database."""
    return redirect('/organization')


@app.get('/communities/new', response_class=HTMLResponse)
def community_new(request: Request, platform: str = ''):
    return render(request, 'community_new.html', groups=communities.groups(), chosen=platform if platform in communities.BY_KEY else '', typed='')


@app.post('/communities/new')
async def community_create(request: Request):
    """Makes a community of the chosen platform and opens the page where its messages are added."""
    form = await request.form()
    key = str(form.get('platform', ''))
    if key not in communities.BY_KEY:
        return redirect('/communities/new', 'Choose where this environment talks.')
    name = ' '.join(str(form.get('name', '')).split())[:200] or communities.get(key)['label']
    connection = 'live' if str(form.get('connection', '')) == 'live' else 'upload'
    aid = store.create_community(name, key, connection=connection)
    share_workplace(aid)
    note = f'{name} is created. Open Source below to add its messages.' if connection == 'upload' else f'{name} is created. Live connections are not ready yet, so add its messages by upload for now.'
    return redirect(f'/analysis/{aid}/analytics', note)


@app.get('/database', response_class=HTMLResponse)
def database_page(request: Request):
    """The communities database: a month calendar and one folder for each community, each listing its analytics."""
    import database
    return render(request, 'database.html', v=database.view(dict(request.query_params)))


COMPARE_MODES = ('communities', 'timeframes')


@app.get('/compare', response_class=HTMLResponse)
def compare_page(request: Request, mode: str = 'communities', days: int = 30, against: str = 'previous', community: str = ''):
    """Competitive analysis: communities side by side, or one timeframe against another (the organization, or one community)."""
    mode = mode if mode in COMPARE_MODES else 'communities'
    days = days if days in dict(organization.PERIODS) else 30
    against = against if against in ('previous', 'year') else 'previous'
    rows = dashboard.all_checks()
    items = organization.cards(rows)
    which = int(community) if community.isdigit() and int(community) in {c['aid'] for c in items} else None

    def link(**kw):
        q = {'mode': mode, 'days': days, 'against': against, **({'community': which} if which else {}), **kw}
        return '/compare?' + '&'.join(f'{k}={quote(str(v))}' for k, v in q.items())
    comp = organization.communities_compare(days, rows=rows) if mode == 'communities' else []
    tf = organization.timeframes_compare(days, against, which, rows=rows) if mode == 'timeframes' else None
    chart = ''
    if mode == 'communities':
        names = {c['aid']: c['name'] for c in items}
        roles = dashboard._roles(list(names.values()))
        series = []
        for aid in names:
            pts = [(r['when'], r['health']) for r in rows if r['aid'] == aid and r['health'] is not None]
            if pts:
                series.append({'name': names[aid], 'role': roles.get(names[aid], 'cat1'), 'points': pts})
        if series:
            chart = dashboard.figure(lambda w: dashboard.lines(series[:dashboard.MAX_LINES], title='Health score over time', desc='Health score at each check, out of 100, one line for each environment.',
                                                               y_max=100, ticks=[0, 25, 50, 75, 100], width=w))
    return render(request, 'compare.html', mode=mode, days=days, against=against, which=which, cards=items, comp=comp, tf=tf, periods=organization.PERIODS, measures=organization.MEASURES,
                  link=link, chart=chart, assets=vibe_check.assets_html(), any_data=any(c['now']['checks'] for c in comp), tone=organization.tone,
                  t3d=organization.t3d_communities(comp) if mode == 'communities' else (organization.t3d_timeframes(tf) if tf else None))


@app.post('/demo/remove')
def remove_demo():
    """Takes the demo workplaces out of the workspace again. Workplaces of the person's own are never touched."""
    gone = demo_data.remove()
    return redirect('/', 'The demo environments are removed.' if gone else 'There was no demo data to remove.')


@app.get('/new')
def new_workplace():
    """The long setup (six steps). The pages link to /communities/new, which asks only where people talk and what to call it."""
    return redirect(f'/analysis/{store.create_analysis()}/setup/1')


@app.get('/analysis/{aid}/step/{step}', response_class=HTMLResponse)
def onboarding_get(request: Request, aid: AnalysisId, step: int):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    if not 1 <= step <= SETUP_LAST:
        raise PageError(404, 'Step not found', f'There is no step {step}. Setting up an environment has steps 1 to {SETUP_LAST}.',
                        back=(f'/analysis/{aid}/step/1', 'Go to step 1'))
    return render(request, 'onboarding.html', **setup_context(a, step))


def share_workplace(aid):
    """Tells the felixa master the workplace answers as they are now (labels and numbers only). Does nothing without a master or a visit."""
    gate = licence_gate()
    row = store.get_analysis(aid) if gate else None
    if row:
        licence.send_workplace(gate.token, row)


def unshare_workplaces(rows):
    """After a delete: tells the felixa master about each of these workplaces (wid, name) that is gone from the device. The demo was never sent."""
    gate = licence_gate()
    if not gate:
        return
    for wid, name in rows:
        if name not in demo_data.EVERY_NAME and wid and not store.wid_exists(wid):
            licence.send_workplace_removed(gate.token, wid)


def read_age(form):
    """The age group from a setup form: (key or '', what is wrong). A form that does not send the question leaves the saved answer."""
    if 'age_group' not in form:
        return '', ''
    age = str(form.get('age_group', ''))
    return (age, '') if age in {x[0] for x in workplace.AGES} else ('', 'Choose the age group of the members.')


def audience_level(row):
    """The level the audience of this community calls for. Before anyone answered, that is adults."""
    return workplace.recommend(row['age_group'] or 'ad', row['env_type'] or workplace.default_env(row['person_role'], row['subject_type']))


def follow_audience(aid, before):
    """After the age, the area or the kind of place changed: the level moves with the recommendation, unless another one was picked."""
    row = store.get_analysis(aid)
    if row and row['age_group'] and (before['vibe_sensitivity'] or 'medium') == audience_level(before):
        store.update_analysis(aid, vibe_sensitivity=audience_level(row))


def setup_saved(aid, step, error, **fields):
    """Saves one step and moves on, or goes back to the step with what was wrong."""
    if error:
        return redirect(f'/analysis/{aid}/step/{step}', error)
    before = store.get_analysis(aid)
    store.update_analysis(aid, **fields)
    follow_audience(aid, before)
    share_workplace(aid)
    return redirect(f'/analysis/{aid}/step/{step + 1}')


@app.post('/analysis/{aid}/step/1')
async def step1(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    value, error = workplace.pick(await request.form(), 'environment', ENV_NAMES, 'what kind of place this is')
    return setup_saved(aid, 1, error, subject_type=value)


@app.post('/analysis/{aid}/step/2')
async def step2(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    name = ' '.join(str(form.get('workplace_name', '')).split())[:200]
    members, e1 = workplace.read_members(form)
    zone, e2 = workplace.read_time_zone(form)
    age, e3 = read_age(form)
    return setup_saved(aid, 2, ('' if name else 'Give the environment a name.') or e3 or e1 or e2, person_name=name, members=members, time_zone=zone or None,
                       **({'age_group': age} if age else {}))


@app.post('/analysis/{aid}/step/3')
async def step3(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    value, error = workplace.pick(await request.form(), 'area', workplace.AREAS, 'the area it works in')
    return setup_saved(aid, 3, error, person_role=value)


@app.post('/analysis/{aid}/step/4')
async def step4(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    value, error = workplace.pick_channels(await request.form())
    return setup_saved(aid, 4, error, channel=value)


@app.post('/analysis/{aid}/step/5')
async def step5(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    name = ' '.join(str(form.get('user_name', '')).split())[:120]
    role, error = workplace.pick(form, 'user_role', workplace.USER_ROLES, 'your role')
    return setup_saved(aid, 5, ('' if name else 'Tell us your name.') or error, user_name=name, user_role=role)


@app.post('/analysis/{aid}/step/6')
async def step6(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    goals, other, error = workplace.read_goals(await request.form())
    if error:
        return redirect(f'/analysis/{aid}/step/6', error)
    store.update_analysis(aid, goals_json=json.dumps(goals), goal_text=other, status='ready')
    share_workplace(aid)
    return redirect(f'/analysis/{aid}/workspace')


def unit_total(units):
    """How many units a reader returned, for a message: '12,000', or '50,000+' when it stopped at its ceiling and the source may hold more."""
    return f'{len(units):,}' + ('+' if len(units) >= ingest.MAX_READ_UNITS else '')


REPEATED_FILE = 'identical to a file already imported'
LABEL_CHARS = 80                    # longest label an upload keeps: Vibe Check shows a source name at this width (see run_vibe_check)


def file_label(raw: str) -> str:
    """What an uploaded file is called in the evidence table and the reports, and the source its units are scored under: its own name,
    in any script, without a folder part (a script or an old browser may send a whole path), without control or invisible format
    characters (a bidirectional override among them), with one space for each run of white space, and cut to LABEL_CHARS with its
    extension kept. It is only shown and used to group units: the bytes are read from a randomly named temporary copy, so the name never
    has to be safe as a file name. Turning every character outside A-Z, a-z and 0-9 into '_' made labels unreadable and gave different
    files one name (any two Chinese names of the same length, 'team chat' and 'team_chat'), so they were scored as one source."""
    name = re.split(r'[\\/]', raw)[-1]
    name = ' '.join(''.join(ch for ch in name if ch.isprintable() or ch.isspace()).split())
    if len(name) > LABEL_CHARS:                                                 # cut the stem, not the extension
        suffix = Path(name).suffix
        stem, suffix = name[:len(name) - len(suffix)], suffix[:16].rstrip()     # an "extension" longer than that is no extension; this keeps room for the stem
        name = stem[:LABEL_CHARS - len(suffix)].rstrip() + suffix
    return name or 'upload'


UNREADABLE = {                                  # what a file of each kind is likely to be when its reader gives up; no full stop, upload_message adds it
    '.pdf': 'could not be read; it may be damaged, password-protected or not really a PDF',
    '.docx': 'could not be read; it may be damaged, password-protected or not really a Word (.docx) file',
    '.json': 'could not be read; it may be damaged or not really a JSON file',
    '.csv': 'could not be read; it may be damaged or not really a CSV file',
    '': 'could not be read; it may be damaged',
    '.xlsx': 'could not be read; it may be damaged, password-protected or not really an Excel file',
    '.xlsm': 'could not be read; it may be damaged, password-protected or not really an Excel file',
    '.xls': 'could not be read; it may be damaged, password-protected or not really an Excel file',
    '.ods': 'could not be read; it may be damaged or not really a spreadsheet',
    '.odt': 'could not be read; it may be damaged or not really an OpenDocument file',
    '.pptx': 'could not be read; it may be damaged, password-protected or not really a PowerPoint file',
    '.doc': 'could not be read; it may be damaged, password-protected or not really a Word file',
    '.rtf': 'could not be read; it may be damaged or not really an RTF file',
}


def safe_suffix(ext: str) -> str:
    """The extension a temporary copy of an upload is given: it decides which reader runs, so it is only ever letters and digits."""
    return ext if re.fullmatch(r'\.[a-z0-9]{1,10}', ext) else ''


ARCHIVE_MEMBERS = 200


def expanded_uploads(files):
    """The files of an upload as (name, bytes, problems): a zip archive is opened and each file inside is one more file, named 'archive.zip > file'. `bytes` is None for
    something that is left out, with the reason in `problems`. A file over the size limit comes back with one more byte than the limit, so the reader refuses it."""
    for f in files:
        raw_name = (f.filename or '').strip()
        if not raw_name:
            continue
        data = f.file.read(config.MAX_UPLOAD_BYTES + 1)
        label = file_label(raw_name)
        if Path(label).suffix.lower() != '.zip' or not data or len(data) > config.MAX_UPLOAD_BYTES:
            yield raw_name, data, []
            continue
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
            infos = [i for i in zf.infolist() if not i.is_dir() and not i.filename.startswith('__MACOSX') and not Path(i.filename).name.startswith('.')]
        except zipfile.BadZipFile:
            yield raw_name, None, [f'{label}: the archive is damaged or is not really a zip file']
            continue
        if not infos:
            yield raw_name, None, [f'{label}: the archive has no files in it']
            continue
        if len(infos) > ARCHIVE_MEMBERS:
            yield raw_name, None, [f'{label}: only the first {ARCHIVE_MEMBERS} of {len(infos)} files in the archive were read']
        for info in infos[:ARCHIVE_MEMBERS]:
            inner = f'{label} > {Path(info.filename).name}'
            if info.flag_bits & 0x1:
                yield inner, None, [f'{inner}: the file in the archive is password protected']
            elif info.file_size > config.MAX_UPLOAD_BYTES:
                yield inner, None, [f'{inner}: larger than {config.MAX_UPLOAD_BYTES // 1_000_000} MB']
            else:
                with zf.open(info) as member:
                    yield inner, member.read(config.MAX_UPLOAD_BYTES + 1), []


def ingest_files(aid, files) -> tuple:
    """Reads uploads into communication units. Returns (units_added, problems). Files are parsed from a temporary copy that is
    deleted straight away, so nothing the user uploaded stays on disk. `problems` also names what the reader or the per-analysis
    limit left out of a file, so a file taken only in part is not reported as a plain success. A file whose bytes are those of a file
    already imported into the analysis is left out as well, or every message in it would be stored, rated and counted twice."""
    added_total, problems = 0, []
    for raw_name, data, skipped in expanded_uploads(files):
        problems.extend(skipped)
        if data is None:
            continue
        name = file_label(raw_name)
        ext = Path(name).suffix.lower()
        if not data:
            problems.append(f'{name}: the file is empty')
            continue
        if len(data) > config.MAX_UPLOAD_BYTES:
            problems.append(f'{name}: larger than {config.MAX_UPLOAD_BYTES // 1_000_000} MB')
            continue
        digest = hashlib.sha256(data).hexdigest()
        if store.has_upload(aid, digest):                                       # the usual repeat is caught here, before the file is read
            problems.append(f'{name}: {REPEATED_FILE}')
            continue
        with tempfile.NamedTemporaryFile(dir=config.upload_dir(), prefix=config.UPLOAD_PREFIX, suffix=safe_suffix(ext), delete=False) as tmp:
            tmp.write(data)
        notes = []
        try:
            if ext in voice.AUDIO_EXTENSIONS:                                   # a recording in the file tab is turned into text like one in the Voice tab
                units = ingest.units_from_text('\n'.join(voice.transcribe(tmp.name)), name, mode='lines', clean=False)
            else:
                units = ingest.units_from_file(tmp.name, label=name, clean=False, notes=notes)
        except Exception as e:
            log.warning('could not read upload %s: %s: %s', name, type(e).__name__, e)
            # An UnsupportedFileError carries a message written for the user. Any other exception is a reader's own (PdfStreamError,
            # BadZipFile, JSONDecodeError ...), whose name says nothing to the person who uploaded the file: it is logged, and the
            # person is told what is likely wrong with that kind of file.
            reason = str(e).rstrip('.') if isinstance(e, (ingest.UnsupportedFileError, voice.VoiceUnavailable)) else UNREADABLE.get(ext, UNREADABLE[''])
            problems.append(f'{name}: {reason}')
            continue
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        problems.extend(f'{name}: {note}' for note in notes)                    # what the reader left out (rows or pages beyond its ceiling)
        if not units:
            problems.append(f'{name}: no readable text found')
            continue
        added = store.add_upload(aid, name, units, digest)
        if added is None:                                                       # the same file, sent at the same moment, was stored first
            problems.append(f'{name}: {REPEATED_FILE}')
            continue
        added_total += added
        if added < len(units):                                                  # what the per-analysis limit left out
            problems.append(f'{name}: stored {added:,} of {unit_total(units)} units (limit {config.max_units():,} per analysis)')
    return added_total, problems


def upload_message(added, problems):
    parts = [f'Imported {added:,} communication unit{"" if added == 1 else "s"}.'] if added else []
    return ' '.join(parts + [('Skipped: ' if i == 0 else '') + p + '.' for i, p in enumerate(problems)]) or 'Choose a file to upload.'


# ---- workspace -------------------------------------------------------------------------
def wizard_rail(aid, steps, base, current, foot=None):
    """The left-hand list of steps: each with a state (on, done or todo), and the item below the rule."""
    items = [{'num': n, 'label': label, 'href': f'{base}/{n}', 'state': 'on' if n == current else 'done' if n < current else 'todo'} for n, label in steps]
    return {'steps': items, 'foot': foot, 'setup': base.endswith(('/step', '/setup'))}      # the steps of setting a workplace up (once) do not carry the list of workplaces


@app.get('/search', response_class=HTMLResponse)
def search_page(request: Request, q: str = ''):
    """One box for workplaces, their reports and the messages stored for them. Everything is searched on this computer."""
    q = ' '.join(q.split())[:100]
    found_wp, found_msgs = [], []
    if q:
        low = q.lower()
        found_wp = [w for w in store.workplaces() if low in (w['person_name'] or '').lower() or low in ' '.join(str(x) for x in (w['subject_type'], w['person_role'], w['channel']) if x).lower()]
        found_msgs = store.search_messages(q)
        for m in found_msgs:
            at = m['text'].lower().find(low)
            start = max(0, at - 60)
            m['snippet'] = ('…' if start else '') + m['text'][start:start + 220] + ('…' if len(m['text']) > start + 220 else '')
    return render(request, 'search.html', q=q, search_q=q, found_wp=found_wp, found_msgs=found_msgs)


@app.get('/go')
def go(to: str = '', then: str = ''):
    """The workplace picker of the top bar without JavaScript: a workplace id opens its page, anything else opens the comparison of all of them."""
    if to.isdigit() and any(str(w['id']) == to for w in store.workplace_names()):
        return RedirectResponse(f'/analysis/{int(to)}/analytics' if then == 'analytics' else f'/?w={int(to)}', status_code=303)
    return RedirectResponse('/organization', status_code=303)


def engine_choices():
    """The engines that can be a default: [(value, label, group)]. Only what this app can run now is offered."""
    out = [('', 'Choose for me', 'Automatic')]
    if cloud.codex_offered():
        out += [(f'codex:{m}', f'{name} · {about}', 'Your OpenAI login') for m, name, about, _s in cloud.CODEX_MODELS]
    if cloud.login_offered():
        out += [(f'claudecode:{m}', f'{name} · {about}', 'Your Claude login') for m, name, about, _s in cloud.LOGIN_MODELS]
    if config.local_model_enabled():
        out.append((config.model_name(), f'{config.model_name()} · runs on this computer', 'Felixa engine'))
    out.append(('rules:words', 'Word rules · no AI, nothing leaves this computer', 'Other engines'))
    if cloud.available():
        out += [(f'claude:{m}', f'{name} · {about}', 'Anthropic API') for m, name, about, _s in cloud.CLAUDE_MODELS]
    if cloud.openai_available():
        out += [(f'openai:{m}', f'{name} · {about}', 'OpenAI API') for m, name, about, _s in cloud.OPENAI_MODELS]
    return out


@app.get('/settings', response_class=HTMLResponse)
def settings_page(request: Request):
    choices = engine_choices()
    current = store.setting('default_engine')
    if current and current not in {v for v, _l, _g in choices}:
        current = ''
    lab = engine_settings() if research() else None
    return render(request, 'settings.html', lab=lab, rail={'steps': [], 'foot': None, 'setup': False}, engine_choices=choices, default_engine=current,
                  default_sensitivity=store.setting('default_sensitivity') if store.setting('default_sensitivity') in store.SENSITIVITIES else 'medium',
                  sens_options=[(k, SENSITIVITY_LABELS[k], workplace.SENSITIVITY_HELP[k]) for k in pipeline.SENSITIVITIES],
                  version=config.VERSION, data_folder=str(config.data_dir()), workplace_count=len(store.workplaces()), workplaces_list=store.workplaces(), claude_cli=bool(cloud.cli_path()),
                  login_offered=cloud.login_offered(), login_ready=cloud.login_available(), local_enabled=config.local_model_enabled(), hosted=bool(os.getenv('FELIXA_PASSWORD')), switches_editable=cloud.switches_editable(), codex_offered=cloud.codex_offered(), codex_ready=cloud.codex_available(), openai_key=bool(config.openai_key()), openai_on=cloud.openai_available(),
                  retention_days=store.retention_days(), retention_choices=store.RETENTION_CHOICES)


def engine_settings() -> dict:
    """The engine list of Settings: what can run now, which one new analyses use, and whether Ollama reads beside it."""
    local = config.local_model_enabled()
    models = local_models() if local else []
    engines = workplace.engine_options(models, config.model_name(), 1, None, 1, cloud.CLAUDE_MODELS, cloud.available(),
                                       cloud.LOGIN_MODELS if cloud.login_offered() else (), cloud.login_available(), cloud.OPENAI_MODELS, cloud.openai_available(), rules=True, avg_chars=0,
                                       codex_models=cloud.CODEX_MODELS if cloud.codex_offered() else (), codex_ready=cloud.codex_available())
    if not local:
        engines = [e for e in engines if e['kind'] != 'local']
    installed = any(m['name'] in (config.model_name(), config.model_name() + ':latest') for m in models)
    got = engine_step({'engine': None, 'model_used': '', 'ollama_alongside': None}, engines, local, installed, models)
    got['on'] = [e for e in got['engine_rows'] if e['ready']]
    got['off'] = [e for e in got['engine_rows'] if not e['ready']]
    got['beside'] = bool(local and alongside.reader_model(models))
    got['beside_on'] = store.setting('ollama_alongside') != '0'
    return got


MEMBER_ACTIONS = ('add', 'update', 'remove', 'invite')


async def members_call(request: Request, call):
    """Passes a request about the people to the master with this visit's device token, and its answer back. The master decides who may do what."""
    gate = CURRENT_GATE.get()
    if gate is None:
        return JSONResponse({'error': 'This app has no people to manage.'}, status_code=404)
    status, answer = await run_in_threadpool(call, gate.token)
    if status == 200:
        return JSONResponse(answer)
    if status == 401:                                          # the master no longer knows this device (the person was removed): the visit ends
        vault.close(request.cookies.get(vault.COOKIE, ''))
        return JSONResponse({'error': 'vault_closed'}, status_code=401)
    return master_fail(status, answer)


@app.get('/settings/members.json')
async def settings_members(request: Request):
    return await members_call(request, licence.members)


@app.post('/source-request')
async def source_request(request: Request):
    """"Request a source" of the Upload Data step. It is sent when this visit has a licence; without one there is nobody to send it to and the page says so."""
    name = ' '.join(str((await json_dict(request)).get('name') or '').split())[:60]
    if not name:
        return JSONResponse({'error': 'Say which source'}, status_code=400)
    gate = licence_gate()
    if gate is None:
        return JSONResponse({'sent': False})
    status, _ = await run_in_threadpool(licence.wish, gate.token, name)
    return JSONResponse({'sent': status == 201})


@app.post('/settings/members/{action}')
async def settings_members_change(request: Request, action: str):
    if action not in MEMBER_ACTIONS:
        return JSONResponse({'error': 'Not found'}, status_code=404)
    body = await json_dict(request)
    asked = {k: body[k] for k in ('name', 'email', 'role') if k in body}
    return await members_call(request, lambda token: licence.change_members(token, action, asked))


@app.post('/update')
def update_now():
    """Installs the newest version from GitHub over this one and starts again on the same address."""
    if not updater.available():
        return redirect('/settings', 'This copy of Felixa updates itself only when it was opened with the Felixa app on a Mac.')
    try:
        version = updater.install()
    except Exception as e:
        return redirect('/settings', f'The update did not work: {e}. Nothing was changed.')
    updater.restart_soon()
    return redirect('/settings', f'Updated to {version}. Felixa is starting again: reload this page in a few seconds.')


@app.post('/settings/switches')
async def settings_switches(request: Request):
    """The Claude login and OpenAI on/off switches. Only the owner's own computer may change them."""
    if not cloud.switches_editable():
        return redirect('/settings', 'This app can be reached by other people, so its host sets these switches.')
    form = await request.form()
    for name in ('claude_login', 'codex_login', 'openai'):
        store.set_setting(f'switch_{name}', 'on' if form.get(f'switch_{name}') else 'off')
    default = store.setting('default_engine')
    if default and default not in {v for v, _l, _g in engine_choices()}:
        store.set_setting('default_engine', '')
    return redirect('/settings', 'Switches saved.')


@app.post('/settings')
async def settings_save(request: Request):
    form = await request.form()
    full = research() and 'default_engine' in form          # the page no longer has the engine list: a form that still sends it is read as before, one that does not leaves the saved engine as it is
    engine = str(form.get('default_engine', '')).strip()
    if full and engine not in {v for v, _l, _g in engine_choices()}:
        return redirect('/settings', 'Choose one of the engines in the list.')
    sens = str(form.get('default_sensitivity') or store.setting('default_sensitivity') or 'medium')
    if sens not in store.SENSITIVITIES:
        return redirect('/settings', 'Choose how strict the check should be.')
    if full:
        store.set_setting('default_engine', engine)
    store.set_setting('default_sensitivity', sens)
    if research() and 'ollama_shown' in form:
        store.set_setting('ollama_alongside', '1' if form.get('ollama_alongside') == '1' else '0')
    if 'retention_days' in form:
        keep = str(form.get('retention_days', '')).strip()
        if not keep.isdigit() or int(keep) not in store.RETENTION_CHOICES:
            return redirect('/settings', 'Choose how long messages are kept from the list.')
        store.set_setting('retention_days', keep)
    return redirect('/settings', 'Settings saved. New environments and new checks start with them.')


@app.post('/settings/delete-selected')
async def settings_delete_selected(request: Request):
    form = await request.form()
    if str(form.get('confirm', '')).strip().lower() != 'delete':
        return redirect('/settings#danger', 'Nothing was deleted. Type delete in the box to confirm.')
    known = {w['id'] for w in store.workplaces(limit=1000)}
    ids = [int(x) for x in form.getlist('ids') if str(x).isdigit() and int(x) in known]
    if not ids:
        return redirect('/settings#danger', 'Nothing was deleted. Tick the environments to delete.')
    before = [(r['wid'], r['person_name']) for r in map(store.get_analysis, ids) if r]
    done = sum(1 for aid in ids if store.delete_analysis(aid))
    unshare_workplaces(before)
    left = len(ids) - done
    return redirect('/settings#danger', f'Deleted {done} {"environment" if done == 1 else "environments"}.' + (f' {left} could not be deleted while a task was running for it. Try again when it finishes.' if left else ''))


@app.post('/settings/delete-all')
async def settings_delete_all(request: Request):
    form = await request.form()
    if str(form.get('confirm', '')).strip().lower() != 'delete everything':
        return redirect('/settings', 'Nothing was deleted. Type delete everything in the box to confirm.')
    before = [(r['wid'], r['person_name']) for r in map(store.get_analysis, [w['id'] for w in store.workplaces(limit=100000)]) if r]
    done, left = store.delete_everything()
    unshare_workplaces(before)
    return redirect('/settings', f'Deleted {done} {"environment" if done == 1 else "environments"}.' + (f' {left} could not be deleted while a task was running for it. Try again when it finishes.' if left else ''))


@app.get('/dashboard', response_class=HTMLResponse)
def results_dashboard(request: Request):
    return dashboard_response(request)


def dashboard_response(request: Request):
    ctx = dashboard.build(request.query_params)
    ctx['behaviour_keys'] = dashboard.BEHAVIOUR
    ctx['assets'] = vibe_check.assets_html()
    ctx['rail'] = {'steps': [], 'foot': None, 'setup': False}
    ctx['detail_ctx'] = None
    detail = ctx['detail']
    if detail:                                                       # one workplace: its latest alerts, badges and signal profile come from its own report
        full = report.build(detail['aid'])
        ms = full and full.get('measures')
        if ms:
            ctx['detail_ctx'] = {'alerts': [x for x in ms['alerts'] if x['level'] != 'good'][:8], 'levels': {k: measures.LEVEL_NAMES[k] for k in measures.LEVELS},
                                 'badges': [b['name'] for b in ms['badges'] if b['earned']], 'signals': full.get('chart_html', '')}
    return render(request, 'dashboard.html', **ctx)


def read_setup(form):
    """Every answer of the workplace form at once, for the edit page: (fields to save, the list of things that are wrong)."""
    env, e_env = workplace.pick(form, 'environment', ENV_NAMES, 'what kind of place this is')
    name = ' '.join(str(form.get('workplace_name', '')).split())[:200]
    members, e_members = workplace.read_members(form)
    zone, e_zone = workplace.read_time_zone(form)
    area, e_area = workplace.pick(form, 'area', workplace.AREAS, 'the area it works in')
    channel, e_channel = workplace.pick_channels(form)
    user = ' '.join(str(form.get('user_name', '')).split())[:120]
    role, e_role = workplace.pick(form, 'user_role', workplace.USER_ROLES, 'your role')
    goals, other, e_goals = workplace.read_goals(form)
    errors = [e for e in (e_env, '' if name else 'Give the environment a name.', e_members, e_zone, e_area, e_channel, '' if user else 'Tell us your name.', e_role, e_goals) if e]
    fields = {'subject_type': env, 'person_name': name, 'members': members, 'time_zone': zone or None, 'person_role': area, 'channel': channel, 'user_name': user,
              'user_role': role, 'goals_json': json.dumps(goals), 'goal_text': other}
    return fields, errors


@app.get('/analysis/{aid}/edit')
def edit_get(aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    return redirect(f'/analysis/{aid}/workspace#edit' if a['status'] != 'draft' else f'/analysis/{aid}/setup/1')      # edited in place on the workplace page


@app.post('/analysis/{aid}/edit')
async def edit_post(request: Request, aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', BUSY_SETTINGS)
    form = await request.form()
    fields, errors = read_setup(form)
    age, e_age = read_age(form)
    if age:
        fields['age_group'] = age
    errors += [e_age] if e_age else []
    if errors:                                                           # the page comes back with what was typed, so nothing has to be typed again
        typed = {'members': str(form.get('members', ''))[:12], 'time_zone': str(form.get('time_zone', ''))[:60]}
        return workspace_page(request, aid, {**dict(a), **fields, **typed}, errors=errors, msg=errors[0], edit_open=True)
    store.update_analysis(aid, **fields)
    follow_audience(aid, a)
    share_workplace(aid)
    return redirect(f'/analysis/{aid}/workspace', 'Environment saved.')


@app.post('/analysis/{aid}/look')
async def look_post(request: Request, aid: AnalysisId):
    """The name, icon and colour of a workplace, changed on their own so no other answer has to be touched."""
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    form = await request.form()
    name = ' '.join(str(form.get('name', '')).split())[:200]
    if not name:
        return redirect(f'/analysis/{aid}/workspace', 'An environment needs a name.')
    icon, color = store.look(str(form.get('icon', '')), str(form.get('color', '')))
    store.update_analysis(aid, person_name=name, icon=icon, color=color)
    share_workplace(aid)
    if form.get('back') == 'organization':
        return redirect(f'/organization?open={aid}', 'Name, icon and colour saved.')
    return redirect(f'/analysis/{aid}/workspace', 'Name, icon and colour saved.')


def folder_id_of(form, key='parent_id'):
    value = str(form.get(key, '')).strip()
    return int(value) if value.isdigit() else None


@app.post('/analysis/{aid}/folders/add')
async def folder_add(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    ok = store.add_folder(aid, form.get('name', ''), folder_id_of(form), str(form.get('icon', '')), str(form.get('color', '')))
    return redirect(f'/database?open={aid}', 'Folder added.' if ok else 'Give the folder a name. Folders can sit up to 4 levels deep.')


@app.post('/analysis/{aid}/folders/{fid}/edit')
async def folder_edit(request: Request, aid: AnalysisId, fid: int):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    ok = store.edit_folder(aid, fid, form.get('name', ''), str(form.get('icon', '')), str(form.get('color', '')))
    return redirect(f'/database?open={aid}', 'Folder saved.' if ok else 'That folder needs a name.')


@app.post('/analysis/{aid}/folders/{fid}/delete')
def folder_delete(aid: AnalysisId, fid: int):
    if not store.get_analysis(aid):
        return not_found()
    ok = store.delete_folder(aid, fid)
    return redirect(f'/database?open={aid}', 'Folder removed. What was inside moved up one level.' if ok else 'That folder is gone.')


@app.post('/analysis/{aid}/analytic/delete')
async def analytic_delete(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    ok = store.delete_check(aid, form.get('at', ''))
    return redirect(f'/database?open={aid}', 'Analytic removed. Messages are untouched.' if ok else 'That analytic is gone.')


@app.post('/analysis/{aid}/sources/move')
async def source_move(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    ok = store.move_source(aid, str(form.get('label', '')), folder_id_of(form, 'folder_id'))
    return redirect(f'/database?open={aid}', 'Moved.' if ok else 'That folder is gone.')


@app.post('/settings/organization')
async def organization_save(request: Request):
    form = await request.form()
    name = ' '.join(str(form.get('org_name', '')).split())[:80]
    store.set_setting('org_name', name)
    return redirect('/settings#organization', 'Organization name saved.' if name else 'Organization name cleared.')


@app.post('/analysis/{aid}/members')
async def members_post(request: Request, aid: AnalysisId):
    """The number of members as it is now, set when a check starts: each check keeps the number it was made with, so the trend can follow the group."""
    if not store.get_analysis(aid):
        return not_found()
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', BUSY_SETTINGS)
    members, error = workplace.read_members(await request.form())
    if error:
        return redirect(f'/analysis/{aid}/analytics', error)
    store.update_analysis(aid, members=members)
    share_workplace(aid)
    return redirect(f'/analysis/{aid}/analytics', 'Members saved.' if members else 'Members cleared.')


@app.post('/analysis/{aid}/delete')
def delete_workplace(aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    if not store.delete_analysis(aid):
        return redirect(f'/analysis/{aid}/workspace#edit', 'Wait for the current task to finish, or cancel it, before deleting this environment.')
    unshare_workplaces([(a['wid'], a['person_name'])])
    return redirect('/', f'Deleted {a["person_name"] or "the environment"}, with its messages, results and the numbers of its earlier checks.')


@app.get('/analysis/{aid}/workspace', response_class=HTMLResponse)
def workspace(request: Request, aid: AnalysisId):
    return workspace_page(request, aid)


def workspace_page(request, aid, shown=None, **extra):
    """The workplace page. `shown` holds what the edit form shows when it is not the saved answers (what was typed, when something was wrong)."""
    ctx = report.build(aid)
    if not ctx:
        return not_found()
    a = ctx['a']
    job = store.latest_job(aid)
    form = setup_context(shown if shown is not None else a, 0)
    form['form_goals'] = form.pop('goals')                      # the report's own `goals` is another list
    form['fv'] = shown if shown is not None else a                # what the form shows: the saved answers, or what was typed when something was wrong
    form.pop('rail', None)
    form.pop('summary_rows', None)
    form.pop('summary_title', None)
    form.pop('a', None)
    goals = [g for g in json.loads(a['goals_json'] or '[]') if g] + ([a['goal_text']] if a['goal_text'] else [])
    when = ''
    try:
        when = datetime.datetime.fromisoformat(str(job['created_at'])[:19]).strftime('%b %-d, %Y') if job and job['created_at'] else ''
    except ValueError:
        when = ''
    return render(request, 'workspace.html', **ctx, **form, folders=store.folder_tree(aid), goal_items=goals, last_when=when, local_model_ready=local_model_ready(), job=job, job_progress=progress_of(job), model=config.model_name(),
                  local_enabled=config.local_model_enabled(), claude_ready=cloud.available() or cloud.login_available(),
                  summary_title='Your environment', summary_rows=setup_rows(a), **extra)


# ---- a new check ----------------------------------------------------------------------------
CHECK_LAST = len(workplace.CHECK_STEPS)


def check_destination(aid, back):
    """Where a form that adds messages sends the person afterwards: back into the New check, or to the workplace page."""
    return f'/analysis/{aid}/check/1' if back == 'check' else f'/analysis/{aid}/analytics' if back == 'analytics' else f'/analysis/{aid}/workspace'


def bound_label(bound):
    """A review-period bound for the summary panel: a day, or a minute in UTC."""
    return f'{bound:%Y-%m-%d %H:%M} UTC' if isinstance(bound, datetime.datetime) else bound.isoformat()


def check_rows(a, units_n, in_scope=None, sources=1, avg_chars=None):
    volume = a['check_volume']
    period = store.period_of(a)
    span = ' to '.join(bound_label(d) if d else 'any date' for d in period) if any(period) else 'All dates'
    return [('upload', 'Messages', f'{units_n:,} added' if units_n else ''),
            ('layers', 'Volume', '' if volume is None else 'All of them' if volume == 0 else f'{volume:,} messages'),
            ('lock', 'Privacy', 'Names replaced'),
            ('calendar', 'Time frame', span), ('gauge', 'Sensitivity', SENSITIVITY_LABELS.get(a['vibe_sensitivity'] or 'medium', '')),
            *([('target', 'Price', price_label(a['engine'], units_n if in_scope is None else in_scope, volume, sources, avg_chars)), ('cpu', 'Engine', engine_label(a['engine']) if a['engine'] else '')] if research() else [])]


def price_label(engine, units_n, volume, sources=1, avg_chars=None) -> str:
    """What one check on this engine costs, for the summary: 'Free', 'About $0.12', or 'Included in your Claude plan'. Empty while no engine is chosen."""
    if not engine:
        return ''
    if cloud.is_codex(engine):
        return 'Included in your ChatGPT plan'
    if not prices.per_million(engine):
        return 'Free'
    text = prices.text(engine, workplace.calls_for(units_n, volume if volume is not None else workplace.DEFAULT_VOLUME, sources), avg_chars)
    if not text:
        return 'Add messages to see it'
    return 'Included in your Claude plan' if cloud.is_login(engine) else text


def engine_label(engine) -> str:
    return 'Word rules (no AI)' if rules.is_rules(engine) else cloud.label(engine)


def audience_of(a, ran_before):
    """The audience shown on the Sensitivity step, and the level it starts on. A community that was already checked keeps its level;
    a new one, with no level set in Settings, starts on the recommended one."""
    age = a['age_group'] or 'ad'
    env = a['env_type'] or workplace.default_env(a['person_role'], a['subject_type'])
    level = a['vibe_sensitivity'] or 'medium'
    if not a['age_group'] and not ran_before and not store.setting('default_sensitivity'):
        level = workplace.recommend(age, env)
    return {'age': age, 'env': env, 'level': level, 'recommended': workplace.recommend(age, env), 'reason': a['sens_reason'] or '',
            'relaxed_ok': level == 'low' and bool(ran_before or a['sens_reason']), 'ages': workplace.AGES, 'envs': workplace.AUDIENCE_ENVS}


def check_context(a, step):
    aid = a['id']
    period = store.period_coverage(a)
    units_n = store.count_chosen(aid) if store.skipped_sources(a) else store.count_units(aid)
    in_scope = period['kept'] if period else units_n
    avg_chars = store.average_chars(aid, in_period=bool(period))
    evidence = store.evidence_by_source(aid)
    volume = a['check_volume'] if a['check_volume'] is not None else workplace.DEFAULT_VOLUME
    stamps = sorted(x for x in (parse_ts(e[k]) for e in evidence for k in ('first_ts', 'last_ts') if e[k]) if x)
    timed = any(x.time() != datetime.time.min for x in stamps)
    label = lambda x: f'{x:%Y-%m-%d %H:%M}' if timed else f'{x:%Y-%m-%d}'      # noqa: E731
    ctx = {'a': a, 'step': step, 'steps': workplace.CHECK_STEPS, 'last': CHECK_LAST, 'units_n': units_n, 'in_scope': in_scope, 'evidence': evidence,
           'volumes': [v for v in workplace.VOLUMES if v < units_n], 'volume': volume, 'volume_min': workplace.VOLUME_MIN, 'volume_max': min(config.max_units(), units_n) if units_n else config.max_units(),
           'custom': a['check_volume'] if a['check_volume'] and a['check_volume'] not in workplace.VOLUMES else '', 'discord_url': workplace.DISCORD_BOT_URL,
           'dates': (label(stamps[0]), label(stamps[-1])) if stamps else None, 'date_min': stamps[0].strftime('%Y-%m-%d') if stamps else '', 'date_max': stamps[-1].strftime('%Y-%m-%d') if stamps else '', 'period_form': period_form(a), 'presets': [(k, l) for k, l, _d in PRESETS], 'period_text': report.period_text(period),
           'sens_options': [(k, SENSITIVITY_LABELS[k], workplace.SENSITIVITY_HELP[k]) for k in pipeline.SENSITIVITIES],
           'sensitivity': a['vibe_sensitivity'] or 'medium', 'extensions': ', '.join(config.UPLOAD_EXTENSIONS),
           'voice_ok': voice.available(), 'audio': ', '.join(voice.AUDIO_EXTENSIONS), 'discord': 'Discord' in workplace.split_channels(a['channel'])[0], 'channel_tips': workplace.channel_tips(a['channel']),
           'rail': wizard_rail(aid, workplace.CHECK_STEPS, f'/analysis/{aid}/check', step,
                               foot={'icon': 'eye', 'label': 'Environment', 'href': f'/analysis/{aid}/workspace'}),
           'summary_title': 'Your check', 'summary_rows': check_rows(a, units_n, in_scope, max(1, len(evidence)), avg_chars), 'busy': bool(store.active_job(aid))}
    if step == CHECK_LAST:
        local = config.local_model_enabled()
        models = local_models() if local else []
        example = not in_scope                                                              # no messages yet: show the time and price of a typical check
        est_n = in_scope or (volume or workplace.DEFAULT_VOLUME)
        ctx['estimate_example'], ctx['estimate_n'] = example, est_n
        ctx['engines'] = workplace.engine_options(models, config.model_name(), est_n, volume, max(1, len(evidence)), cloud.CLAUDE_MODELS, cloud.available(),
                                                  cloud.LOGIN_MODELS if cloud.login_offered() else (), cloud.login_available(), cloud.OPENAI_MODELS, cloud.openai_available(), rules=True, avg_chars=avg_chars,
                                                  codex_models=cloud.CODEX_MODELS if cloud.codex_offered() else (), codex_ready=cloud.codex_available())
        if not local:
            ctx['engines'] = [e for e in ctx['engines'] if e['kind'] != 'local']
        ctx['local_enabled'] = local
        installed = any(m['name'] in (config.model_name(), config.model_name() + ':latest') for m in models)
        ctx.update(engine_step(a, ctx['engines'], local, installed, models))
        ctx['model_server_up'] = bool(models) if local else True
        ctx['price_note'] = prices.as_of_note(openai=True)
        gate = licence_gate()
        if gate is not None and gate.st.get('state') != 'trial':                # a licence that pays: said before the engine is picked
            ctx['price_note'] += ' A paid engine (Claude or OpenAI) is added to your bill by what it reads.'
        ctx['cloud_ready'] = cloud.available()
        ctx['openai_ready'] = cloud.openai_available()
        ctx['login_offered'] = cloud.login_offered()
        ctx['login_ready'] = cloud.login_available()
        ctx['codex_offered'] = cloud.codex_offered()
        ctx['codex_ready'] = cloud.codex_available()
        ctx['cloud_ok'] = bool(a['cloud_ok'])
        ctx['summary_rows'] = ctx['summary_rows'][:-2 if research() else None] + ([('target', 'Price', price_label(ctx['engine'], in_scope or ctx['estimate_n'], a['check_volume'], max(1, len(evidence)), avg_chars)), ('cpu', 'Engine', engine_label(ctx['engine']))] if research() else [])          # what is selected now is what will run
    return ctx


# ---- the engine of a check: the usual one, the quick choices, and Ollama reading alongside ----
USUAL_LOGIN = 'claudecode:sonnet'                  # the engine of a new check when the Claude login is offered and signed in
PROVIDERS = {'login': 'Claude login', 'cloud': 'Anthropic API', 'codex': 'OpenAI login', 'openai': 'OpenAI API', 'local': 'Ollama', 'rules': 'No AI'}


def quick_picks(rows) -> list:
    """Least expensive, Most balanced and Best: each is the first of its own list that can run now. With a Claude login these are Haiku, Sonnet and Opus."""
    ready = {e['name']: e for e in rows if e['ready']}
    local = sorted((e for e in ready.values() if e['kind'] == 'local'), key=lambda e: e['billions'])
    small, large, own = [e['name'] for e in local[:1]], [e['name'] for e in local[-1:]], [config.model_name()]
    orders = (('cheap', 'Least expensive', ['claudecode:haiku', *small, 'claude:claude-haiku-5-5', 'openai:gpt-4o-mini', 'codex:default', 'rules:words']),
              ('balanced', 'Most balanced', [USUAL_LOGIN, *own, 'claude:claude-sonnet-5-5', 'openai:gpt-4o', 'codex:default', *small, 'rules:words']),
              ('best', 'Best', ['claudecode:opus', 'claude:claude-opus-5-5', 'openai:gpt-4o', 'codex:default', *large, 'rules:words']))
    out = []
    for key, label, order in orders:
        name = next((n for n in order if n in ready), '')
        out.append({'key': key, 'label': label, 'value': name, 'engine': ready[name]['label'] if name else 'Not connected'})
    return out


def research() -> bool:
    """Who may see and choose the engine: the owner's own copy (no master) and an organization the master marks as testing. Everyone else never learns which engine reads."""
    if not licence.enabled():
        return True
    gate = licence_gate()
    return bool(gate is not None and gate.st.get('testing'))


def engine_locked() -> bool:
    """True when the engine is not this person's to choose: everyone but research. The master's readers decide."""
    return not research()


def engine_words(specific: str) -> str:
    """A message that names an engine is only for research; anyone else reads the plain one."""
    return specific if research() else 'The analysis cannot run right now. Please try again later.'


ENGINE_NAMES = re.compile(r'claude|anthropic|ollama|openai|chatgpt|codex|gpt-|word rules|llama|qwen|mistral|gemma', re.I)


def plain_job(job):
    """A task's message as this person may read it: no engine is named."""
    if job and not research() and ENGINE_NAMES.search(str(job.get('message') or '')):
        job = {**dict(job), 'message': 'The analysis did not finish. Please try again later.' if job.get('status') == 'failed' else 'Reading your messages…' if job.get('status') in ('queued', 'running') else 'Finished.'}
    return job


def forced_engine(a) -> str:
    """The engine the master chooses for an organisation that may not pick its own: the usual one among the readers its licence allows."""
    local = config.local_model_enabled()
    models = local_models() if local else []
    engines = workplace.engine_options(models, config.model_name(), 1, None, 1, cloud.CLAUDE_MODELS, cloud.available(),
                                       cloud.LOGIN_MODELS if cloud.login_offered() else (), cloud.login_available(), cloud.OPENAI_MODELS, cloud.openai_available(), rules=True, avg_chars=0,
                                       codex_models=cloud.CODEX_MODELS if cloud.codex_offered() else (), codex_ready=cloud.codex_available())
    if not local:
        engines = [e for e in engines if e['kind'] != 'local']
    installed = any(m['name'] in (config.model_name(), config.model_name() + ':latest') for m in models)
    return engine_step(a, engines, local, installed, models)['engine']


def engine_step(a, engines, local, installed, models) -> dict:
    """Which engine is selected, which can run, and whether Ollama can read alongside. A choice already stored (on the check, on the Settings page, or the
    readers the licence assigns) wins over the usual one."""
    gate = licence_gate()
    assigned = gate.st.get('engine') if gate is not None else None
    allowed = lambda name: gate is None or licence.engine_allowed(assigned, name)          # noqa: E731
    signed_in = cloud.login_signed_in()
    for e in engines:
        connected = e['installed'] and (e['kind'] != 'login' or signed_in)
        e['ready'] = bool(connected) and allowed(e['name'])
        e['why'] = '' if e['ready'] else 'Not connected' if not connected else 'Not in your plan'
        e['provider'] = PROVIDERS[e['kind']]
    locked = engine_locked()                                                               # the master chooses: a stored choice is not used
    stored = ''
    if locked:
        stored = ''
    elif a['engine']:
        stored = a['engine']
    elif store.setting('default_engine') in {v for v, _l, _g in engine_choices() if v}:    # the engine chosen on the Settings page
        stored = store.setting('default_engine')
    elif local and installed and a['model_used'] == config.model_name():                    # a check that ran with no engine saved ran on the model on this computer
        stored = config.model_name()
    if signed_in and allowed(USUAL_LOGIN):
        usual = USUAL_LOGIN
    else:
        fallbacks = [config.model_name()] if local and installed else []
        fallbacks += ['claude:' + cloud.CLAUDE_MODELS[0][0]] if cloud.available() else []
        if assigned:                                                                       # the licence names other readers: the first of them that can run
            fallbacks += [e['name'] for e in engines if e['ready'] and e['kind'] != 'rules']
        usual = next((n for n in fallbacks if allowed(n)), config.model_name() if local else 'claude:' + cloud.CLAUDE_MODELS[0][0])
    engine = stored or usual
    can_run = any(e['name'] == engine and e['ready'] for e in engines)
    name = next((e['label'] for e in engines if e['name'] == engine), engine_label(engine))
    note = ''
    if stored and not can_run:
        note = f'Your saved engine, {name}, is not connected or not in your plan. Choose another.'
    elif not stored and engine != USUAL_LOGIN:
        why = 'not in your plan' if signed_in else 'not signed in here' if cloud.login_available() else 'not available here'
        note = f'Claude login is {why}, so {name} is selected.' if can_run else f'Claude login is {why}. Choose an engine below.'
    along = None
    if local:                                                                              # without a model of its own the app says nothing about Ollama
        reader = alongside.reader_model(models)
        state = ('plan' if not allowed(config.model_name()) else 'ready' if reader else 'nomodel' if models or local_server_answers() else 'down')
        along = {'state': state, 'model': reader or '', 'want': a['ollama_alongside'] != 0, 'ollama': alongside.is_ollama(engine)}
    rank = {'login': 0, 'local': 1}
    return {'engine': engine, 'engine_locked': locked, 'usual_engine': usual, 'engine_note': note, 'along': along, 'picks': quick_picks(engines),
            'engine_rows': sorted(engines, key=lambda e: rank.get(e['kind'], 2))}


@app.post('/analysis/{aid}/check/new')
def check_new(aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', 'Wait for the current task to finish before starting a new check.')
    store.new_check(aid)
    return redirect(f'/analysis/{aid}/analytics')


@app.post('/analysis/{aid}/source/remove')
async def source_remove(aid: AnalysisId, request: Request):
    """Removes one added file, recording or pasted text from the analysis."""
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    where = f'/analysis/{aid}/workspace' if form.get('back') == 'workspace' else f'/analysis/{aid}/analytics'
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before removing messages.')
    label, kind = str(form.get('label', '')), str(form.get('kind', ''))
    n = store.remove_source(aid, label, kind)
    if not n:
        return redirect(where, 'That source was not found. It may already be removed.')
    return redirect(where, f'Removed {label}: {n:,} message{"" if n == 1 else "s"}. The results made from it were cleared; run the analysis again.')


EVALUATE = (('vibe', 'Vibe Check', 'How friendly the chat feels, out of 10'), ('sentiment', 'Sentiment', 'Friendly, neutral and unfriendly messages'),
            ('health', 'Health Score', 'One number, 0 to 100'), ('escalation', 'Heated language', 'Moments the mood heats up'), 
            ('empathy', 'Empathy', 'Care and understanding'), ('passive', 'Passive-aggressive', 'Digs and sarcasm'))
VIBE_PARTS, TONE_PARTS = {'vibe', 'sentiment'}, {'health', 'escalation', 'conflict', 'empathy', 'passive'}


@app.get('/analysis/{aid}/analytics', response_class=HTMLResponse)
def analytics_page(request: Request, aid: AnalysisId):
    """Setting up a new analysis on one page: the six choices of the check in a column, then Run Analysis."""
    a = store.get_analysis(aid)
    if not a or a['status'] == 'draft':
        return not_found()
    a = {**dict(a), 'skip_sources': ''}          # a new analysis reads every source that is loaded
    ctx = check_context(a, CHECK_LAST)
    volume_now = 'all' if a['check_volume'] == 0 else str(a['check_volume']) if a['check_volume'] else ('all' if ctx['volume'] >= ctx['units_n'] and ctx['units_n'] else str(ctx['volume']))
    listed, typed = workplace.split_channels(a['channel'])
    ctx.update(channels=workplace.CHANNELS, channels_on=listed + ([workplace.OTHER] if typed else []), channel_other=typed, discord_url=workplace.DISCORD_BOT_URL)
    ctx['volume_now'] = volume_now
    ctx['volume_options'] = [(str(v), f'{v:,} messages') for v in ctx['volumes']] + [('all', f'All messages ({ctx["units_n"]:,})' if ctx['units_n'] else 'All messages')]
    if ctx['custom']:
        ctx['volume_options'].insert(0, (str(ctx['custom']), f'{int(ctx["custom"]):,} messages'))
        ctx['volume_now'] = str(ctx['custom'])
    start, end = a['period_start'] or '', a['period_end'] or ''
    now, span = 'all', store.timestamp_span(aid, set())
    if start or end:
        now = 'custom'
        for key, _l, delta in PRESETS:
            if span and (start, end) == ((span[1] - delta).strftime('%Y-%m-%dT%H:%M'), span[1].strftime('%Y-%m-%dT%H:%M')):
                now = key
    ctx['period_now'] = now
    ctx['period_options'] = list(ANALYTICS_PERIODS) + ([('custom', 'Custom dates: ' + (ctx['period_text'] or 'saved'))] if ctx['period_now'] == 'custom' else [])
    ctx['busy'] = bool(store.active_job(aid))
    ctx['outside'] = cloud.is_cloud(forced_engine({**dict(a), 'engine': None}))
    ctx['evaluate'] = EVALUATE
    ctx['rec_folders'] = store.folder_tree(aid)
    ctx['ran_before'] = bool(store.latest_vibe(aid) or analysis.metrics_for(aid))      # a check was already made with these choices: every light starts green
    ctx['audience'] = audience_of(ctx['a'], ctx['ran_before'])
    ctx['sensitivity'] = ctx['audience']['level']
    ctx['mine'], ctx['written'] = envsetup.policies(ctx['a'])['items'], envsetup.setup(ctx['a'])      # step 3 shows the policies and the written rules
    return render(request, 'analytics.html', **ctx)


@app.post('/analysis/{aid}/analytics')
async def analytics_run(request: Request, aid: AnalysisId):
    """Run Analysis: saves every choice of the page, then starts the check like the last step of the old flow."""
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    here = f'/analysis/{aid}/analytics'
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', BUSY_SETTINGS)
    form = await request.form()
    fields = {}
    if form.getlist('channel'):      # where people talk and how messages come in are chosen under Source
        channel, error = workplace.pick_channels(form)
        if not error:
            fields['channel'] = channel
    if form.get('connection') in ('upload', 'live'):
        fields['connection'] = str(form.get('connection'))
    sens = str(form.get('vibe_sensitivity', ''))
    if sens not in pipeline.SENSITIVITIES:
        return redirect(here, 'Choose how sensitive the check should be.')
    fields['vibe_sensitivity'] = sens
    age, env = str(form.get('age_group', '')), str(form.get('env_type', ''))
    if age in {a[0] for a in workplace.AGES} and env in {e[0] for e in workplace.AUDIENCE_ENVS}:
        fields.update(age_group=age, env_type=env, sens_reason=' '.join(str(form.get('sens_reason', '')).split())[:300] if sens == 'low' else '')
    vol = str(form.get('volume', ''))
    typed = str(form.get('volume_custom', '')).strip().replace(',', '')
    skip, fields['skip_sources'] = set(), ''     # a new analysis reads every source that is loaded
    have = store.count_units(aid)
    if typed:
        top = min(config.max_units(), have) if have else config.max_units()
        low = min(workplace.VOLUME_MIN, top)
        if not (typed.isdigit() and low <= int(typed) <= top):
            return redirect(here, f'Type a whole number of messages from {low} to {top:,}: that is all this source has.' if have else f'Type a whole number of messages from {low} to {top:,}.')
        fields['check_volume'] = int(typed)
    elif vol == 'all':
        fields['check_volume'] = 0
    elif vol.isdigit() and workplace.VOLUME_MIN <= int(vol) <= config.max_units():
        fields['check_volume'] = int(vol)
    else:
        return redirect(here, 'Choose how many messages to read.')
    period = str(form.get('period', 'all'))
    day_from, day_to = str(form.get('period_start', '')).strip(), str(form.get('period_end', '')).strip()
    if day_from or day_to:
        try:
            d1, d2 = store.parse_day(day_from), store.parse_day(day_to)
        except ValueError:
            return redirect(here, 'Enter the start and the end as dates, or leave them blank.')
        start, end = utc_bound(d1, None, 0, False), utc_bound(d2, None, 0, True)
        if start and end and store.period_of({'period_start': start, 'period_end': end}) == (None, None):
            return redirect(here, 'The end cannot be before the start.')
        have_span = store.timestamp_span(aid, skip)
        if have_span:
            first, last = have_span[0].date(), have_span[1].date()
            if (d1 and d1 < first) or (d2 and d2 > last) or (d1 and d1 > last) or (d2 and d2 < first):
                return redirect(here, f'Choose dates from {first.strftime("%d %b %Y")} to {last.strftime("%d %b %Y")}: that is what this source covers.')
        fields.update(period_start=start, period_end=end, period_tz=0)
    elif period == 'all':
        fields.update(period_start='', period_end='', period_tz=None)
    elif period != 'custom':
        chosen = next((delta for key, _l, delta in PRESETS if key == period), None)
        span = store.timestamp_span(aid, skip)
        if chosen is None or span is None:
            return redirect(here, 'None of your messages has a readable date, so that time frame cannot be worked out. Choose all dates.')
        stamp = '%Y-%m-%dT%H:%M'
        fields.update(period_start=(span[1] - chosen).strftime(stamp), period_end=span[1].strftime(stamp), period_tz=0)
    engine = str(form.get('engine', '')).strip()
    if engine_locked():                                  # not research: whatever the form says
        engine = forced_engine(a)
    if not engine and form.get('engine_list'):          # the page lists the engines as radio buttons: none ticked means none was chosen, not "the model on this computer"
        return redirect(here, 'Choose an engine in the Engine window.')
    if not engine and not form.get('engine_list'):      # the Run step has no engine: the one set in Settings, else the usual one
        engine = forced_engine({**dict(a), 'engine': None})
    sent = False
    if rules.is_rules(engine):
        pass
    elif cloud.is_cloud(engine):
        if not cloud.known(engine):
            return redirect(here, engine_words('Choose an engine from the list.'))
        if not cloud.available(engine):
            return redirect(here, engine_words('Codex is not available here. Install it and sign in with ChatGPT, or choose another engine.' if cloud.is_codex(engine) else 'Claude Code is not available here. Install it and sign in, or choose another engine.' if cloud.is_login(engine)
                            else f'{cloud.provider(engine)} is not set up on this server. Choose another engine.'))
        if form.get('cloud_ok') != '1':
            return redirect(here, 'Tick the box to confirm that your messages may be sent to an outside AI service to be read.')
        sent = True
    else:
        if not config.local_model_enabled():
            return redirect(here, engine_words('This app runs without a model of its own. Choose a Claude engine.'))
        installed = [m['name'] for m in local_models()]
        if engine and engine != config.model_name() and engine not in installed:
            return redirect(here, engine_words('That engine is not downloaded on this computer. Choose one from the list.'))
    chosen = set(form.getlist('evaluate')) if form.get('evaluate_sent') else VIBE_PARTS | TONE_PARTS
    want_vibe, want_tones = bool(chosen & VIBE_PARTS), bool(chosen & TONE_PARTS)
    if not (want_vibe or want_tones):
        return redirect(here, 'Choose at least one thing to evaluate.')
    gate = licence_gate()
    offered = (config.local_model_enabled() and not alongside.is_ollama(engine)
               and (gate is None or licence.engine_allowed(gate.st.get('engine'), config.model_name())))
    if not research():
        along = 0
    elif offered and form.get('ollama_alongside') == '1':
        along = 1
    elif offered and form.get('ollama_shown'):
        along = 0
    elif offered and not form.get('engine') and store.setting('ollama_alongside') != '0' and alongside.reader_model(local_models()):
        along = 1
    else:                                               # not asked this time: an earlier "no" is kept
        along = 0 if a['ollama_alongside'] == 0 else None
    if 'run_folder' in form:                             # where the finished run is filed on the Database page
        name, pick = str(form.get('run_folder_name', '')).strip(), str(form.get('run_folder', ''))
        fields['run_folder'] = (store.add_folder(aid, name) if name else int(pick) if pick.isdigit() else 0)
    store.update_analysis(aid, engine=engine or None, cloud_ok=int(sent), ollama_alongside=along, **fields)          # the person's own choice is kept as chosen
    return start_job(aid, 'full' if want_vibe and want_tones else 'vibe' if want_vibe else 'tones')


@app.get('/analysis/{aid}/check/{step}', response_class=HTMLResponse)
def check_get(request: Request, aid: AnalysisId, step: int):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    if step == 1:                                                       # adding messages is part of the Analytics page now
        return redirect(f'/analysis/{aid}/analytics')
    if not 1 <= step <= CHECK_LAST:
        raise PageError(404, 'Step not found', f'There is no step {step}. A new check has steps 1 to {CHECK_LAST}.', back=(f'/analysis/{aid}/check/1', 'Go to step 1'))
    if step == CHECK_LAST and not research():          # the old last step lists engines: everyone else runs from Analytics
        return redirect(f'/analysis/{aid}/analytics')
    return render(request, 'check.html', **check_context(a, step))


BUSY_SETTINGS = 'Wait for the current task to finish before changing the check settings.'


def check_saved(aid, step, error='', **fields):
    if store.active_job(aid):                                     # a running task has already read its settings: a change now would say one thing and do another
        return redirect(f'/analysis/{aid}/workspace', BUSY_SETTINGS)
    if error:
        return redirect(f'/analysis/{aid}/check/{step}', error)
    store.update_analysis(aid, **fields)
    return redirect(f'/analysis/{aid}/check/{step + 1}')


@app.post('/analysis/{aid}/check/2')
async def check_volume(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    choice = str(form.get('volume', ''))
    if choice == 'all':
        return check_saved(aid, 2, check_volume=0)
    if choice.isdigit() and int(choice) in workplace.VOLUMES:
        return check_saved(aid, 2, check_volume=int(choice))
    if choice == 'custom':
        typed = str(form.get('volume_custom', '')).strip().replace(',', '')
        top = config.max_units()
        if typed.isdigit() and workplace.VOLUME_MIN <= int(typed) <= top:
            return check_saved(aid, 2, check_volume=int(typed))
        return check_saved(aid, 2, f'Type a whole number from {workplace.VOLUME_MIN} to {top:,}.')
    return check_saved(aid, 2, 'Choose how many messages to read.')


@app.post('/analysis/{aid}/check/3')
async def check_privacy(request: Request, aid: AnalysisId):
    """Step 3 only tells the person how names are kept private; there is nothing to choose, so it saves nothing and goes on."""
    if not store.get_analysis(aid):
        return not_found()
    return check_saved(aid, 3, '')


CLOCK = re.compile(r'([01]\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?')


def clock_of(value):
    """A time typed as HH:MM (a browser's time box), or None when blank. Raises ValueError for anything else."""
    text = str(value or '').strip()
    if not text:
        return None
    found = CLOCK.fullmatch(text)
    if not found:
        raise ValueError(text)
    return datetime.time(int(found.group(1)), int(found.group(2)))


def utc_bound(day, clock, offset, end):
    """One end of the review period as it is saved. `offset` is the browser's: minutes to add to local time to get UTC. A whole day typed in
    UTC stays a plain date; a time, or a day in another zone, becomes a minute in UTC."""
    if day is None:
        return ''
    if clock is None and not offset:
        return day.isoformat()
    local = datetime.datetime.combine(day, clock or (datetime.time(23, 59) if end else datetime.time.min))
    return (local + datetime.timedelta(minutes=offset)).strftime('%Y-%m-%dT%H:%M')


def period_form(a):
    """The saved period as the form shows it: the person's own day and time, from the zone it was typed in."""
    offset = a['period_tz'] or 0
    out = {}
    for key in ('start', 'end'):
        try:
            bound = store.parse_bound(a['period_' + key])
        except ValueError:
            bound = None
        if isinstance(bound, datetime.datetime):
            local = bound - datetime.timedelta(minutes=offset)
            out[key] = (local.date().isoformat(), f'{local:%H:%M}')
        else:
            out[key] = (bound.isoformat() if bound else '', '')
    return out


PRESETS = (('24h', 'Last 24 hours', datetime.timedelta(hours=24)), ('7d', 'Last 7 days', datetime.timedelta(days=7)),
           ('30d', 'Last 30 days', datetime.timedelta(days=30)), ('90d', 'Last 90 days', datetime.timedelta(days=90)))


ANALYTICS_PERIODS = (('all', 'All dates'),) + tuple((k, l) for k, l, _d in PRESETS)


@app.post('/analysis/{aid}/check/4')
async def check_period(request: Request, aid: AnalysisId):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    form = await request.form()
    if form.get('all_dates'):
        return check_saved(aid, 4, period_start='', period_end='', period_tz=None)
    offset = str(form.get('tz_offset', '0')).strip()
    offset = int(offset) if re.fullmatch(r'-?\d{1,4}', offset) and abs(int(offset)) <= 840 else 0
    chosen = next((delta for key, _label, delta in PRESETS if key == form.get('preset')), None)
    if chosen is not None:                                                                 # a quick choice counts back from the newest message, not from today
        span = store.timestamp_span(aid)
        if span is None:
            return check_saved(aid, 4, 'None of your messages has a readable date, so a quick choice cannot be worked out. Choose all dates.')
        stamp = '%Y-%m-%dT%H:%M'
        start, end = (span[1] - chosen).strftime(stamp), span[1].strftime(stamp)
    else:
        try:
            start_day, end_day = store.parse_day(form.get('period_start')), store.parse_day(form.get('period_end'))
        except ValueError:
            return check_saved(aid, 4, 'Enter the start and the end as dates, or choose all dates.')
        try:
            start_clock, end_clock = clock_of(form.get('period_start_time')), clock_of(form.get('period_end_time'))
        except ValueError:
            return check_saved(aid, 4, 'Enter each time as hours and minutes, for example 20:30, or leave it blank.')
        if (start_clock and not start_day) or (end_clock and not end_day):
            return check_saved(aid, 4, 'A time needs a date: choose the date it belongs to.')
        start, end = utc_bound(start_day, start_clock, offset, False), utc_bound(end_day, end_clock, offset, True)
        if start and end and store.period_of({'period_start': start, 'period_end': end}) == (None, None):
            return check_saved(aid, 4, 'The end cannot be before the start.')
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', BUSY_SETTINGS)
    changed = store.period_of(a) != store.period_of({'period_start': start, 'period_end': end})
    store.update_analysis(aid, period_start=start, period_end=end, period_tz=offset if start or end else None)
    if changed and report.has_results(analysis.metrics_for(aid), store.latest_vibe(aid)):
        return redirect(f'/analysis/{aid}/check/5', 'Time frame saved. Run the check again to apply it to the results you already have.')
    return redirect(f'/analysis/{aid}/check/5')


@app.post('/analysis/{aid}/check/5')
async def check_sensitivity(request: Request, aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    choice = str((await request.form()).get('vibe_sensitivity', ''))
    return check_saved(aid, 5, '' if choice in pipeline.SENSITIVITIES else 'Choose how sensitive the check should be.', vibe_sensitivity=choice)


@app.post('/analysis/{aid}/check/6')
async def check_run(request: Request, aid: AnalysisId):
    """The last step: saves the engine, fixes the volume if none was chosen, and starts the check."""
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    form = await request.form()
    engine = forced_engine(a) if engine_locked() else str(form.get('engine', '')).strip()
    sent = False
    if rules.is_rules(engine):
        pass                                                                       # word lists: no model to download, nothing to send
    elif cloud.is_cloud(engine):
        if not cloud.known(engine):
            return redirect(f'/analysis/{aid}/check/6', 'Choose an engine from the list.')
        if not cloud.available(engine):
            return redirect(f'/analysis/{aid}/check/6', engine_words('Codex is not available here. Install it and sign in with ChatGPT, or choose another engine.' if cloud.is_codex(engine) else 'Claude Code is not available here. Install it and sign in, or choose another engine.' if cloud.is_login(engine)
                            else f'{cloud.provider(engine)} is not set up on this server. Choose another engine.'))
        if form.get('cloud_ok') != '1':
            return redirect(f'/analysis/{aid}/check/6', 'Tick the box to confirm that your messages may be sent to an outside AI service to be read.')
        sent = True
    else:
        if not config.local_model_enabled():
            return redirect(f'/analysis/{aid}/check/6', engine_words('This app runs without a model of its own. Choose a Claude engine.'))
        installed = [m['name'] for m in local_models()]
        if engine and engine != config.model_name() and engine not in installed:
            return redirect(f'/analysis/{aid}/check/6', engine_words('That engine is not downloaded on this computer. Choose one from the list.'))
    store.update_analysis(aid, engine=engine if engine and engine != config.model_name() else None, cloud_ok=int(sent),
                          **({'check_volume': workplace.DEFAULT_VOLUME} if a['check_volume'] is None else {}))
    return start_job(aid, 'full')


@app.post('/analysis/{aid}/check/6/test-login')
def check_test_login(aid: AnalysisId):
    if not research():
        return redirect(f'/analysis/{aid}/analytics')
    """One tiny question to Claude Code, so a person can see at once whether their login works. No message of theirs is sent."""
    if not store.get_analysis(aid):
        return not_found()
    if not cloud.login_available():
        return redirect(f'/analysis/{aid}/check/6', 'Claude Code was not found on this computer, or this app is password-protected.')
    ok, said = cloud.login_test()
    return redirect(f'/analysis/{aid}/check/6', said)


@app.post('/analysis/{aid}/check/6/test-codex')
def check_test_codex(aid: AnalysisId):
    if not research():
        return redirect(f'/analysis/{aid}/analytics')
    """One tiny question to Codex, so a person can see at once whether their OpenAI login works. No message of theirs is sent."""
    if not store.get_analysis(aid):
        return not_found()
    if not cloud.codex_available():
        return redirect(f'/analysis/{aid}/check/6', 'Codex was not found on this computer, or this app is password-protected.')
    ok, said = cloud.codex_test()
    return redirect(f'/analysis/{aid}/check/6', said)


@app.post('/analysis/{aid}/add-link')
def add_link(aid: AnalysisId, links: str = Form(''), back: str = Form('')):
    """Reads the text of public web pages the person typed in, one link per line."""
    if not store.get_analysis(aid):
        return not_found()
    where = check_destination(aid, back)
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before editing evidence.')
    urls = [x.strip() for x in links.splitlines() if x.strip()][:linkfetch.MAX_LINKS]
    if not urls:
        return redirect(where, 'Paste a web address first.')
    added, problems = 0, []
    for url in urls:
        shown = url if len(url) <= 60 else url[:57] + '…'
        try:
            host, lines = linkfetch.fetch_lines(url)
        except linkfetch.LinkError as e:
            problems.append(f'{shown}: {e}')
            continue
        units = ingest.units_from_text('\n'.join(lines), host, mode='lines', clean=False)
        stored = store.add_upload(aid, host, units, hashlib.sha256(('link:' + url).encode()).hexdigest()) if units else 0
        if stored is None:
            problems.append(f'{shown}: {REPEATED_FILE.replace("file", "link")}')
        else:
            added += stored
    return redirect(where, upload_message(added, problems))


def seconds_of(value):
    """A number of seconds from 0 to 6 hours, or None."""
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return round(n, 1) if 0 <= n <= 6 * 3600 else None


def voice_units(phrases, name: str, recorded: str = '', seconds=None) -> list:
    """The messages of one recording. Each phrase is text, or {text, start, end, speaker} (seconds from the start of the recording, speaker 1, 2, ...).
    A phrase that says when it was spoken gets a time: the recording's own clock (when it ended, as the device wrote it) minus its length plus the
    phrase's start. A phrase that names a speaker gets 'Speaker N' as its writer. Both are optional: plain text still works."""
    begin = None
    try:
        ended = datetime.datetime.strptime(recorded[:19].replace('T', ' '), '%Y-%m-%d %H:%M:%S')
        length = float(seconds) if seconds is not None else 0.0
        if datetime.datetime(2000, 1, 1) <= ended <= datetime.datetime.now() + datetime.timedelta(days=2) and 0 <= length <= 6 * 3600:
            begin = ended - datetime.timedelta(seconds=length)
    except (ValueError, TypeError):
        pass
    units, room = [], ingest.MAX_TEXT_CHARS
    for phrase in phrases:
        data = phrase if isinstance(phrase, dict) else {'text': phrase}
        text = ' '.join(str(data.get('text') or '').split())[:room]
        if not text:
            continue
        room -= len(text) + 1
        when = None
        try:
            when = (begin + datetime.timedelta(seconds=max(0.0, float(data.get('start')))) ).strftime('%Y-%m-%d %H:%M:%S') if begin and data.get('start') is not None else None
        except (ValueError, TypeError, OverflowError):
            when = None
        who = data.get('speaker')
        speaker = f'Speaker {int(who)}' if isinstance(who, (int, float)) and not isinstance(who, bool) and 1 <= int(who) <= 12 else None
        for unit in ingest.units_from_text(text, name, timestamp=when, mode='lines', clean=False):
            unit['sender'] = speaker
            unit['offset'], unit['speaker_n'] = seconds_of(data.get('start')), int(who) if speaker else None      # for the kept transcript
            units.append(unit)
        if room <= 0:
            break
    return units


@app.post('/analysis/{aid}/add-transcript')
def add_transcript(aid: AnalysisId, items: str = Form(''), back: str = Form('')):
    """Stores text that the person's own browser made from a recording (Whisper runs in the page; the recording itself is never sent). The page
    sends, for each recording, its name, the SHA-256 of its bytes (so the same recording is not added twice) and the sentences."""
    if not store.get_analysis(aid):
        return not_found()
    where = check_destination(aid, back)
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before editing evidence.')
    try:
        listed = json.loads(items)
    except ValueError:
        listed = None
    if not isinstance(listed, list) or not listed or len(listed) > config.MAX_UPLOAD_FILES:
        return redirect(where, 'Choose a recording to transcribe.')
    added, problems = 0, []
    for item in listed:
        if not isinstance(item, dict):
            continue
        name = file_label(str(item.get('name') or 'Recording'))
        digest = str(item.get('digest') or '').lower()
        sentences = item.get('sentences')
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or not isinstance(sentences, list):
            problems.append(f'{name}: could not be read')
            continue
        if store.has_upload(aid, digest):
            problems.append(f'{name}: {REPEATED_FILE}')
            continue
        units = voice_units(sentences, name, str(item.get('recorded') or ''), item.get('seconds'))
        if not units:
            problems.append(f'{name}: no speech was found')
            continue
        added += store.add_upload(aid, name, units, digest) or 0
    return redirect(where, upload_message(added, problems))


# ---- recordings kept in the app ---------------------------------------------------------------
AUDIO_MIME = re.compile(r'(?:audio|video)/[a-z0-9.+-]{1,30}')


def run_again(aid) -> str:
    """After new messages: starts the check again with the choices already saved, when one was made before. A paid or outside service is never
    sent anything on its own. Returns the sentence that tells the person what happens to the new messages."""
    a = store.get_analysis(aid)
    later = 'Press Go to include it in the results.'
    if not (store.latest_vibe(aid) or analysis.metrics_for(aid)) or store.active_job(aid):
        return later
    gate = licence_gate()
    if (gate is not None and not gate.allows('analysis')) or (a['engine'] and cloud.is_cloud(a['engine'])):
        return later
    start_job(aid, 'full')
    return 'The analysis is running again with it now.' if store.active_job(aid) else later


def into_check(aid, rec) -> str:
    """Puts the messages of a kept recording into the check and says what happens next."""
    if not rec['lines']:
        return 'No speech was found in it, so there is nothing to analyze.'
    phrases = [{'text': text, 'start': start, 'speaker': who} for start, who, text in rec['lines']]
    units = voice_units(phrases, rec['name'], rec['recorded'] or '', rec['seconds'])
    if not store.add_upload(aid, rec['name'], units, rec['digest']):
        return 'It is already in the analysis.' if recordings.in_analysis(aid, rec['name']) else 'It was not added to the analysis: there is no room for more messages.'
    store.move_source(aid, rec['name'], rec['folder_id'])
    period = store.period_of(store.get_analysis(aid))
    if any(period) and any(store.outside_period(u['timestamp'], period) for u in units):
        return 'It is dated outside the time frame you chose, so a check leaves it out. Choose All dates to include it.'
    return run_again(aid)


def recording_folder(aid, folder_id: str):
    """The folder a recording goes into. "recordings" is the top folder named Recordings, made the first time it is needed."""
    rows = store.folder_rows(aid)
    if folder_id == 'recordings':
        home = next((r['id'] for r in rows if r['name'] == 'Recordings' and not r['parent_id']), None)
        return home or store.add_folder(aid, 'Recordings')
    return int(folder_id) if folder_id.isdigit() and int(folder_id) in {r['id'] for r in rows} else None


@app.post('/analysis/{aid}/recordings')
def recording_save(aid: AnalysisId, sentences: str = Form('[]'), name: str = Form(''), folder_id: str = Form(''), recorded: str = Form(''),
                   seconds: str = Form(''), digest: str = Form(''), audio: UploadFile = File(None)):
    """Keeps one recording in the app (its sound, name, folder and transcript) and adds its messages to the check. Answers the page's script with JSON."""
    if not store.get_analysis(aid):
        return JSONResponse({'error': 'That environment was not found.'}, status_code=404)
    try:
        listed = json.loads(sentences)
    except ValueError:
        listed = None
    digest = digest.lower()
    if not isinstance(listed, list) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        return JSONResponse({'error': 'The recording could not be read.'}, status_code=400)
    old = recordings.find(aid, digest)
    if old:
        url = f'/analysis/{aid}/recordings/{old["id"]}'
        return JSONResponse({'name': old['name'], 'url': url, 'next': url, 'note': 'This recording is already saved.'})
    folder = recording_folder(aid, folder_id)
    title = recordings.unique_name(aid, file_label(name.strip() or 'Recording'))
    sound = audio.file.read(recordings.MAX_AUDIO_BYTES + 1) if audio is not None else b''
    mime = (audio.content_type or '').split(';')[0].strip().lower() if audio is not None else ''
    kept = bool(sound) and recordings.room_for(len(sound))
    length = seconds_of(seconds)
    units = voice_units(listed, title, recorded, length)
    lines = [[u.get('offset'), u.get('speaker_n'), u['text']] for u in (confidential.protect(units) if units else [])]
    rid = recordings.save(aid, title, folder, recorded[:19], length, mime if AUDIO_MIME.fullmatch(mime) else 'audio/webm', sound if kept else None, digest, lines)
    note = [f'Saved "{title}".']
    if not kept:
        note.append('Only the text was kept, not the sound (too large, or the workspace is full).')
    if store.active_job(aid):
        note.append('A check is running, so add it to the analysis from the recording when that has finished.')
    else:
        note.append(into_check(aid, recordings.get(aid, rid)))
    text = ' '.join(note)
    answer = JSONResponse({'name': title, 'url': f'/analysis/{aid}/recordings/{rid}',
                           'next': f'/analysis/{aid}/workspace' if store.active_job(aid) else f'/analysis/{aid}/analytics?step=2', 'note': text})
    answer.set_cookie('flash', quote(text), max_age=60, httponly=True, samesite='lax')
    return answer


def clock_text(value) -> str:
    n = int(value or 0)
    return (f'{n // 3600}:' if n >= 3600 else '') + f'{n // 60 % 60:02d}:{n % 60:02d}'


@app.get('/analysis/{aid}/recordings/{rid}', response_class=HTMLResponse)
def recording_page(request: Request, aid: AnalysisId, rid: int):
    a, rec = store.get_analysis(aid), recordings.get(aid, rid)
    if not a or not rec:
        return not_found()
    return render(request, 'recording.html', a=a, rec=rec, busy=bool(store.active_job(aid)), length=clock_text(rec['seconds']),
                  included=recordings.in_analysis(aid, rec['name']), folders=store.folder_tree(aid),
                  lines=[{'at': clock_text(start) if start is not None else '', 'who': who, 'text': text} for start, who, text in rec['lines']])


@app.get('/analysis/{aid}/recordings/{rid}/audio')
def recording_audio(request: Request, aid: AnalysisId, rid: int):
    """The kept sound. Answers a byte range too: Safari and iPhones play nothing without it."""
    found = recordings.audio(aid, rid) if store.get_analysis(aid) else None
    if not found:
        return Response(status_code=404)
    data, mime = found
    headers = {'Accept-Ranges': 'bytes', 'Cache-Control': 'no-store'}
    asked = re.fullmatch(r'bytes=(\d*)-(\d*)', request.headers.get('range', ''))
    if asked and any(asked.groups()):
        first, last = asked.groups()
        start = int(first) if first else max(0, len(data) - int(last))
        end = min(int(last), len(data) - 1) if first and last else len(data) - 1
        if start > end:
            return Response(status_code=416, headers={'Content-Range': f'bytes */{len(data)}'})
        headers['Content-Range'] = f'bytes {start}-{end}/{len(data)}'
        return Response(data[start:end + 1], status_code=206, media_type=mime, headers=headers)
    return Response(data, media_type=mime, headers=headers)


@app.post('/analysis/{aid}/recordings/{rid}/edit')
def recording_edit(aid: AnalysisId, rid: int, name: str = Form(''), folder_id: str = Form('')):
    rec = recordings.get(aid, rid) if store.get_analysis(aid) else None
    if not rec:
        return not_found()
    here = f'/analysis/{aid}/recordings/{rid}'
    if store.active_job(aid):
        return redirect(here, 'Wait for the current task to finish before changing the recording.')
    if name.strip() and file_label(name.strip()) != rec['name']:
        recordings.rename(aid, rid, file_label(name.strip()))
    recordings.move(aid, rid, recording_folder(aid, folder_id))
    return redirect(here, 'Saved.')


@app.post('/analysis/{aid}/recordings/{rid}/include')
def recording_include(aid: AnalysisId, rid: int, to: str = Form('')):
    rec = recordings.get(aid, rid) if store.get_analysis(aid) else None
    if not rec:
        return not_found()
    here = f'/analysis/{aid}/recordings/{rid}'
    if store.active_job(aid):
        return redirect(here, 'Wait for the current task to finish before adding it.')
    said = into_check(aid, rec)
    if to == 'analytics' and recordings.in_analysis(aid, rec['name']):      # "Send to analytics" on the Live page goes on there
        return redirect(f'/analysis/{aid}/analytics', said)
    return redirect(here, said)


@app.post('/analysis/{aid}/recordings/{rid}/delete')
def recording_delete(aid: AnalysisId, rid: int, to: str = Form('')):
    rec = recordings.get(aid, rid) if store.get_analysis(aid) else None
    if not rec:
        return not_found()
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/recordings/{rid}', 'Wait for the current task to finish before deleting it.')
    recordings.delete(aid, rid)
    return redirect('/soon/live' if to == 'live' else f'/database?open={aid}', f'Deleted "{rec["name"]}".')


@app.get('/whisper-models/{path:path}')
def whisper_model_file(path: str):
    """A file of the browser speech models, fetched from Hugging Face the first time anyone asks and kept next to the data."""
    found = whisper_models.get(path) if whisper_models.wanted(path) else None
    if found is None:
        return Response(status_code=404)
    return FileResponse(found, headers={'Cache-Control': 'public, max-age=31536000, immutable'})


@app.get('/text-data/{name}')
def text_data_file(name: str):
    """A language file of the browser's text reader (screenshots), fetched the first time anyone asks and kept next to the data."""
    found = text_data.get(name) if text_data.wanted(name) else None
    if found is None:
        return Response(status_code=404)
    return FileResponse(found, media_type='application/octet-stream', headers={'Cache-Control': 'public, max-age=31536000, immutable'})


@app.post('/analysis/{aid}/add-voice')
def add_voice(aid: AnalysisId, files: List[UploadFile] = File(default=[]), back: str = Form('')):
    """Turns recordings into text on this computer, then stores the text like any other message."""
    if not store.get_analysis(aid):
        return not_found()
    where = check_destination(aid, back)
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before editing evidence.')
    added, problems = 0, []
    for f in files:
        if not (f.filename or '').strip():
            continue
        name = file_label(f.filename)
        ext = Path(name).suffix.lower()
        if ext not in voice.AUDIO_EXTENSIONS:
            problems.append(f'{name}: unsupported type (use {", ".join(voice.AUDIO_EXTENSIONS)})')
            continue
        data = f.file.read(config.MAX_UPLOAD_BYTES + 1)
        if not data or len(data) > config.MAX_UPLOAD_BYTES:
            problems.append(f'{name}: ' + ('the file is empty' if not data else f'larger than {config.MAX_UPLOAD_BYTES // 1_000_000} MB'))
            continue
        digest = hashlib.sha256(data).hexdigest()
        if store.has_upload(aid, digest):
            problems.append(f'{name}: {REPEATED_FILE}')
            continue
        with tempfile.NamedTemporaryFile(dir=config.upload_dir(), prefix=config.UPLOAD_PREFIX, suffix=ext, delete=False) as tmp:
            tmp.write(data)
        try:
            sentences = voice.transcribe(tmp.name)
        except voice.VoiceUnavailable as e:
            Path(tmp.name).unlink(missing_ok=True)
            return redirect(where, str(e))
        except Exception as e:
            log.warning('could not transcribe %s: %s: %s', name, type(e).__name__, e)
            problems.append(f'{name}: could not be turned into text; it may be damaged or not really audio')
            continue
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        spoken = [{'text': str(x), 'start': getattr(x, 'start', None), 'speaker': getattr(x, 'speaker', None)} for x in sentences]
        length = max([getattr(x, 'end', None) or 0 for x in sentences] or [0])
        units = voice_units(spoken, name, datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), length)        # this device has no file date: the recording is taken to end now
        if not units:
            problems.append(f'{name}: no speech was found')
            continue
        stored = store.add_upload(aid, name, units, digest)
        added += stored or 0
    return redirect(where, upload_message(added, problems))


async def read_paste(request: Request):
    """Reads the paste form: (text, role), or None when the post is larger than a file may be (MAX_UPLOAD_BYTES). Starlette refuses one
    form field over 1 MB with a bare JSON 400 (a browser's ordinary post included, from version 1.4), which cost the user the page and
    the paste; so the parser is given the file limit, and a post that declares more is refused here for the route to answer with a note.
    A post with no declared length (chunked, so not a browser's) is left to the parser, which refuses a field over the same limit.
    The form is read by hand because FastAPI reads Form(...) parameters with the default limit before any dependency runs, and in a
    dependency so that add_text stays a plain `def` and its database work runs in a worker thread."""
    limit = config.MAX_UPLOAD_BYTES
    declared = request.headers.get('content-length', '')
    if declared.isdecimal() and int(declared) > limit:                              # a post within the limit holds no field the parser would refuse
        return None
    async with request.form(max_part_size=limit) as form:
        text, role, back, name = form.get('raw_text'), form.get('actor_role'), form.get('back'), form.get('source_name')
    name = ' '.join(name.split())[:60] if isinstance(name, str) else ''
    return ((text if isinstance(text, str) else ''), (role if isinstance(role, str) and role else 'SUBJECT'),   # an empty role is no role, as with Form(...)
            back if isinstance(back, str) else '', name or 'Pasted text')


@app.post('/analysis/{aid}/add-text')
def add_text(aid: AnalysisId, paste=Depends(read_paste)):
    if not store.get_analysis(aid):
        return not_found()
    if paste is None:
        return redirect(f'/analysis/{aid}/workspace', 'That paste is too large. Save it as a .txt file and add it with File.')
    raw_text, actor_role, back, source_name = paste
    where = check_destination(aid, back)
    if actor_role not in ('SUBJECT', 'AUDIENCE'):
        return HTMLResponse('Choose whose words these are.', status_code=400)
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before editing evidence.')
    units = ingest.units_from_text(raw_text, source_name, role=actor_role, mode='lines', clean=False)
    if not units:
        return redirect(where, 'Paste at least one communication unit.')
    added = store.add_units(aid, units, 'PASTE')
    limit = config.max_units()
    if not added:
        message = f'Nothing was added: this analysis already holds its limit of {limit:,} communication units.'
    elif added < len(units):
        message = f'Added {added:,} of {unit_total(units)} communication units (limit {limit:,} per analysis).'
    else:
        message = f'Added {added:,} communication unit{"" if added == 1 else "s"}.'
    cut = f' Only the first {ingest.MAX_TEXT_CHARS:,} characters were read.' if len(raw_text) > ingest.MAX_TEXT_CHARS else ''
    return redirect(where, message + cut)


@app.post('/analysis/{aid}/upload')
def upload(aid: AnalysisId, files: List[UploadFile] = File(default=[]), back: str = Form('')):
    if not store.get_analysis(aid):
        return not_found()
    where = check_destination(aid, back)
    if store.active_job(aid):
        return redirect(where, 'Wait for the current task to finish before editing evidence.')
    added, problems = ingest_files(aid, files)
    return redirect(where, upload_message(added, problems))


@app.post('/analysis/{aid}/raw-csv')
def raw_csv(aid: AnalysisId, raw_csv: UploadFile = File(...)):
    """The original single-CSV import, kept so existing links and scripts continue to work."""
    return upload(aid, [raw_csv], '')


def cleared_message(units, had_results):
    """Says what a clear removed, so the page never leaves the user guessing whether the report went too."""
    if not units:
        return 'There was no evidence to delete.'
    gone = f'{units:,} communication unit{"" if units == 1 else "s"}'
    if had_results:
        gone += ' and results built from them (ratings, guidance, Vibe Check, report, PDF and CSV)'
    return f'Deleted {gone}. The analysis details and the numbers of earlier checks (scores and counts, never messages, names or file names) are kept, so trends survive a re-upload.'


@app.post('/analysis/{aid}/clear-units')
def clear_units(aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    if store.active_job(aid):
        return redirect(f'/analysis/{aid}/workspace', 'Wait for the current task to finish before clearing evidence.')
    units, had_results = store.count_units(aid), report.has_results(analysis.metrics_for(aid), store.latest_vibe(aid))
    store.clear_evidence(aid)
    return redirect(f'/analysis/{aid}/workspace', cleared_message(units, had_results))


from progress import describe as progress_of      # noqa: E402  steps and percentage of a running task, for the progress window


# ---- background tasks ------------------------------------------------------------------
WORKER = ThreadPoolExecutor(max_workers=1)    # one model call at a time on a small instance
JOB_LOCK = threading.Lock()


def licence_gate():
    """The licence of the visit that is being served, or None (no master set, or no visit)."""
    if not licence.enabled():
        return None
    return CURRENT_GATE.get()


def start_job(aid, kind):
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    destination = f'/analysis/{aid}/workspace'
    if engine_locked() and a['engine']:                                 # a choice made earlier is not this person's to keep
        usual = forced_engine(a)
        if usual != a['engine'] and (a['cloud_ok'] or not cloud.is_cloud(usual)):
            store.update_analysis(aid, engine=usual)
            a = store.get_analysis(aid)
    if not store.count_units(aid):
        return redirect(destination, 'Add some communication to analyze first.')
    period = store.period_coverage(a)
    if period and not period['kept']:
        return redirect(destination, f'All {period["total"]:,} communication units are dated outside the review period '
                                     f'({report.period_span(period)}). Change the time frame in the New check, or choose all dates.')
    if rules.is_rules(a['engine']):
        pass                                                                                   # word lists need nothing to be ready
    elif cloud.is_cloud(a['engine']):
        if not cloud.available(a['engine']):
            return redirect(destination, engine_words('That engine is not available here, so it cannot run. Choose another engine.'))
    elif not local_model_ready(a['engine']):
        return redirect(destination, 'The model is still preparing. Please retry shortly.')
    gate = licence_gate()
    if gate is not None:
        wanted = gate.st.get('engine')
        if not licence.engine_allowed(wanted, a['engine']):
            return redirect(f'/analysis/{aid}/analytics?step=4', 'Press Go to run the analysis again.' if not research() else 'Your plan does not include the engine set in Settings. Choose another there.')
    with JOB_LOCK:
        if store.active_job(aid):
            return redirect(destination, 'A task is already in progress.')
        if store.count_active_jobs() >= MAX_QUEUED_JOBS:
            return redirect(destination, 'The queue is full. Please try again shortly.')
        if gate is not None:                                                                       # one analysis is counted with the master: a number and a reference, nothing else
            code, answer = licence.use(gate.token, f'{aid}-{int(time.time())}')
            if code == 402:
                gate.st = {**gate.st, **{k: v for k, v in answer.items() if k in ('state', 'reason', 'message', 'used', 'remaining', 'limits')}}
                return redirect(destination, 'Your analysis limit for this period is used up. Contact the Felixa team to continue.')
            if code not in (200, 0):
                return redirect(destination, 'Your access could not be checked. Open your workspace again.')
        jid = store.create_job(aid, kind)
    ollama_ok = gate is None or licence.engine_allowed(gate.st.get('engine'), config.model_name())
    WORKER.submit(contextvars.copy_context().run, run_counted, jid, aid, kind, ollama_ok, gate.token if gate is not None else '')       # the job works on the same visit's workspace
    return redirect(destination)


def run_counted(jid, aid, kind, ollama_ok, token):
    """Runs a check and, when it finished, tells the master what it used of the server's keys (a failed or cancelled one is not billed)."""
    with cloud.metered() as used:
        pipeline.run_job(jid, aid, kind, None, ollama_ok)
    if used and (store.job(jid) or {}).get('status') == 'complete':
        licence.report_usage(token, used)


def remember_sensitivity(aid, value):
    if value in pipeline.SENSITIVITIES:
        store.update_analysis(aid, vibe_sensitivity=value)


@app.post('/analysis/{aid}/run-ai')
def run_ai(aid: AnalysisId, vibe_sensitivity: Optional[str] = Form(None)):
    if not store.get_analysis(aid):
        return not_found()
    remember_sensitivity(aid, vibe_sensitivity)
    return start_job(aid, 'full')


@app.post('/analysis/{aid}/run-vibe')
def run_vibe(aid: AnalysisId, vibe_sensitivity: Optional[str] = Form(None)):
    if not store.get_analysis(aid):
        return not_found()
    remember_sensitivity(aid, vibe_sensitivity)
    return start_job(aid, 'vibe')


@app.post('/analysis/{aid}/cancel')
def cancel(aid: AnalysisId):
    if not store.get_analysis(aid):
        return not_found()
    if store.request_cancel(aid):
        return redirect(f'/analysis/{aid}/workspace', 'Cancelling. The task stops once the model call in progress has finished.')
    return redirect(f'/analysis/{aid}/workspace', 'There is no task to cancel.')


@app.get('/analysis/{aid}/job')
def job_status(aid: AnalysisId):
    job = store.latest_job(aid)
    if job:
        job.pop('result', None)
        a = store.get_analysis(aid)
        job['progress'] = progress_of(job)
        job = plain_job(job)
    return JSONResponse(job or {})


@app.get('/analysis/{aid}/share.json')
def share_json(aid: AnalysisId):
    """The messages of one check, for the device to send to the Felixa team when the person taps Share (see static/share.js). Nothing is kept here."""
    if not store.get_analysis(aid):
        return not_found()
    units = store.units_for(aid, in_period=True)[:20000]
    return JSONResponse({'messages': [{'who': str(u.get('sender') or 'speaker')[:80], 'text': str(u['text'])[:4000], 'at': str(u.get('timestamp') or '')} for u in units]},
                        headers={'Cache-Control': 'no-store'})


# ---- reports ---------------------------------------------------------------------------
@app.get('/analysis/{aid}/report', response_class=HTMLResponse)
def report_page(request: Request, aid: AnalysisId):
    built = report.build(aid)
    if built and not built['has_results']:          # nothing analysed yet: the Results page says so and leads to the first analysis
        return redirect(f'/analysis/{aid}/results')
    ctx = report_context(aid, 'report')
    return render(request, 'report.html', **ctx, **run_extras(aid))


def track_views(ms, only=None, de=None, black=None, green=None, conflict=True):
    """What the Track tab and its pages draw: for each of Escalation, Conflict and Empathy the headline numbers, the flags and a figure; and the three together."""
    if not track.available(ms):
        return None
    m = ms['m']
    out = {'cards': [], 'compare': vibe_check.figure(lambda w: bei_charts.track_compare(m['stretches'], width=w, deescalation=de, black=black, green=green, conflict=conflict)), 'de': bool(de and len(de) == len(m['stretches'])), 'link': track.link(m), 'link_trends': track.link(m, ('escalation',)), 'k': len(m['stretches']), 'early': not m['verdicts']}
    for key in track.KEYS:
        if only and key != only:
            continue
        flags = track.flags_for(m, key)
        c = track.card(m, key)
        c['figure'] = vibe_check.figure(lambda w, k=key, f=flags: bei_charts.track_chart(k, track.NAMES[k], m['stretches'], f, width=w, black=black))
        c['events'] = track.events(m, key)
        c['summary'] = track.summary(m, key)
        out['cards'].append(c)
    return out


RESULT_SCREENS = {'vibe': ('Vibe Check', 'users'), 'health': ('Health Score', 'pulse'), 'sentiment': ('Sentiment', 'chart'), 'passive': ('Passive-aggressive', 'chat'),
                  'alerts': ('Badges & Alerts', 'shield'), 'questions': ('Insights', 'check')}


def screens_with_results(ctx) -> dict:
    """Which results screens this check has something for."""
    vibe_ok = bool(ctx.get('vibe') and ctx['vibe'].get('status') == 'ok')
    ms = ctx.get('measures')
    return {'vibe': vibe_ok, 'health': bool(ms), 'sentiment': vibe_ok or bool(ctx.get('metrics')), 'passive': bool(ms), 'alerts': bool(ms), 'questions': bool(ctx.get('answers') or ctx.get('guidance'))}


TRACK_VIEWS = ('trends', 'escalation', 'conflict', 'empathy', 'deescalation', 'safety', 'incident')


def track_nav(aid, current):
    """The view buttons of the Track page: one page, one button for each way of looking at the chat. (key, label, href, current?)"""
    items = [('escalation', 'Heated language'), ('empathy', 'Empathy')]
    out = [(k, label, f'/analysis/{aid}/track/{k}', current == k) for k, label in items]
    if safety_module.AVAILABLE:
        out.append(('safety', 'High Risk', f'/analysis/{aid}/safety', current == 'safety'))
    return out


def results_nav(aid, ctx, current):
    """The row of screens along the top of every results screen: only the ones this check has something for. (key, label, icon, href, current?)"""
    ms = ctx.get('measures')
    has = screens_with_results(ctx)
    out = []
    for key in ('health',):
        if has[key]:
            out.append((key, RESULT_SCREENS[key][0], RESULT_SCREENS[key][1], f'/analysis/{aid}/results/{key}', current == key))
    for key in ('alerts',):
        if has[key]:
            out.append((key, RESULT_SCREENS[key][0], RESULT_SCREENS[key][1], f'/analysis/{aid}/results/{key}', current == key))
    return out


def results_context(aid, what='page of results'):
    ctx = report_context(aid, what)
    ctx['track_view'] = track_views(ctx['measures'], de=deescalation.series(ctx['measures']['m'], store.rated_text_units(aid)), black=safety_module.part_counts(len(ctx['measures']['m']['stretches']), store.rated_text_units(aid), safety_module.flagged_uids(aid)), green=incidents.calm_parts(len(ctx['measures']['m']['stretches']), store.rated_text_units(aid))) if ctx.get('measures') else None
    return ctx


@app.get('/analysis/{aid}/results', response_class=HTMLResponse)
def results_page(request: Request, aid: AnalysisId):
    """The results of a workplace: the headline of each kind of result as a card. Each card opens its own screen."""
    a = store.get_analysis(aid)
    if not a or a['status'] == 'draft':
        return not_found()
    home = home_view(aid)
    if home and home.get('empty'):                 # nothing analysed yet: the same cards, empty, and the way to the first analysis
        return render(request, 'results.html', home=home, rid=aid, aid=aid, a=a, rnav=[], assets='', flagged_n=0, answers_n=0, units_n=store.count_units(aid))
    ctx = results_context(aid)
    flagged_n = len((ctx['vibe'] or {}).get('flagged') or []) if ctx.get('vibe') and ctx['vibe'].get('status') == 'ok' else 0
    return render(request, 'results.html', home=home, rid=aid, flagged_n=flagged_n, answers_n=len(ctx.get('answers') or []), rnav=results_nav(aid, ctx, 'overview'), scope=store.scope(aid), **ctx, **run_extras(aid, a))


@app.get('/analysis/{aid}/results/{screen}', response_class=HTMLResponse)
def results_screen(request: Request, aid: AnalysisId, screen: str, compare: str = 'previous', view: str = 'overview'):
    """One kind of result on a screen of its own."""
    if screen not in RESULT_SCREENS:
        not_found()
    if screen == 'passive':                                       # Passive-aggressive is a view of Sentiment now
        return RedirectResponse(f'/analysis/{aid}/results/sentiment?view=passive', 303)
    ctx = results_context(aid, f'{RESULT_SCREENS[screen][0]} screen')
    nav = results_nav(aid, ctx, screen)
    if not screens_with_results(ctx).get(screen):
        raise PageError(404, 'Nothing here yet', f'This check has no {RESULT_SCREENS[screen][0]} result.', back=(f'/analysis/{aid}/results', 'Back to the results'))
    act = None
    if screen == 'alerts' and ctx.get('measures'):
        act = actview.build(ctx, compare)
    extra = {}
    if screen == 'sentiment':
        view = view if view in ('overview', 'phases', 'passive') else 'overview'
        if view == 'passive' and not ctx.get('measures'):
            view = 'overview'
        extra['sview'] = view
        if view == 'phases':
            ph = sentiment_phases.build(store.rated_text_units(aid))
            extra['ph'] = ph
            extra['ph_cat_figure'] = vibe_check.figure(lambda w: bei_charts.phase_chart(ph['categories'], title='Escalation and deescalation by family', width=w)) if ph['any'] else ''
            extra['ph_attr_figure'] = vibe_check.figure(lambda w: bei_charts.phase_chart(ph['attributes'], title='Escalation and deescalation by tone', width=w)) if ph['any'] else ''
    return render(request, 'screen.html', screen=screen, title=RESULT_SCREENS[screen][0], act=act, rnav=nav, scope=store.scope(aid), **extra, **ctx)


@app.get('/analysis/{aid}/incident/{n}', response_class=HTMLResponse)
def incident_page(request: Request, aid: AnalysisId, n: int, step: int = incidents.DEFAULT_STEP, gap: int = incidents.DEFAULT_GAP, src: str = 'escalation'):
    """One incident taken apart: when it started, when it turned into conflict, every message in it, and a chart at the resolution asked for."""
    ctx = report_context(aid, 'incident')
    found = incidents.find(store.rated_text_units(aid), gap)
    item = next((x for x in found if x['n'] == n), None)
    if not item:
        raise PageError(404, 'No such incident', 'This chat has no incident with that number at this setting.', back=(f'/analysis/{aid}/track/escalation', 'Back to Escalation'))
    step = step if step in incidents.STEPS else incidents.DEFAULT_STEP
    if not item['timed']:
        step = 0
    flagged = safety_module.flagged_uids(aid)
    by_uid = high_risk.annotate(aid, found)
    bars = incidents.bins(item, step, flagged, by_uid)
    lane = high_risk.lane(bars)
    tones = incidents.tone_lane(bars)
    figure = vibe_check.figure(lambda w: bei_charts.incident_chart(bars, width=w, lane=lane, tones=tones))
    nav = results_nav(aid, ctx, 'incident') if ctx.get('measures') else []
    back = {'safety': (f'/analysis/{aid}/safety', 'High Risk')}.get(src, (f'/analysis/{aid}/track/escalation?gap={gap}', 'Escalation'))
    return render(request, 'incident.html', back=back, src=src, item=item, found=found, flagged=flagged, by_uid=by_uid, lane=lane, figure=figure, step=step, gap=gap, steps=[(s, incidents.step_label(s)) for s in incidents.STEPS], step_label=incidents.step_label(step),
                  rnav=nav, **ctx)


@app.get('/analysis/{aid}/safety', response_class=HTMLResponse)
def safety_page(request: Request, aid: AnalysisId, view: str = 'incident', tf: str = '60', sub: str = 'totals'):
    """The Safety module: what the FBSI detectors keep for a person to read. Held, never live; questions, never verdicts."""
    ctx = report_context(aid, 'safety')
    if not safety_module.AVAILABLE:
        raise PageError(404, 'The High Risk module is not installed', 'The FBSI engine files are not on this computer. See fbsi/README.md.', back=(f'/analysis/{aid}/results', 'Back to the results'))
    if not store.count_units(aid):
        raise PageError(404, 'No messages yet', 'Add messages first: the High Risk module reads them.', back=(f'/analysis/{aid}/analytics', 'Open Analytics'))
    nav = results_nav(aid, ctx, 'safety') if ctx.get('measures') else []
    sb = safety_module.build(aid)
    hr = high_risk.build(aid, sb)
    view = view if view in ('incident', 'time', 'category') else 'incident'
    sub = sub if sub in ('totals', 'type') else 'totals'
    minutes = {str(m): m for m, _l in high_risk.TIMEFRAMES}.get(tf, 60)
    over = high_risk.over_time(aid, hr, 'time' if view == 'time' else 'incident', minutes)
    story = high_risk.stories(aid, hr) if view == 'incident' else None
    return render(request, 'safety.html', vnav=track_nav(aid, 'safety'), hr=hr, over=over, story=story, sub=sub, view=view, timed=bool(ctx.get('measures') and ctx['measures']['m'].get('basis') == 'time'), tf=minutes, timeframes=high_risk.TIMEFRAMES, held=len(sb['held']), rnav=nav, **ctx)


def hermit_review(aid):
    """What Hermit's word rules add to the Review page: each finding with its messages (quotes), read only, never a black flag."""
    by_id = {u['id']: u for u in store.units_for(aid)}
    rows = []
    for it in hermit_safety.build(aid)['items']:
        quotes = [{'text': ' '.join(str(by_id[i]['text'] or '').split())[:220], 'when': (by_id[i].get('timestamp') or '')[:16].replace('T', ' '), 'source': by_id[i].get('source_label') or ''} for i in it['uids'][:4] if i in by_id]
        rows.append({**it, 'quotes': quotes, 'more': max(0, len(it['uids']) - len(quotes))})
    return rows


@app.get('/analysis/{aid}/safety/review', response_class=HTMLResponse)
def safety_review_page(request: Request, aid: AnalysisId):
    ctx = report_context(aid, 'safety')
    if not safety_module.AVAILABLE:
        return RedirectResponse(f'/analysis/{aid}/results', 303)
    nav = results_nav(aid, ctx, 'safety') if ctx.get('measures') else []
    return render(request, 'safety_review.html', vnav=track_nav(aid, 'safety'), safety=safety_module.build(aid), hermit=hermit_review(aid), rnav=nav, **ctx)


def frame_context(aid, ctx, by, tf, gap):
    """The bars the Track graphs draw: stretches of time (default) or incidents. (measures with those bars, de, black, green, picker data)."""
    ms = ctx['measures']
    units = store.rated_text_units(aid)
    r = timeframes.rebase(ms['m'], units, by if by in ('time', 'incident') else 'time', tf, gap, safety_module.flagged_uids(aid))
    if r['by'] == 'parts':
        k = len(ms['m']['stretches'])
        de, black, green = deescalation.series(ms['m'], units), safety_module.part_counts(k, units, safety_module.flagged_uids(aid)), incidents.calm_parts(k, units)
    else:
        de, black, green = r['de'], r['black'], r['green']
    timed = ms['m'].get('basis') == 'time'
    n_inc = len(incidents.find(store.rated_text_units(aid), gap))
    options = [('time', 'Timeframe', timed, 'Needs times on the messages. This chat has none.'),
               ('messages', 'Messages', True, ''),
               ('incident', 'Incident', n_inc >= 2, 'Needs at least two incidents. This chat has ' + ('one.' if n_inc == 1 else 'none.'))]
    pick = {'options': options, 'by': r['by'], 'asked': by if by in ('time', 'incident') else 'time', 'tf': tf if tf in (timeframes.MSG_SIZES if r['by'] == 'messages' else timeframes.SIZES) else 0, 'frames': timeframes.MSG_FRAMES if r['by'] == 'messages' else timeframes.FRAMES, 'used': r['used'], 'bumped': r['bumped'], 'note': r['note'],
            'used_name': (f"{r['used']} messages" if r['by'] == 'messages' else timeframes.frame_name(r['used'])) if r['used'] else '', 'timed': timed, 'gaps': incidents.GAPS, 'gap': gap}
    return dict(ms, m=r['m']), de, black, green, pick


@app.get('/analysis/{aid}/track/{key}', response_class=HTMLResponse)
def track_page(request: Request, aid: AnalysisId, key: str, gap: int = incidents.DEFAULT_GAP, by: str = 'time', tf: int = 0):
    """One measure of the Track tab on a page of its own: how it was built up over the chat, its flags, and the three measures together."""
    if key not in ('escalation', 'empathy'):                 # Trends, Conflict and De-escalation are not part of this app
        not_found()
    ctx = report_context(aid, 'track')
    gap = gap if gap in incidents.GAPS else incidents.DEFAULT_GAP
    if ctx.get('measures'):
        ms, de, black, green, pick = frame_context(aid, ctx, by, tf, gap)
        view = track_views(ms, only=key, de=de, black=black, green=green)
    else:
        ms, view, pick = None, None, None
    if not view:
        raise PageError(404, 'Too few messages for a timeline', 'Track needs at least 24 rated messages to follow a chat over time.', back=(f'/analysis/{aid}/results', 'Back to the results'))
    il = incidents.find(store.rated_text_units(aid), gap) if key == 'escalation' else None
    if il:
        high_risk.annotate(aid, il)
    return render(request, 'track.html', vnav=track_nav(aid, key), held_texts=safety_module.flagged_texts(aid), track_view=view, story=track.story(ctx['measures']['m'], store.rated_text_units(aid)) if key in ('escalation', 'conflict') else None, pick=pick, part_msgs=(timeframes.messages(ms['m'], store.rated_text_units(aid), key) if ms['m'].get('positions') else track.part_messages(ms['m'], store.rated_text_units(aid), key)), incident_list=il, gap_choices=incidents.GAPS, gap=gap if gap in incidents.GAPS else incidents.DEFAULT_GAP, card=view['cards'][0], key=key, names=track.NAMES, rnav=results_nav(aid, ctx, key), **ctx)


def detail_page(request, aid, page, *, attrs, title, kind, blurb, parent=None):
    a = store.get_analysis(aid)
    if not a:
        not_found()
    metrics = [m for m in analysis.metrics_for(aid) if m['attribute'] in attrs]
    if not metrics:
        raise PageError(404, 'No results yet', 'Run a check on the environment page to rate the messages first.', back=(f'/analysis/{aid}/workspace', 'Open the workspace'))
    rows, total, pages, page = detail.comments(aid, attrs, page)
    figure_html, figure_note = detail.chart(aid, attrs, title)
    rated = metrics[0]['n']
    top = max(metrics, key=lambda m: m['fas'])
    hits = sum(round(m['detection_rate'] * m['n'] / 100) for m in metrics) if len(metrics) == 1 else total
    kpis = [{'label': 'Average FAS' if len(metrics) > 1 else 'FAS', 'value': f'{sum(m["fas"] for m in metrics) / len(metrics):.1f}', 'sub': 'strength of the tone, 0 to 100'},
            {'label': 'Messages showing it', 'value': f'{total:,}', 'sub': f'of {rated:,} rated'},
            {'label': 'Detection rate', 'value': f'{sum(m["detection_rate"] for m in metrics) / len(metrics):.0f}%', 'sub': 'of rated messages contain it'},
            {'label': 'Strongest' if len(metrics) > 1 else 'Strength when present', 'value': top['attribute'] if len(metrics) > 1 else f'{top["expression_strength"]:.0f}',
             'sub': f'FAS {top["fas"]:.1f}' if len(metrics) > 1 else 'out of 100'}]
    legend = [(m, detail.ROLES[i % len(detail.ROLES)]) for i, m in enumerate(attrs)] if len(attrs) > 1 else []
    return render(request, 'detail.html', a=a, aid=aid, title=title, kind=kind, blurb=blurb, parent=parent, kpis=kpis, members=sorted(metrics, key=lambda m: -m['fas']) if len(attrs) > 1 else [],
                  rows=rows, total=total, pages=pages, page=page, figure_html=figure_html, figure_note=figure_note, legend=legend, assets=vibe_check.assets_html(),
                  tone_class={'Positive': 'good', 'Tense': 'warn', 'Toxic': 'bad'}.get(title if title in ('Positive', 'Tense', 'Toxic') else analysis.family_of(title), ''))


@app.get('/analysis/{aid}/category/{name}', response_class=HTMLResponse)
def category_page(request: Request, aid: AnalysisId, name: str, page: int = 1):
    attrs = detail.family_attributes(name)
    if attrs is None:
        not_found()
    blurb = next((b for n, b in bei_charts.FAMILY_BLURB.items() if n == name), '')
    return detail_page(request, aid, page, attrs=attrs, title=name, kind='Category', blurb=blurb)


@app.get('/analysis/{aid}/tone/{name}', response_class=HTMLResponse)
def tone_page(request: Request, aid: AnalysisId, name: str, page: int = 1):
    if name not in analysis.ATTRIBUTES:
        not_found()
    return detail_page(request, aid, page, attrs=[name], title=name, kind=f'{analysis.family_of(name)} tone', parent=analysis.family_of(name),
                       blurb=f'Every message rated for {name.lower()}, and how it moves over time.')


@app.get('/analysis/{aid}/progress.html')
def progress_download(aid: AnalysisId):
    """The progress report as one file the person keeps: it reads as a report and carries the numbers of every check (see progress.py)."""
    a = store.get_analysis(aid)
    if not a:
        return not_found()
    body = progress_report.render(aid, a['person_name'] or '')
    return Response(body, media_type='text/html; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="FelixaPhantom_progress.html"', 'Cache-Control': 'no-store'})


@app.post('/analysis/{aid}/progress/add')
async def progress_add(aid: AnalysisId, request: Request):
    """Adds the checks of a downloaded progress report to this workplace, so its trends and forecast take them in."""
    if not store.get_analysis(aid):
        return not_found()
    form = await request.form()
    upload = form.get('file')
    if upload is None or not hasattr(upload, 'read'):
        return redirect(f'/analysis/{aid}/report', 'Choose a progress report file first.')
    raw = await upload.read(progress_report.MAX_BYTES + 1)
    try:
        added = await run_in_threadpool(progress_report.add, aid, raw)
    except progress_report.ImportError_ as why:
        return redirect(f'/analysis/{aid}/report', str(why))
    total = added['vibe']
    if not any(added.values()):
        return redirect(f'/analysis/{aid}/report', 'Every check in that report is already here. Nothing was added.')
    return redirect(f'/analysis/{aid}/report', f'Added {total or added["measures"]} earlier check{"" if (total or added["measures"]) == 1 else "s"} to this workplace.')


@app.get('/analysis/{aid}/report.pdf')
def report_pdf(aid: AnalysisId):
    ctx = {**report_context(aid, 'report'), **run_extras(aid)}
    data = report_export.pdf(ctx, BASE_DIR)
    return StreamingResponse(io.BytesIO(data), media_type='application/pdf',
                             headers={'Content-Disposition': f'attachment; filename="FelixaPhantom_Report_{aid}.pdf"'})


@app.get('/analysis/{aid}/flagged', response_class=HTMLResponse)
def flagged_page(request: Request, aid: AnalysisId, kind: str = '', level: str = '', source: str = '', q: str = '', sort: str = 'severity', page: int = 1):
    """Every message Vibe Check flagged, none cut off, with filters and a CSV of what the filters show."""
    ctx = report_context(aid, 'list of flagged messages')
    view = flagged.build(ctx['vibe'], kind=kind, level=level, source=source, q=q, sort=sort, page=page)
    query = {k: v for k, v in (('kind', kind), ('level', level), ('source', source), ('q', q), ('sort', sort if sort != 'severity' else '')) if v}
    return render(request, 'flagged.html', view=view, aid=aid, a=ctx['a'], felixa_flags=ctx.get('felixa_flags'), f={'kind': kind, 'level': level, 'source': source, 'q': q, 'sort': sort}, query=query,
                  levels=flagged.LEVELS, sorts=flagged.SORTS)


@app.get('/analysis/{aid}/flagged.csv')
def flagged_csv(aid: AnalysisId, kind: str = '', level: str = '', source: str = '', q: str = '', sort: str = 'severity'):
    ctx = report_context(aid, 'list of flagged messages')
    rows = flagged.csv_rows(flagged.build(ctx['vibe'], kind=kind, level=level, source=source, q=q, sort=sort)['all'])
    safe = [[report.csv_safe(c) for c in row] for row in rows]
    out = io.StringIO()
    csv.writer(out).writerows(safe)
    return StreamingResponse(io.BytesIO(out.getvalue().encode('utf-8-sig')), media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="felixa_flagged_messages_{aid}.csv"'})


@app.get('/analysis/{aid}/export')
def export(aid: AnalysisId):
    ctx = {**report_context(aid, 'export'), **run_extras(aid)}
    out = io.StringIO()
    csv.writer(out).writerows(report.csv_rows(ctx))
    return StreamingResponse(io.BytesIO(out.getvalue().encode('utf-8-sig')), media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="felixa_phantom_{aid}.csv"'})


@app.get('/health')
def health():
    return JSONResponse({'ok': True, 'product': config.PRODUCT, 'version': config.VERSION, 'local_model_ready': local_model_ready() if config.local_model_enabled() else False, 'local_model_enabled': config.local_model_enabled(), 'claude_ready': cloud.available(),
                         'access': 'master' if licence.enabled() else ('password' if os.getenv('FELIXA_PASSWORD', '') else 'open'), 'vault': vault.enabled(), 'engine_host': 'cloudflare' if os.getenv('FELIXA_OLLAMA_CF_HOST', '').strip() else ('remote' if (urlsplit(config.ollama_url()).hostname or '') not in ('127.0.0.1', 'localhost', '::1') else 'local')})


def warn_if_sign_in_needs_https(host):
    """Logs a warning when a password is set and `host`, where the app listens, is more than this computer. A browser keeps the Secure
    session cookie only over https or at a localhost address, so someone who opens http://<this computer's address>:<port> and signs in
    with the right password lands on the form again (see login_page). Through a proxy that ends https, or an SSH tunnel to 127.0.0.1,
    sign-in works, so this only warns."""
    if os.getenv('FELIXA_PASSWORD') and host.strip('[]').lower() not in {name.strip('[]') for name in LOCAL_HOSTS}:
        log.warning('FELIXA_PASSWORD is set and the app listens on "%s". Its sign-in cookie is Secure, so a browser keeps it only over https or at '
                    'http://127.0.0.1 (or localhost): over plain http at any other address, sign-in returns to the form. Put an https proxy in '
                    'front of the app, or keep FELIXA_HOST=127.0.0.1 and reach it through an SSH tunnel (see the README).', host)


def main():
    import uvicorn
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    host = os.getenv('FELIXA_HOST', '127.0.0.1')
    warn_if_sign_in_needs_https(host)
    updater.start_background_check()
    uvicorn.run('app:app', host=host, port=int(os.getenv('PORT', '5050')), reload=False)


if __name__ == '__main__':
    main()
