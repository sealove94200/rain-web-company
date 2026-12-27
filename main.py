#!/usr/bin/env python3
"""Python conversion of sealove9420/like (index.js).

Same environment variables and node formats as the Node version:
  UUID, PORT/SERVER_PORT, SUB_PATH, FILE_PATH, ARGO_DOMAIN, ARGO_AUTH,
  ARGO_PORT, REALITY_PORT, HY2_PORT, S5_PORT, CFIP, CFPORT, NAME,
  BOT_TOKEN, CHAT_ID, NEZHA_SERVER, NEZHA_PORT, NEZHA_KEY,
  UPLOAD_URL, PROJECT_URL, AUTO_ACCESS, SHOW_LOG

Aliases for existing ThunderHosting .env files:
  EDGE_HOST -> ARGO_DOMAIN, EDGE_KEY -> ARGO_AUTH, DOMAIN -> link host,
  TUNNEL=0  -> do not start cloudflared

Differences from the Node version, on purpose:
  * No built-in BOT_TOKEN / CHAT_ID defaults. Telegram only pushes when
    you set both yourself.
  * Binaries come from the same mirrors as the Node version
    (oooen primary, ssss backup: /web /bot /agent /v1), not from
    official release repositories. XRAY_URL / CLOUDFLARED_URL /
    NEZHA_URL can still override a single download.
  * No shared fallback TLS key/certificate. HY2 needs openssl to make
    its own certificate; without it HY2 is skipped.
  * Files are not deleted 90 seconds after start, and the Reality key
    pair / certificate survive restarts.
  * Child processes are restarted if they exit.

Standard library only. Run:  python3 main.py
"""
import base64
import hashlib
import json
import os
import platform
import random
import re
import signal
import string
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def load_dotenv():
    for candidate in (Path(".env"), Path(__file__).resolve().parent / ".env"):
        try:
            lines = candidate.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        break


load_dotenv()
ENV = os.environ


def env(name, default=""):
    return (ENV.get(name) or default).strip()


def env_bool(name, default=False):
    value = env(name)
    if not value:
        return default
    return value.lower() not in ("0", "false", "no", "disable", "off")


UPLOAD_URL = env("UPLOAD_URL").rstrip("/")
PROJECT_URL = env("PROJECT_URL").rstrip("/")
AUTO_ACCESS = env_bool("AUTO_ACCESS", False)
FILE_PATH = Path(env("FILE_PATH", ".npm"))
SUB_PATH = env("SUB_PATH", "sub").strip("/")
PORT = int(env("SERVER_PORT") or env("PORT") or "3000")
UUID = env("UUID", "550e8400-e29b-41d4-a716-446655440000")
NEZHA_SERVER = env("NEZHA_SERVER")
NEZHA_PORT = env("NEZHA_PORT")
NEZHA_KEY = env("NEZHA_KEY")
ARGO_DOMAIN = env("ARGO_DOMAIN") or env("EDGE_HOST")
ARGO_AUTH = env("ARGO_AUTH") or env("EDGE_KEY")
ARGO_PORT = int(env("ARGO_PORT", "8001"))
S5_PORT = env("S5_PORT")
HY2_PORT = env("HY2_PORT")
REALITY_PORT = env("REALITY_PORT")
CFIP = env("CFIP", "saas.sin.fan")
CFPORT = env("CFPORT", "443")
NAME = env("NAME")
CHAT_ID = env("CHAT_ID")
BOT_TOKEN = env("BOT_TOKEN")
SHOW_LOG = env_bool("SHOW_LOG", True)
TUNNEL = env_bool("TUNNEL", True)
DOMAIN = env("DOMAIN")

INDEX_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Northbridge Studio — Software for growing teams</title><meta name="description" content="Northbridge Studio designs, builds and maintains web software for small and mid-sized companies."><style>
*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#17202a;background:#fbfcfe;line-height:1.6}a{color:inherit;text-decoration:none}.wrap{max-width:1120px;margin:auto;padding:0 22px}header{position:sticky;top:0;background:rgba(255,255,255,.94);backdrop-filter:blur(8px);border-bottom:1px solid #e6ebf2;z-index:9}.nav{display:flex;align-items:center;justify-content:space-between;height:68px}.logo{font-weight:800;font-size:20px}.logo span{color:#2563eb}.links{display:flex;gap:26px;font-size:15px}.links a:hover{color:#2563eb}.btn{display:inline-block;background:#2563eb;color:#fff;padding:11px 20px;border-radius:9px;font-weight:600;border:0;cursor:pointer}.btn.alt{background:#fff;color:#17202a;border:1px solid #cfd8e3}.menu{display:none;background:none;border:0;font-size:24px}.hero{padding:84px 0 64px;background:linear-gradient(180deg,#eef4ff,#fbfcfe)}.eyebrow{color:#2563eb;font-weight:700;letter-spacing:.08em;text-transform:uppercase;font-size:13px}h1{font-size:52px;line-height:1.08;margin:14px 0;max-width:760px}h2{font-size:34px;line-height:1.2;margin:0 0 14px}h3{margin:0 0 8px}.lead{font-size:19px;color:#4b5a6a;max-width:680px}.actions{display:flex;gap:12px;margin:28px 0;flex-wrap:wrap}.trust{color:#68778a;font-size:14px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:36px;align-items:center}section{padding:72px 0}.card{background:#fff;border:1px solid #e3eaf3;border-radius:16px;padding:26px;box-shadow:0 8px 30px rgba(23,32,42,.05)}.icon{width:44px;height:44px;border-radius:11px;background:#e8efff;color:#2563eb;display:grid;place-items:center;font-weight:800;margin-bottom:16px}.muted{color:#5b6b7d}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;text-align:center}.num{font-size:38px;font-weight:800;color:#2563eb}.dash{background:#101827;color:#dbe7ff;border-radius:18px;padding:24px}.bar{height:10px;background:#24344d;border-radius:99px;margin:12px 0}.bar i{display:block;height:100%;background:#4f8cff;border-radius:99px}.tabs{display:flex;gap:10px;flex-wrap:wrap;margin:22px 0}.tab{padding:8px 16px;border:1px solid #cfd8e3;background:#fff;border-radius:99px;cursor:pointer}.tab.on{background:#17202a;color:#fff}.quote{font-size:22px;line-height:1.5}.person{display:flex;gap:12px;align-items:center;margin-top:18px}.ava{width:46px;height:46px;border-radius:50%;background:#dbeafe;color:#1d4ed8;display:grid;place-items:center;font-weight:800}.price{font-size:40px;font-weight:800}.price small{font-size:15px;color:#68778a}.check{list-style:none;padding:0}.check li{padding:6px 0}.check li:before{content:"✓ ";color:#16a34a;font-weight:800}.faq{border-bottom:1px solid #e3eaf3}.faq button{width:100%;text-align:left;background:none;border:0;padding:18px 0;font-size:17px;font-weight:650;cursor:pointer}.faq div{display:none;padding:0 0 18px;color:#5b6b7d}.faq.open div{display:block}input,select,textarea{width:100%;padding:12px;border:1px solid #cfd8e3;border-radius:9px;margin:6px 0 16px;font:inherit}label{font-weight:600;font-size:14px}.ok{display:none;background:#ecfdf5;border:1px solid #a7f3d0;padding:14px;border-radius:10px;color:#065f46}footer{background:#101827;color:#c7d2e0;padding:56px 0 28px}.foot{display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:28px}footer a{display:block;padding:4px 0}footer a:hover{color:#fff}.small{font-size:13px;color:#8fa1b8}.view{display:none}.view.on{display:block}.cookie{position:fixed;left:18px;right:18px;bottom:18px;max-width:720px;margin:auto;background:#17202a;color:#fff;border-radius:14px;padding:16px 18px;display:flex;gap:16px;align-items:center;justify-content:space-between;box-shadow:0 16px 40px rgba(0,0,0,.25)}@media(max-width:820px){.links{display:none;position:absolute;top:68px;left:0;right:0;background:#fff;flex-direction:column;padding:18px 22px;border-bottom:1px solid #e6ebf2}.links.open{display:flex}.menu{display:block}h1{font-size:38px}.grid,.grid2,.stats,.foot{grid-template-columns:1fr}.hero{padding:54px 0}}
</style></head><body>
<header><div class="wrap nav"><a class="logo" href="#home">Northbridge<span>.</span></a><nav class="links" id="links"><a href="#services">Services</a><a href="#work">Work</a><a href="#about">About</a><a href="#pricing">Pricing</a><a href="#insights">Insights</a><a href="#faq">FAQ</a><a href="#contact">Contact</a></nav><div><a class="btn" href="#contact">Book a call</a> <button class="menu" id="menu">☰</button></div></div></header>

<main id="home" class="view">
<div class="hero"><div class="wrap grid2"><div><div class="eyebrow">Software studio · Lugano & remote</div><h1>We build calm, reliable software for growing teams.</h1><p class="lead">Northbridge designs, develops and maintains web platforms, internal tools and customer portals — without the agency theatre.</p><div class="actions"><a class="btn" href="#contact">Start a project</a><a class="btn alt" href="#work">See our work</a></div><p class="trust">Trusted by operations, logistics and professional-service teams across Europe since 2017.</p></div>
<div class="dash"><strong>Client portal — weekly overview</strong><p class="small">Active projects</p><div class="bar"><i style="width:82%"></i></div><p class="small">Releases shipped</p><div class="bar"><i style="width:64%"></i></div><p class="small">Support response</p><div class="bar"><i style="width:93%"></i></div><p>Uptime last 90 days&nbsp; <strong>99.98%</strong></p></div></div></div>
<section><div class="wrap"><div class="stats">
<div><div class="num" data-n="84">0</div><p class="muted">Projects delivered</p></div><div><div class="num" data-n="37">0</div><p class="muted">Long-term clients</p></div><div><div class="num" data-n="9">0</div><p class="muted">Years in business</p></div><div><div class="num" data-n="14">0</div><p class="muted">People on the team</p></div></div></div></section>
<section style="padding-top:0"><div class="wrap"><h2>What we do</h2><p class="lead">Three services, done properly.</p><div class="grid">
<div class="card"><div class="icon">01</div><h3>Web platforms</h3><p class="muted">Customer portals, booking systems and dashboards that stay fast as you grow.</p><a href="#services"><strong>Explore →</strong></a></div>
<div class="card"><div class="icon">02</div><h3>Internal tools</h3><p class="muted">Replace spreadsheets and manual handoffs with tools your team actually enjoys.</p><a href="#services"><strong>Explore →</strong></a></div>
<div class="card"><div class="icon">03</div><h3>Care & maintenance</h3><p class="muted">Monitoring, updates, backups and small improvements every month.</p><a href="#pricing"><strong>See plans →</strong></a></div></div></div></section>
<section style="background:#f2f6fc"><div class="wrap"><h2>Clients say it better</h2><div class="card"><p class="quote" id="quote"></p><div class="person"><div class="ava" id="ava"></div><div><strong id="qname"></strong><div class="muted" id="qrole"></div></div></div><div class="actions"><button class="btn alt" id="prev">← Previous</button><button class="btn alt" id="next">Next →</button></div></div></div></section>
<section><div class="wrap"><div class="eyebrow">Industries</div><h2>Where our software runs every day</h2><div class="grid">
<div class="card"><h3>Logistics & operations</h3><p class="muted">Shipment tracking, warehouse workflows, driver reporting and customer notifications. We integrate with the carriers and ERP systems you already use instead of replacing them.</p></div>
<div class="card"><h3>Professional services</h3><p class="muted">Document workflows, client onboarding and deadline management for fiduciaries, law firms and consultancies who cannot afford lost files or missed dates.</p></div>
<div class="card"><h3>Healthcare & clinics</h3><p class="muted">Appointment scheduling, recall reminders and intake forms, built with privacy and audit trails from the first sketch, not bolted on later.</p></div>
<div class="card"><h3>Hospitality</h3><p class="muted">Direct booking, multilingual guest communication and back-office tools for hotels that want fewer commissions and happier guests.</p></div>
<div class="card"><h3>Construction</h3><p class="muted">Offline-first site reporting, photo documentation and approval flows that work in a basement with no signal and sync when it returns.</p></div>
<div class="card"><h3>Retail & e-commerce</h3><p class="muted">Storefronts, inventory sync and care plans that keep seasonal peaks boring — in the best possible way.</p></div></div></div></section>
<section style="background:#f2f6fc"><div class="wrap"><div class="eyebrow">How we work</div><h2>From first call to launch, in the open</h2><div class="grid">
<div class="card"><div class="icon">1</div><h3>Discovery (week 1)</h3><p class="muted">We interview the people who will use the system, map the current process, and write down what success looks like in numbers.</p></div>
<div class="card"><div class="icon">2</div><h3>Prototype (weeks 2–3)</h3><p class="muted">Clickable screens with your real data shapes. You react to something concrete before we write production code.</p></div>
<div class="card"><div class="card" style="border:0;box-shadow:none;padding:0"><div class="icon">3</div><h3>Build in weekly demos</h3><p class="muted">Every Friday you get a working build on a staging link, a short changelog, and the next week's plan. No big reveal at the end.</p></div></div>
<div class="card"><div class="icon">4</div><h3>Launch & training</h3><p class="muted">We migrate data, train your team in two short sessions, and stay on call through the first weeks of real use.</p></div>
<div class="card"><div class="icon">5</div><h3>Measure</h3><p class="muted">Thirty days after launch we compare the numbers we agreed on in discovery and publish the result to you, good or bad.</p></div>
<div class="card"><div class="icon">6</div><h3>Improve monthly</h3><p class="muted">A prioritised backlog, small releases every month, and a quarterly roadmap conversation with the people who built it.</p></div></div></div></section>
<section><div class="wrap grid2"><div><div class="eyebrow">Technology</div><h2>Boring technology, chosen on purpose</h2><p class="lead">We build on proven, well-documented stacks so your system can be maintained by any competent team — including us, ten years from now.</p><ul class="check"><li>Python and Node.js services</li><li>PostgreSQL, Redis, object storage</li><li>European cloud regions, daily backups</li><li>Automated tests and staged releases</li><li>Accessibility checked against WCAG 2.2 AA</li></ul></div>
<div class="card"><h3>Security & compliance</h3><p class="muted">Encryption in transit and at rest, least-privilege access, audit logs on sensitive actions, and data-processing agreements under Swiss nDSG and GDPR. We run quarterly restore drills — backups you have never tested are just hope.</p><p class="muted">Independent penetration test every year; summary available to clients under NDA.</p></div></div></section>
<section style="background:#101827;color:#fff"><div class="wrap grid2"><div><h2>Have a system that creaks every Monday morning?</h2><p style="color:#c7d2e0">Book a free 30-minute call. We will tell you honestly whether we can help — and if not, who can.</p></div><div><a class="btn" href="#contact">Book a free call</a></div></div></section>
</main>
<main id="services" class="view"><section><div class="wrap"><div class="eyebrow">Services</div><h1>Everything you need to ship and keep shipping.</h1><div class="tabs" id="stabs"></div><div class="card" id="sdetail"></div></div></section></main>

<main id="work" class="view"><section><div class="wrap"><div class="eyebrow">Selected work</div><h1>Recent projects</h1><div class="tabs" id="wtabs"></div><div class="grid" id="wgrid"></div></div></section></main>

<main id="about" class="view"><section><div class="wrap grid2"><div><div class="eyebrow">About us</div><h1>A small team, on purpose.</h1><p class="lead">We started Northbridge in 2017 after a decade inside larger agencies. Fourteen people, no account-manager layers: the person who scopes your project is the person who builds it.</p><p class="muted">Our office is in Lugano, Switzerland. Most clients work with us remotely across European time zones, with on-site workshops when they help.</p></div><div class="grid" style="grid-template-columns:1fr 1fr">
<div class="card"><div class="ava">MK</div><h3>Marta Keller</h3><p class="muted">Founder, product lead</p></div>
<div class="card"><div class="ava">DR</div><h3>Daniel Roth</h3><p class="muted">Technical director</p></div>
<div class="card"><div class="ava">SB</div><h3>Sofia Bernasconi</h3><p class="muted">Design lead</p></div>
<div class="card"><div class="ava">JM</div><h3>Jonas Meier</h3><p class="muted">Support & reliability</p></div></div></div></section>
<section style="background:#f2f6fc"><div class="wrap"><h2>Our story so far</h2><div class="grid">
<div class="card"><h3>2017</h3><p class="muted">Founded in Lugano by Marta Keller and Daniel Roth after a decade in larger agencies. First client: a regional logistics firm we still work with today.</p></div>
<div class="card"><h3>2019</h3><p class="muted">Care plans launch. Maintenance stops being an afterthought and becomes half of what we do — and most of why clients stay.</p></div>
<div class="card"><h3>2021</h3><p class="muted">Remote-first across Europe. The team grows to ten; Friday demos become a studio ritual clients plan around.</p></div>
<div class="card"><h3>2023</h3><p class="muted">We pass fifty delivered projects and publish our first annual reliability report to clients: 99.97% uptime across managed systems.</p></div>
<div class="card"><h3>2025</h3><p class="muted">Fourteen people, thirty-seven long-term clients, zero outside investors. Still small on purpose.</p></div>
<div class="card"><h3>Today</h3><p class="muted">We take on four to six new projects a year and keep a waiting list rather than growing past the point where quality slips.</p></div></div></div></section>
</main>
<main id="pricing" class="view"><section><div class="wrap"><div class="eyebrow">Pricing</div><h1>Clear plans, no surprises.</h1><div class="tabs"><button class="tab on" data-m="1">Monthly</button><button class="tab" data-m="10">Yearly (2 months free)</button></div><div class="grid">
<div class="card"><h3>Care</h3><div class="price">CHF <span class="amt" data-v="490">490</span><small> / period</small></div><ul class="check"><li>Monitoring & backups</li><li>Security updates</li><li>Monthly report</li><li>Email support</li></ul><a class="btn alt" href="#contact">Choose Care</a></div>
<div class="card" style="border-color:#2563eb"><h3>Studio</h3><div class="price">CHF <span class="amt" data-v="1490">1,490</span><small> / period</small></div><ul class="check"><li>Everything in Care</li><li>20 development hours</li><li>Same-day support</li><li>Quarterly roadmap</li></ul><a class="btn" href="#contact">Choose Studio</a></div>
<div class="card"><h3>Project</h3><div class="price">Fixed<small> quote</small></div><ul class="check"><li>Scoped before we start</li><li>Weekly demos</li><li>Source code is yours</li><li>30-day warranty</li></ul><a class="btn alt" href="#contact">Request a quote</a></div></div>
<div class="card" style="margin-top:24px"><h3>Every plan includes</h3><div class="grid"><ul class="check"><li>Daily off-site backups</li><li>Uptime monitoring, 1-minute checks</li></ul><ul class="check"><li>Security patching within 72 hours</li><li>Monthly written report</li></ul><ul class="check"><li>Restore drills every quarter</li><li>Cancel with 30 days' notice</li></ul></div><p class="muted">If we miss a response-time commitment twice in a quarter, that quarter's care fee is refunded. Simple as that.</p></div>
<p class="muted">Prices exclude VAT. Care plans can be cancelled monthly.</p></div></section></main>

<main id="faq" class="view"><section><div class="wrap" style="max-width:820px"><div class="eyebrow">FAQ</div><h1>Questions, answered.</h1><div id="faqs"></div></div></section></main>

<main id="contact" class="view"><section><div class="wrap grid2"><div><div class="eyebrow">Contact</div><h1>Tell us about your project.</h1><p class="lead">We reply within one business day.</p><p class="muted">Northbridge Studio Sagl<br>Via Pretorio 14, 6900 Lugano, Switzerland<br>hello@northbridge-studio.example<br>+41 91 000 00 00<br>Mon–Fri, 9:00–17:30 CET</p></div>
<form class="card" id="form"><label>Your name<input required name="name" placeholder="Jane Smith"></label><label>Work email<input required type="email" name="email" placeholder="jane@company.com"></label><label>Project type<select name="type"><option>Web platform</option><option>Internal tool</option><option>Care & maintenance</option><option>Something else</option></select></label><label>Budget<select name="budget"><option>CHF 10k–25k</option><option>CHF 25k–50k</option><option>CHF 50k+</option><option>Not sure yet</option></select></label><label>About the project<textarea required rows="4" placeholder="What are you trying to achieve?"></textarea></label><button class="btn" style="width:100%">Send enquiry</button><p class="ok" id="ok">Thank you — your enquiry has been noted. We will reply within one business day.</p></form></div></section></main>


<main id="insights" class="view"><section><div class="wrap"><div class="eyebrow">Insights</div><h1>Notes from the studio</h1><p class="lead">Occasional writing on building and maintaining business software.</p><div class="grid" id="posts"></div></div></section></main>
<main id="careers" class="view"><section><div class="wrap"><div class="eyebrow">Careers</div><h1>Work with us</h1><p class="lead">Fourteen people, remote-first in European time zones, office in Lugano for those who want it. We hire slowly and rarely.</p><div class="grid">
<div class="card"><h3>Senior full-stack developer</h3><p class="muted">Python / Node.js · Remote (CET ±2) · 80–100%</p><p class="muted">You will own client systems end to end, from discovery calls to Friday demos. Five-plus years shipping web software; calm communication matters as much as code.</p><a class="btn alt" href="#contact">Apply</a></div>
<div class="card"><h3>Product designer</h3><p class="muted">UX/UI · Lugano or remote · 60–100%</p><p class="muted">Design tools people use eight hours a day. Research, flows, prototypes and design systems, in German or English with clients.</p><a class="btn alt" href="#contact">Apply</a></div>
<div class="card"><h3>No role that fits?</h3><p class="muted">We keep a short list of people we would like to work with. Send a note about what you do best and a link to something you shipped.</p><a class="btn alt" href="#contact">Introduce yourself</a></div></div>
<section><div class="wrap" style="padding:0"><h2>How we work, as employers</h2><div class="grid"><div class="card"><h3>No on-call theatre</h3><p class="muted">Reliability work is planned, compensated and rotated fairly. Heroics are a bug, not a culture.</p></div><div class="card"><h3>Four-day summer weeks</h3><p class="muted">July and August, the studio runs Monday to Thursday at full pay.</p></div><div class="card"><h3>Learning budget</h3><p class="muted">CHF 3,000 and five days a year for courses, conferences or a side project with a write-up.</p></div></div></div></section></div></section></main>
<main id="legal" class="view"><section><div class="wrap" style="max-width:820px"><div class="eyebrow">Legal</div><h1>Privacy, terms & imprint</h1><h2 style="margin-top:32px">Privacy</h2><p class="muted">This website uses essential cookies only and collects no analytics profiles. Enquiries sent through the contact form are used solely to reply and are deleted after twelve months. Client data is processed under written agreements compliant with Swiss nDSG and GDPR, hosted in European data centres.</p><h2 style="margin-top:32px">Terms</h2><p class="muted">Project work is governed by individual written agreements. Care plans renew monthly and can be cancelled with thirty days' notice. All intellectual property created for a client transfers to that client on payment.</p><h2 style="margin-top:32px">Imprint</h2><p class="muted">Northbridge Studio Sagl, Via Pretorio 14, 6900 Lugano, Switzerland. Commercial register: CHE-000.000.000. Managing director: Marta Keller. VAT: CHE-000.000.000 MWST.</p></div></section></main>
<footer><div class="wrap"><div class="foot"><div><div class="logo" style="color:#fff">Northbridge<span>.</span></div><p class="small">Software for growing teams.<br>Lugano, Switzerland.</p></div>
<div><strong>Company</strong><a href="#about">About</a><a href="#work">Work</a><a href="#pricing">Pricing</a></div>
<div><strong>Services</strong><a href="#services">Web platforms</a><a href="#services">Internal tools</a><a href="#services">Care plans</a></div>
<div><strong>Support</strong><a href="#insights">Insights</a><a href="#faq">FAQ</a><a href="#contact">Contact</a><a href="#home">Status: all systems normal</a></div></div>
<p class="small" style="margin-top:36px">© 2017–2026 Northbridge Studio Sagl. <a href="#legal" style="display:inline">Privacy · Terms · Imprint</a> · <a href="#careers" style="display:inline">Careers</a></p></div></footer>
<div class="cookie" id="cookie"><span>We use essential cookies only. No tracking, no ads.</span><button class="btn" id="cok">Accept</button></div>
<script>
const views=document.querySelectorAll('.view');
function route(){let h=(location.hash||'#home').slice(1);if(!document.getElementById(h))h='home';views.forEach(v=>v.classList.toggle('on',v.id===h));document.getElementById('links').classList.remove('open');window.scrollTo(0,0)}
addEventListener('hashchange',route);route();
document.getElementById('menu').onclick=()=>document.getElementById('links').classList.toggle('open');
document.querySelectorAll('.num').forEach(el=>{let n=+el.dataset.n,i=0,t=setInterval(()=>{i++;el.textContent=i;if(i>=n)clearInterval(t)},30)});
const quotes=[["Northbridge rebuilt our customer portal in ten weeks. Support tickets dropped by half in the first month.","Laura Fischer","Operations Manager, Alpine Logistics","LF"],["The first agency that tells us what not to build. That alone saved us a year.","Markus Brunner","Managing Director, Brunner Treuhand","MB"],["Calm, precise and fast. Our internal tool finally matches how the team actually works.","Elena Conti","Head of Service, Medica Group","EC"]];
let qi=0;function showQ(){let q=quotes[qi];quote.textContent='“'+q[0]+'”';qname.textContent=q[1];qrole.textContent=q[2];ava.textContent=q[3]}
prev.onclick=()=>{qi=(qi+quotes.length-1)%quotes.length;showQ()};next.onclick=()=>{qi=(qi+1)%quotes.length;showQ()};showQ();setInterval(()=>{qi=(qi+1)%quotes.length;showQ()},7000);
const svc=[["Web platforms","Portals, dashboards and booking flows.","Discovery, UX design, development, integrations, analytics and launch support. Typical timeline: 6–14 weeks."],["Internal tools","Software shaped around your process.","Workflow mapping, role-based access, reporting and training. Typical timeline: 4–10 weeks."],["Care & maintenance","Keep what you have healthy.","Monitoring, patching, backups, performance reviews and a monthly improvement backlog."]];
stabs.innerHTML=svc.map((s,i)=>`<button class="tab${i?'':' on'}" data-i="${i}">${s[0]}</button>`).join('');
function showS(i){sdetail.innerHTML=`<h2>${svc[i][0]}</h2><p class="lead">${svc[i][1]}</p><p class="muted">${svc[i][2]}</p><a class="btn" href="#contact">Discuss this service</a>`;stabs.querySelectorAll('.tab').forEach((t,j)=>t.classList.toggle('on',j==i))}
stabs.onclick=e=>{if(e.target.dataset.i!==undefined)showS(+e.target.dataset.i)};showS(0);
const work=[["Alpine Logistics","Platform","Customer portal with live shipment tracking.","−52% support tickets"],["Brunner Treuhand","Tool","Document workflow for a 40-person fiduciary.","6 hrs saved weekly"],["Medica Group","Platform","Appointment and recall system for 12 clinics.","98% on-time reminders"],["Hotel Aurora","Platform","Direct booking engine, three languages.","+31% direct bookings"],["Ferraro Bau","Tool","Site reporting from the field, offline-first.","Reports same day"],["Casa Verde","Care","Care plan for a retail group's web shops.","99.98% uptime"]];
wtabs.innerHTML=['All','Platform','Tool','Care'].map((c,i)=>`<button class="tab${i?'':' on'}" data-c="${c}">${c}</button>`).join('');
function showW(c){wgrid.innerHTML=work.filter(w=>c=='All'||w[1]==c).map(w=>`<div class="card"><div class="eyebrow">${w[1]}</div><h3>${w[0]}</h3><p class="muted">${w[2]}</p><strong>${w[3]}</strong></div>`).join('');wtabs.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t.dataset.c==c))}
wtabs.onclick=e=>{if(e.target.dataset.c)showW(e.target.dataset.c)};showW('All');
document.querySelectorAll('#pricing .tab').forEach(t=>t.onclick=()=>{document.querySelectorAll('#pricing .tab').forEach(x=>x.classList.toggle('on',x==t));document.querySelectorAll('.amt').forEach(a=>a.textContent=(+a.dataset.v*+t.dataset.m).toLocaleString('en-US'))});
const faqs=[["How do projects start?","With a free 30-minute call, then a written proposal with scope, timeline and fixed price within five business days."],["Who owns the code?","You do. Repositories, documentation and credentials are handed over at launch."],["Can you take over an existing system?","Yes — we start with a short audit covering security, performance and maintainability."],["Where are you based?","Lugano, Switzerland, working remotely with clients across Europe."],["What does support look like?","Real engineers, same-day response on Studio plans, and a monthly written report."]];
faqsEl=document.getElementById('faqs');faqsEl.innerHTML=faqs.map(f=>`<div class="faq"><button>${f[0]}</button><div>${f[1]}</div></div>`).join('');
faqsEl.onclick=e=>{if(e.target.tagName=='BUTTON')e.target.parentElement.classList.toggle('open')};
form.onsubmit=e=>{e.preventDefault();ok.style.display='block';form.querySelector('button').textContent='Enquiry sent ✓'};
const posts=[["The spreadsheet is not the enemy","Why the best internal tools start by respecting the spreadsheet they replace.","Operations · 6 min"],["Friday demos, every Friday","The single habit that prevents most project surprises.","Process · 4 min"],["Backups you have never restored","Our quarterly restore drill, and what it has caught.","Reliability · 5 min"],["What a care plan actually does","Monitoring, patching and the monthly report, explained without jargon.","Maintenance · 5 min"],["Hiring slowly","Why we would rather keep a waiting list than grow past fourteen.","Studio · 3 min"],["Accessibility is not a feature","WCAG checks in our definition of done.","Design · 6 min"]];
postsEl=document.getElementById('posts');if(postsEl)postsEl.innerHTML=posts.map(p=>`<div class="card"><div class="eyebrow">${p[2]}</div><h3>${p[0]}</h3><p class="muted">${p[1]}</p><strong>Read article →</strong></div>`).join('');
cok.onclick=()=>cookie.style.display='none';
</script></body></html>
""".encode("utf-8")

sub_content = None
private_key = ""
public_key = ""
state = {"domain": "", "telegram_domain": ""}
children = {}
children_lock = threading.Lock()
links_ready = threading.Event()


def log(*args):
    if SHOW_LOG:
        print(*args, flush=True)


def always_log(message):
    print(message, flush=True)


def valid_port(value):
    try:
        return 1 <= int(str(value).strip()) <= 65535
    except (TypeError, ValueError):
        return False


def random_name():
    return "".join(random.choice(string.ascii_lowercase) for _ in range(6))


FILE_PATH.mkdir(parents=True, exist_ok=True)
npm_name, web_name, bot_name, php_name = (random_name() for _ in range(4))
npm_path = FILE_PATH / npm_name      # nezha agent (v0 style name kept)
php_path = FILE_PATH / php_name      # nezha agent (v1 style name kept)
web_path = FILE_PATH / web_name      # xray
bot_path = FILE_PATH / bot_name      # cloudflared
sub_path = FILE_PATH / "sub.txt"
list_path = FILE_PATH / "list.txt"
boot_log_path = FILE_PATH / "boot.log"
config_path = FILE_PATH / "config.json"
cert_path = FILE_PATH.resolve() / "cert.pem"
key_path = FILE_PATH.resolve() / "private.key"


def http_request(url, data=None, headers=None, timeout=10, method=None):
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "Mozilla/5.0", **(headers or {})},
        method=method or ("POST" if data is not None else "GET"),
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def post_json(url, payload, timeout=15):
    return http_request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )


def delete_nodes():
    """Ask UPLOAD_URL to drop the previous run's nodes, like the original."""
    if not UPLOAD_URL or not sub_path.exists():
        return
    try:
        old = base64.b64decode(sub_path.read_text(encoding="utf-8")).decode("utf-8", "ignore")
        nodes = [x for x in old.splitlines()
                 if re.match(r"(vless|vmess|trojan|hysteria2|socks)://", x)]
        if nodes:
            post_json(UPLOAD_URL + "/api/delete-nodes", {"nodes": nodes})
    except Exception:
        pass


def cleanup_old_binaries():
    manifest = FILE_PATH / ".bins"
    try:
        for name in manifest.read_text().splitlines():
            target = FILE_PATH / Path(name).name
            if target.is_file():
                target.unlink()
    except OSError:
        pass
    try:
        manifest.write_text("\n".join([npm_name, web_name, bot_name, php_name]))
    except OSError:
        pass


# --- X25519 (pure Python, once at startup) ---------------------------------
def _x25519(scalar_bytes, u=9):
    p = 2 ** 255 - 19
    k = bytearray(scalar_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    n = int.from_bytes(k, "little")
    x1, x2, z2, x3, z3, swap = u, 1, 0, u, 1, 0
    a24 = 121665
    for t in range(254, -1, -1):
        bit = (n >> t) & 1
        swap ^= bit
        if swap:
            x2, x3 = x3, x2
            z2, z3 = z3, z2
        swap = bit
        a = (x2 + z2) % p
        aa = a * a % p
        b = (x2 - z2) % p
        bb = b * b % p
        e = (aa - bb) % p
        c = (x3 + z3) % p
        d = (x3 - z3) % p
        da = d * a % p
        cb = c * b % p
        x3 = (da + cb) ** 2 % p
        z3 = x1 * (da - cb) ** 2 % p
        x2 = aa * bb % p
        z2 = e * (aa + a24 * e) % p
    if swap:
        x2, x3 = x3, x2
        z2, z3 = z3, z2
    return (x2 * pow(z2, p - 2, p) % p).to_bytes(32, "little")


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def generate_or_load_key_pair():
    global private_key, public_key
    key_file = FILE_PATH / "key.txt"
    if key_file.exists():
        text = key_file.read_text(encoding="utf-8", errors="ignore")
        priv = re.search(r"PrivateKey:\s*(\S+)", text)
        pub = re.search(r"PublicKey:\s*(\S+)", text)
        if priv and pub:
            private_key, public_key = priv.group(1), pub.group(1)
            log("Private Key:", private_key)
            log("Public Key:", public_key)
            return
    raw_private = os.urandom(32)
    private_key = _b64url(raw_private)
    public_key = _b64url(_x25519(raw_private))
    key_file.write_text(f"PrivateKey: {private_key}\nPublicKey: {public_key}\n", encoding="utf-8")
    log("Private Key:", private_key)
    log("Public Key:", public_key)


def ensure_tls_certificates():
    """Return True when cert/key exist. No shared fallback key."""
    if cert_path.exists() and key_path.exists():
        return True
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            ["openssl", "ecparam", "-genkey", "-name", "prime256v1",
             "-out", str(key_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(
            ["openssl", "req", "-new", "-x509", "-days", "3650",
             "-key", str(key_path), "-out", str(cert_path),
             "-subj", "/CN=bing.com"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as exc:
        log("HY2 certificate failed (openssl missing?):", exc)
        return False


def certificate_fingerprint():
    try:
        text = cert_path.read_text(encoding="utf-8", errors="ignore")
        match = re.search(r"-----BEGIN CERTIFICATE-----([\s\S]+?)-----END CERTIFICATE-----", text)
        if not match:
            return ""
        der = base64.b64decode(re.sub(r"\s", "", match.group(1)))
        digest = hashlib.sha256(der).hexdigest().upper()
        return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))
    except Exception:
        return ""


def generate_config():
    sniffing = {"enabled": True, "destOverride": ["http", "tls", "quic"],
                "metadataOnly": False}
    config = {
        "log": {"access": "/dev/null", "error": "/dev/null", "loglevel": "none"},
        "inbounds": [
            {
                "tag": "vless-fallback-in", "port": ARGO_PORT, "listen": "::",
                "protocol": "vless",
                "settings": {
                    "clients": [{"id": UUID, "flow": "xtls-rprx-vision"}],
                    "decryption": "none",
                    "fallbacks": [
                        {"dest": 3001},
                        {"path": "/vless-argo", "dest": 3002},
                        {"path": "/vmess-argo", "dest": 3003},
                        {"path": "/trojan-argo", "dest": 3004},
                    ],
                },
                "streamSettings": {"network": "tcp"},
            },
            {
                "tag": "vless-tcp-in", "port": 3001, "listen": "127.0.0.1",
                "protocol": "vless",
                "settings": {"clients": [{"id": UUID}], "decryption": "none"},
                "streamSettings": {"network": "tcp", "security": "none"},
            },
            {
                "tag": "vless-ws-in", "port": 3002, "listen": "127.0.0.1",
                "protocol": "vless",
                "settings": {"clients": [{"id": UUID, "level": 0}],
                             "decryption": "none"},
                "streamSettings": {"network": "ws", "security": "none",
                                   "wsSettings": {"path": "/vless-argo"}},
                "sniffing": sniffing,
            },
            {
                "tag": "vmess-ws-in", "port": 3003, "listen": "127.0.0.1",
                "protocol": "vmess",
                "settings": {"clients": [{"id": UUID, "alterId": 0}]},
                "streamSettings": {"network": "ws",
                                   "wsSettings": {"path": "/vmess-argo"}},
                "sniffing": sniffing,
            },
            {
                "tag": "trojan-ws-in", "port": 3004, "listen": "127.0.0.1",
                "protocol": "trojan",
                "settings": {"clients": [{"password": UUID}]},
                "streamSettings": {"network": "ws", "security": "none",
                                   "wsSettings": {"path": "/trojan-argo"}},
                "sniffing": sniffing,
            },
        ],
        "dns": {"servers": ["https+local://8.8.8.8/dns-query"]},
        "outbounds": [
            {"protocol": "freedom", "tag": "direct"},
            {"protocol": "blackhole", "tag": "block"},
        ],
    }
    if valid_port(REALITY_PORT):
        config["inbounds"].append({
            "tag": "vless-in", "listen": "::", "port": int(REALITY_PORT),
            "protocol": "vless",
            "settings": {"clients": [{"id": UUID, "flow": "xtls-rprx-vision"}],
                         "decryption": "none"},
            "streamSettings": {
                "network": "raw", "security": "reality",
                "realitySettings": {
                    "show": False, "dest": "www.iij.ad.jp:443", "xver": 0,
                    "serverNames": ["www.iij.ad.jp"],
                    "privateKey": private_key, "shortIds": [""],
                },
            },
        })
    if valid_port(HY2_PORT):
        config["inbounds"].append({
            "tag": "hysteria-in", "listen": "::", "port": int(HY2_PORT),
            "protocol": "hysteria",
            "settings": {"version": 2, "clients": [{"auth": UUID}]},
            "streamSettings": {
                "network": "hysteria",
                "hysteriaSettings": {
                    "version": 2,
                    "masquerade": {"type": "proxy", "url": "https://bing.com"},
                },
                "security": "tls",
                "tlsSettings": {
                    "alpn": ["h3"],
                    "certificates": [{"certificateFile": str(cert_path),
                                      "keyFile": str(key_path)}],
                },
            },
        })
    if valid_port(S5_PORT):
        config["inbounds"].append({
            "tag": "s5-in", "listen": "::", "port": int(S5_PORT),
            "protocol": "socks",
            "settings": {
                "auth": "password",
                "accounts": [{"user": UUID[:8], "pass": UUID[-12:]}],
                "udp": True,
            },
        })
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")


def is_arm():
    return platform.machine().lower() in ("arm", "arm64", "aarch64")


def download(url, dest):
    log("Download", Path(dest).name, "from", url)
    tmp = Path(str(dest) + ".download")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as out:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(dest)
    log("Download", Path(dest).name, "successfully")


def fetch_binaries():
    arm = is_arm()
    primary = "https://arm64.oooen.com" if arm else "https://amd64.oooen.com"
    backup = "https://arm64.ssss.nyc.mn" if arm else "https://amd64.ssss.nyc.mn"

    def fetch(dest, suffix, override_env):
        override = env(override_env)
        urls = [override] if override else [primary + suffix, backup + suffix]
        last_error = None
        for url in urls:
            try:
                download(url, dest)
                return
            except Exception as exc:
                last_error = exc
                log("Download", Path(dest).name, "failed:", exc)
                if url != urls[-1]:
                    log("Retrying", Path(dest).name, "from backup source")
        raise last_error

    fetch(web_path, "/web", "XRAY_URL")
    if TUNNEL:
        fetch(bot_path, "/bot", "CLOUDFLARED_URL")
    if NEZHA_SERVER and NEZHA_KEY:
        if NEZHA_PORT:
            fetch(npm_path, "/agent", "NEZHA_URL")
        else:
            fetch(php_path, "/v1", "NEZHA_URL")

    for path in (npm_path, php_path, web_path, bot_path):
        if path.exists():
            path.chmod(0o755)


def run_child(name, command):
    """Start a child and restart it if it exits."""
    def worker():
        while True:
            try:
                proc = subprocess.Popen(
                    [str(c) for c in command],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                with children_lock:
                    children[name] = proc
                log(name, "is running")
                proc.wait()
                log(name, "exited", proc.returncode, "restarting in 5s")
            except Exception as exc:
                log(name, "running error:", exc)
            time.sleep(5)
    threading.Thread(target=worker, daemon=True, name=name).start()


def start_nezha():
    if not (NEZHA_SERVER and NEZHA_KEY):
        log("NEZHA variable is empty, skip running")
        return
    server = NEZHA_SERVER
    port = NEZHA_PORT
    if not port and ":" in server:
        port = server.rsplit(":", 1)[-1]
    elif port and ":" not in server:
        server = f"{server}:{port}"
    tls = port in ("443", "8443", "2096", "2087", "2083", "2053")
    if NEZHA_PORT:
        # Original /agent binary: v0 style command line.
        command = [npm_path.resolve(), "-s", f"{NEZHA_SERVER}:{NEZHA_PORT}",
                   "-p", NEZHA_KEY]
        if tls:
            command.append("--tls")
        command += ["--disable-auto-update", "--report-delay", "4",
                    "--skip-conn", "--skip-procs"]
        run_child("nezha", command)
        return
    # Original /v1 binary: config.yaml style.
    config = "\n".join([
        f"client_secret: {json.dumps(NEZHA_KEY)}",
        "debug: false",
        "disable_auto_update: true",
        "disable_command_execute: false",
        "disable_force_update: true",
        "disable_nat: false",
        "disable_send_query: false",
        "gpu: false",
        "insecure_tls: true",
        "ip_report_period: 1800",
        "report_delay: 4",
        f"server: {json.dumps(server)}",
        "skip_connection_count: true",
        "skip_procs_count: true",
        "temperature: false",
        f"tls: {'true' if tls else 'false'}",
        "use_gitee_to_upgrade: false",
        "use_ipv6_country_code: false",
        f"uuid: {json.dumps(UUID)}",
        "",
    ])
    yaml_path = FILE_PATH / "config.yaml"
    yaml_path.write_text(config, encoding="utf-8")
    run_child("nezha", [php_path.resolve(), "-c", yaml_path.resolve()])


def argo_type():
    if not ARGO_AUTH or not ARGO_DOMAIN:
        log("ARGO_DOMAIN or ARGO_AUTH is empty, use quick tunnels")
        return
    if "TunnelSecret" in ARGO_AUTH:
        (FILE_PATH / "tunnel.json").write_text(ARGO_AUTH, encoding="utf-8")
        try:
            tunnel_id = json.loads(ARGO_AUTH).get("TunnelID", "")
        except Exception:
            tunnel_id = ""
        yml = (
            f"\n  tunnel: {tunnel_id}\n"
            f"  credentials-file: {FILE_PATH / 'tunnel.json'}\n"
            "  protocol: http2\n  \n  ingress:\n"
            f"    - hostname: {ARGO_DOMAIN}\n"
            f"      service: http://localhost:{ARGO_PORT}\n"
            "      originRequest:\n"
            "        noTLSVerify: true\n"
            "    - service: http_status:404\n  "
        )
        (FILE_PATH / "tunnel.yml").write_text(yml, encoding="utf-8")
    else:
        log(f"Using token connect to tunnel, please set {ARGO_PORT} in cloudflare")


def cloudflared_command():
    base = [str(bot_path.resolve()), "tunnel", "--edge-ip-version", "auto",
            "--no-autoupdate", "--protocol", "http2"]
    if re.fullmatch(r"[A-Za-z0-9=]{120,250}", ARGO_AUTH or ""):
        return base + ["run", "--token", ARGO_AUTH]
    if "TunnelSecret" in (ARGO_AUTH or ""):
        return [str(bot_path.resolve()), "tunnel", "--edge-ip-version", "auto",
                "--config", str((FILE_PATH / "tunnel.yml").resolve()), "run"]
    return base + ["--logfile", str(boot_log_path.resolve()),
                   "--loglevel", "info",
                   "--url", f"http://localhost:{ARGO_PORT}"]


def run_cloudflared():
    fixed = bool(ARGO_AUTH and ARGO_DOMAIN)
    while True:
        proc = None
        try:
            if not fixed:
                boot_log_path.write_text("", encoding="utf-8")
            proc = subprocess.Popen(
                cloudflared_command(),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with children_lock:
                children["cloudflared"] = proc
            log("cloudflared is running")
            if fixed:
                if state["domain"] != ARGO_DOMAIN:
                    state["domain"] = ARGO_DOMAIN
                    log("ARGO_DOMAIN:", ARGO_DOMAIN)
                    generate_links(ARGO_DOMAIN)
            else:
                deadline = time.time() + 180
                while time.time() < deadline and proc.poll() is None:
                    try:
                        text = boot_log_path.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        text = ""
                    match = re.search(r"https?://([^ ]*trycloudflare\.com)/?", text)
                    if match:
                        domain = match.group(1)
                        if domain != state["domain"]:
                            state["domain"] = domain
                            log("ArgoDomain:", domain)
                            generate_links(domain)
                        break
                    time.sleep(1)
                else:
                    log("ArgoDomain not found, re-running cloudflared")
                    proc.terminate()
            proc.wait()
            log("cloudflared exited", proc.returncode, "restarting in 5s")
        except Exception as exc:
            log("cloudflared running error:", exc)
            if proc and proc.poll() is None:
                proc.terminate()
        time.sleep(5)


def get_meta_info():
    try:
        _, body = http_request("https://api.ip.sb/geoip", timeout=3)
        data = json.loads(body)
        if data.get("country_code") and data.get("isp"):
            return re.sub(r"\s+", "_", f"{data['country_code']}-{data['isp']}")
    except Exception:
        pass
    try:
        _, body = http_request("http://ip-api.com/json", timeout=3)
        data = json.loads(body)
        if data.get("status") == "success" and data.get("countryCode") and data.get("org"):
            return re.sub(r"\s+", "_", f"{data['countryCode']}-{data['org']}")
    except Exception:
        pass
    return "Unknown"


def get_server_ip():
    for url, bracket in (("http://ipv4.ip.sb", False), ("http://ipv6.ip.sb", True)):
        try:
            _, body = http_request(url, timeout=3)
            ip = body.decode().strip()
            if ip:
                return f"[{ip}]" if bracket else ip
        except Exception:
            continue
    return ""


def generate_links(argo_domain):
    global sub_content
    meta = get_meta_info()
    node_name = f"{NAME}-{meta}" if NAME else meta
    server_ip = get_server_ip()
    time.sleep(2)
    vmess = {
        "v": "2", "ps": node_name, "add": CFIP, "port": CFPORT, "id": UUID,
        "aid": "0", "scy": "auto", "net": "ws", "type": "none",
        "host": argo_domain, "path": "/vmess-argo?ed=2560", "tls": "tls",
        "sni": argo_domain, "alpn": "", "fp": "firefox",
    }
    links = (
        f"\nvless://{UUID}@{CFIP}:{CFPORT}?encryption=none&security=tls"
        f"&sni={argo_domain}&fp=firefox&type=ws&host={argo_domain}"
        f"&path=%2Fvless-argo%3Fed%3D2560#{node_name}\n"
        f"\nvmess://{base64.b64encode(json.dumps(vmess).encode()).decode()}\n"
        f"\ntrojan://{UUID}@{CFIP}:{CFPORT}?security=tls&sni={argo_domain}"
        f"&fp=firefox&type=ws&host={argo_domain}"
        f"&path=%2Ftrojan-argo%3Fed%3D2560#{node_name}\n    "
    )
    if valid_port(HY2_PORT):
        fingerprint = certificate_fingerprint()
        pin = ("&pinSHA256=" + urllib.parse.quote(fingerprint, safe="")) if fingerprint else ""
        links += (f"\nhysteria2://{UUID}@{server_ip}:{HY2_PORT}/"
                  f"?sni=www.bing.com&insecure=0&alpn=h3&obfs=none{pin}#{node_name}")
    if valid_port(REALITY_PORT):
        links += (f"\nvless://{UUID}@{server_ip}:{REALITY_PORT}"
                  f"?encryption=none&flow=xtls-rprx-vision&security=reality"
                  f"&sni=www.iij.ad.jp&fp=firefox&pbk={public_key}"
                  f"&type=tcp&headerType=none#{node_name}")
    if valid_port(S5_PORT):
        auth = base64.b64encode(f"{UUID[:8]}:{UUID[-12:]}".encode()).decode()
        links += f"\nsocks://{auth}@{server_ip}:{S5_PORT}#{node_name}"
    sub_content = base64.b64encode(links.encode()).decode()
    log(sub_content)
    sub_path.write_text(sub_content, encoding="utf-8")
    list_path.write_text(links, encoding="utf-8")
    log(f"{FILE_PATH}/sub.txt saved successfully")
    links_ready.set()
    threading.Thread(target=upload_nodes, daemon=True).start()
    threading.Thread(target=send_telegram, daemon=True).start()
    return links


def upload_nodes():
    try:
        if UPLOAD_URL and PROJECT_URL:
            status, _ = post_json(
                UPLOAD_URL + "/api/add-subscriptions",
                {"subscription": [f"{PROJECT_URL}/{SUB_PATH}"]})
            if status == 200:
                log("Subscription uploaded successfully")
            return
        if not UPLOAD_URL or not list_path.exists():
            return
        nodes = [x for x in list_path.read_text(encoding="utf-8").splitlines()
                 if re.match(r"(vless|vmess|trojan|hysteria2|socks)://", x)]
        if not nodes:
            return
        status, _ = post_json(UPLOAD_URL + "/api/add-nodes", {"nodes": nodes})
        if status == 200:
            log("Nodes uploaded successfully")
    except Exception:
        pass


def send_telegram():
    if not BOT_TOKEN or not CHAT_ID:
        log("TG variables is empty, Skipping push nodes to TG")
        return
    domain = state["domain"]
    if domain and state["telegram_domain"] == domain:
        return
    try:
        content = sub_path.read_text(encoding="utf-8")
        escaped_name = re.sub(r"([_*\[\]()~`>#+=|{}.!-])", r"\\\1", NAME)
        post_json(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            {
                "chat_id": CHAT_ID,
                "text": f"**{escaped_name}节点推送**\n```{content}```",
                "parse_mode": "MarkdownV2",
            })
        state["telegram_domain"] = domain
        log("Telegram message sent successfully")
    except Exception as exc:
        log("Failed to send Telegram message:", exc)


def add_visit_task():
    if not AUTO_ACCESS or not PROJECT_URL:
        log("Skipping adding automatic access task")
        return
    try:
        post_json("https://oooo.serv00.net/add-url", {"url": PROJECT_URL})
        log("automatic access task added successfully")
    except Exception as exc:
        log("Add automatic access task faild:", exc)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/" + SUB_PATH:
            content = sub_content
            if not content:
                try:
                    content = sub_path.read_text(encoding="utf-8")
                except OSError:
                    content = None
            if content:
                self.respond(200, content.encode(), "text/plain; charset=utf-8")
            else:
                self.respond(
                    503,
                    b"Subscription content not yet available, please try again later.",
                    "text/plain; charset=utf-8")
            return
        if path == "/":
            self.respond(200, INDEX_HTML, "text/html; charset=utf-8")
            return
        self.respond(404, b"Not Found", "text/plain; charset=utf-8")

    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start_server():
    global HY2_PORT
    try:
        if UUID == "550e8400-e29b-41d4-a716-446655440000":
            log("WARNING: UUID is the public default, set your own UUID")
        argo_type()
        delete_nodes()
        cleanup_old_binaries()
        if valid_port(REALITY_PORT):
            generate_or_load_key_pair()
        if valid_port(HY2_PORT) and not ensure_tls_certificates():
            HY2_PORT = ""
        generate_config()
        fetch_binaries()
        start_nezha()
        run_child("xray", [web_path.resolve(), "-c", config_path.resolve()])
        time.sleep(1)
        if TUNNEL:
            threading.Thread(target=run_cloudflared, daemon=True,
                             name="cloudflared").start()
            links_ready.wait(timeout=60)
        else:
            domain = DOMAIN or ARGO_DOMAIN or "localhost"
            state["domain"] = domain
            generate_links(domain)
        add_visit_task()
        always_log("App is running")
    except Exception as exc:
        log("Error in startserver:", exc)


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=start_server, daemon=True).start()
    always_log(f"http server is running on {PORT}!")

    def stop(signum, frame):
        with children_lock:
            procs = list(children.values())
        for proc in procs:
            try:
                proc.terminate()
            except Exception:
                pass
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        server.serve_forever()
    finally:
        stop(None, None)


if __name__ == "__main__":
    main()
