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

INDEX_HTML = base64.b64decode(
    "PCFkb2N0eXBlIGh0bWw+PGh0bWwgbGFuZz0iZW4iPjxoZWFkPjxtZXRhIGNoYXJzZXQ9InV0Zi04"
    "Ij48bWV0YSBuYW1lPSJ2aWV3cG9ydCIgY29udGVudD0id2lkdGg9ZGV2aWNlLXdpZHRoLGluaXRp"
    "YWwtc2NhbGU9MSI+PHRpdGxlPk5vcnRoYnJpZGdlIFN0dWRpbyDigJQgU29mdHdhcmUgZm9yIGdy"
    "b3dpbmcgdGVhbXM8L3RpdGxlPjxtZXRhIG5hbWU9ImRlc2NyaXB0aW9uIiBjb250ZW50PSJOb3J0"
    "aGJyaWRnZSBTdHVkaW8gZGVzaWducywgYnVpbGRzIGFuZCBtYWludGFpbnMgd2ViIHNvZnR3YXJl"
    "IGZvciBzbWFsbCBhbmQgbWlkLXNpemVkIGNvbXBhbmllcy4iPjxzdHlsZT4KKntib3gtc2l6aW5n"
    "OmJvcmRlci1ib3h9Ym9keXttYXJnaW46MDtmb250LWZhbWlseTpJbnRlcixzeXN0ZW0tdWksLWFw"
    "cGxlLXN5c3RlbSxTZWdvZSBVSSxSb2JvdG8sc2Fucy1zZXJpZjtjb2xvcjojMTcyMDJhO2JhY2tn"
    "cm91bmQ6I2ZiZmNmZTtsaW5lLWhlaWdodDoxLjZ9YXtjb2xvcjppbmhlcml0O3RleHQtZGVjb3Jh"
    "dGlvbjpub25lfS53cmFwe21heC13aWR0aDoxMTIwcHg7bWFyZ2luOmF1dG87cGFkZGluZzowIDIy"
    "cHh9aGVhZGVye3Bvc2l0aW9uOnN0aWNreTt0b3A6MDtiYWNrZ3JvdW5kOnJnYmEoMjU1LDI1NSwy"
    "NTUsLjk0KTtiYWNrZHJvcC1maWx0ZXI6Ymx1cig4cHgpO2JvcmRlci1ib3R0b206MXB4IHNvbGlk"
    "ICNlNmViZjI7ei1pbmRleDo5fS5uYXZ7ZGlzcGxheTpmbGV4O2FsaWduLWl0ZW1zOmNlbnRlcjtq"
    "dXN0aWZ5LWNvbnRlbnQ6c3BhY2UtYmV0d2VlbjtoZWlnaHQ6NjhweH0ubG9nb3tmb250LXdlaWdo"
    "dDo4MDA7Zm9udC1zaXplOjIwcHh9LmxvZ28gc3Bhbntjb2xvcjojMjU2M2VifS5saW5rc3tkaXNw"
    "bGF5OmZsZXg7Z2FwOjI2cHg7Zm9udC1zaXplOjE1cHh9LmxpbmtzIGE6aG92ZXJ7Y29sb3I6IzI1"
    "NjNlYn0uYnRue2Rpc3BsYXk6aW5saW5lLWJsb2NrO2JhY2tncm91bmQ6IzI1NjNlYjtjb2xvcjoj"
    "ZmZmO3BhZGRpbmc6MTFweCAyMHB4O2JvcmRlci1yYWRpdXM6OXB4O2ZvbnQtd2VpZ2h0OjYwMDti"
    "b3JkZXI6MDtjdXJzb3I6cG9pbnRlcn0uYnRuLmFsdHtiYWNrZ3JvdW5kOiNmZmY7Y29sb3I6IzE3"
    "MjAyYTtib3JkZXI6MXB4IHNvbGlkICNjZmQ4ZTN9Lm1lbnV7ZGlzcGxheTpub25lO2JhY2tncm91"
    "bmQ6bm9uZTtib3JkZXI6MDtmb250LXNpemU6MjRweH0uaGVyb3twYWRkaW5nOjg0cHggMCA2NHB4"
    "O2JhY2tncm91bmQ6bGluZWFyLWdyYWRpZW50KDE4MGRlZywjZWVmNGZmLCNmYmZjZmUpfS5leWVi"
    "cm93e2NvbG9yOiMyNTYzZWI7Zm9udC13ZWlnaHQ6NzAwO2xldHRlci1zcGFjaW5nOi4wOGVtO3Rl"
    "eHQtdHJhbnNmb3JtOnVwcGVyY2FzZTtmb250LXNpemU6MTNweH1oMXtmb250LXNpemU6NTJweDts"
    "aW5lLWhlaWdodDoxLjA4O21hcmdpbjoxNHB4IDA7bWF4LXdpZHRoOjc2MHB4fWgye2ZvbnQtc2l6"
    "ZTozNHB4O2xpbmUtaGVpZ2h0OjEuMjttYXJnaW46MCAwIDE0cHh9aDN7bWFyZ2luOjAgMCA4cHh9"
    "LmxlYWR7Zm9udC1zaXplOjE5cHg7Y29sb3I6IzRiNWE2YTttYXgtd2lkdGg6NjgwcHh9LmFjdGlv"
    "bnN7ZGlzcGxheTpmbGV4O2dhcDoxMnB4O21hcmdpbjoyOHB4IDA7ZmxleC13cmFwOndyYXB9LnRy"
    "dXN0e2NvbG9yOiM2ODc3OGE7Zm9udC1zaXplOjE0cHh9LmdyaWR7ZGlzcGxheTpncmlkO2dyaWQt"
    "dGVtcGxhdGUtY29sdW1uczpyZXBlYXQoMywxZnIpO2dhcDoyMHB4fS5ncmlkMntkaXNwbGF5Omdy"
    "aWQ7Z3JpZC10ZW1wbGF0ZS1jb2x1bW5zOjFmciAxZnI7Z2FwOjM2cHg7YWxpZ24taXRlbXM6Y2Vu"
    "dGVyfXNlY3Rpb257cGFkZGluZzo3MnB4IDB9LmNhcmR7YmFja2dyb3VuZDojZmZmO2JvcmRlcjox"
    "cHggc29saWQgI2UzZWFmMztib3JkZXItcmFkaXVzOjE2cHg7cGFkZGluZzoyNnB4O2JveC1zaGFk"
    "b3c6MCA4cHggMzBweCByZ2JhKDIzLDMyLDQyLC4wNSl9Lmljb257d2lkdGg6NDRweDtoZWlnaHQ6"
    "NDRweDtib3JkZXItcmFkaXVzOjExcHg7YmFja2dyb3VuZDojZThlZmZmO2NvbG9yOiMyNTYzZWI7"
    "ZGlzcGxheTpncmlkO3BsYWNlLWl0ZW1zOmNlbnRlcjtmb250LXdlaWdodDo4MDA7bWFyZ2luLWJv"
    "dHRvbToxNnB4fS5tdXRlZHtjb2xvcjojNWI2YjdkfS5zdGF0c3tkaXNwbGF5OmdyaWQ7Z3JpZC10"
    "ZW1wbGF0ZS1jb2x1bW5zOnJlcGVhdCg0LDFmcik7Z2FwOjE4cHg7dGV4dC1hbGlnbjpjZW50ZXJ9"
    "Lm51bXtmb250LXNpemU6MzhweDtmb250LXdlaWdodDo4MDA7Y29sb3I6IzI1NjNlYn0uZGFzaHti"
    "YWNrZ3JvdW5kOiMxMDE4Mjc7Y29sb3I6I2RiZTdmZjtib3JkZXItcmFkaXVzOjE4cHg7cGFkZGlu"
    "ZzoyNHB4fS5iYXJ7aGVpZ2h0OjEwcHg7YmFja2dyb3VuZDojMjQzNDRkO2JvcmRlci1yYWRpdXM6"
    "OTlweDttYXJnaW46MTJweCAwfS5iYXIgaXtkaXNwbGF5OmJsb2NrO2hlaWdodDoxMDAlO2JhY2tn"
    "cm91bmQ6IzRmOGNmZjtib3JkZXItcmFkaXVzOjk5cHh9LnRhYnN7ZGlzcGxheTpmbGV4O2dhcDox"
    "MHB4O2ZsZXgtd3JhcDp3cmFwO21hcmdpbjoyMnB4IDB9LnRhYntwYWRkaW5nOjhweCAxNnB4O2Jv"
    "cmRlcjoxcHggc29saWQgI2NmZDhlMztiYWNrZ3JvdW5kOiNmZmY7Ym9yZGVyLXJhZGl1czo5OXB4"
    "O2N1cnNvcjpwb2ludGVyfS50YWIub257YmFja2dyb3VuZDojMTcyMDJhO2NvbG9yOiNmZmZ9LnF1"
    "b3Rle2ZvbnQtc2l6ZToyMnB4O2xpbmUtaGVpZ2h0OjEuNX0ucGVyc29ue2Rpc3BsYXk6ZmxleDtn"
    "YXA6MTJweDthbGlnbi1pdGVtczpjZW50ZXI7bWFyZ2luLXRvcDoxOHB4fS5hdmF7d2lkdGg6NDZw"
    "eDtoZWlnaHQ6NDZweDtib3JkZXItcmFkaXVzOjUwJTtiYWNrZ3JvdW5kOiNkYmVhZmU7Y29sb3I6"
    "IzFkNGVkODtkaXNwbGF5OmdyaWQ7cGxhY2UtaXRlbXM6Y2VudGVyO2ZvbnQtd2VpZ2h0OjgwMH0u"
    "cHJpY2V7Zm9udC1zaXplOjQwcHg7Zm9udC13ZWlnaHQ6ODAwfS5wcmljZSBzbWFsbHtmb250LXNp"
    "emU6MTVweDtjb2xvcjojNjg3NzhhfS5jaGVja3tsaXN0LXN0eWxlOm5vbmU7cGFkZGluZzowfS5j"
    "aGVjayBsaXtwYWRkaW5nOjZweCAwfS5jaGVjayBsaTpiZWZvcmV7Y29udGVudDoi4pyTICI7Y29s"
    "b3I6IzE2YTM0YTtmb250LXdlaWdodDo4MDB9LmZhcXtib3JkZXItYm90dG9tOjFweCBzb2xpZCAj"
    "ZTNlYWYzfS5mYXEgYnV0dG9ue3dpZHRoOjEwMCU7dGV4dC1hbGlnbjpsZWZ0O2JhY2tncm91bmQ6"
    "bm9uZTtib3JkZXI6MDtwYWRkaW5nOjE4cHggMDtmb250LXNpemU6MTdweDtmb250LXdlaWdodDo2"
    "NTA7Y3Vyc29yOnBvaW50ZXJ9LmZhcSBkaXZ7ZGlzcGxheTpub25lO3BhZGRpbmc6MCAwIDE4cHg7"
    "Y29sb3I6IzViNmI3ZH0uZmFxLm9wZW4gZGl2e2Rpc3BsYXk6YmxvY2t9aW5wdXQsc2VsZWN0LHRl"
    "eHRhcmVhe3dpZHRoOjEwMCU7cGFkZGluZzoxMnB4O2JvcmRlcjoxcHggc29saWQgI2NmZDhlMzti"
    "b3JkZXItcmFkaXVzOjlweDttYXJnaW46NnB4IDAgMTZweDtmb250OmluaGVyaXR9bGFiZWx7Zm9u"
    "dC13ZWlnaHQ6NjAwO2ZvbnQtc2l6ZToxNHB4fS5va3tkaXNwbGF5Om5vbmU7YmFja2dyb3VuZDoj"
    "ZWNmZGY1O2JvcmRlcjoxcHggc29saWQgI2E3ZjNkMDtwYWRkaW5nOjE0cHg7Ym9yZGVyLXJhZGl1"
    "czoxMHB4O2NvbG9yOiMwNjVmNDZ9Zm9vdGVye2JhY2tncm91bmQ6IzEwMTgyNztjb2xvcjojYzdk"
    "MmUwO3BhZGRpbmc6NTZweCAwIDI4cHh9LmZvb3R7ZGlzcGxheTpncmlkO2dyaWQtdGVtcGxhdGUt"
    "Y29sdW1uczoyZnIgMWZyIDFmciAxZnI7Z2FwOjI4cHh9Zm9vdGVyIGF7ZGlzcGxheTpibG9jaztw"
    "YWRkaW5nOjRweCAwfWZvb3RlciBhOmhvdmVye2NvbG9yOiNmZmZ9LnNtYWxse2ZvbnQtc2l6ZTox"
    "M3B4O2NvbG9yOiM4ZmExYjh9LnZpZXd7ZGlzcGxheTpub25lfS52aWV3Lm9ue2Rpc3BsYXk6Ymxv"
    "Y2t9LmNvb2tpZXtwb3NpdGlvbjpmaXhlZDtsZWZ0OjE4cHg7cmlnaHQ6MThweDtib3R0b206MThw"
    "eDttYXgtd2lkdGg6NzIwcHg7bWFyZ2luOmF1dG87YmFja2dyb3VuZDojMTcyMDJhO2NvbG9yOiNm"
    "ZmY7Ym9yZGVyLXJhZGl1czoxNHB4O3BhZGRpbmc6MTZweCAxOHB4O2Rpc3BsYXk6ZmxleDtnYXA6"
    "MTZweDthbGlnbi1pdGVtczpjZW50ZXI7anVzdGlmeS1jb250ZW50OnNwYWNlLWJldHdlZW47Ym94"
    "LXNoYWRvdzowIDE2cHggNDBweCByZ2JhKDAsMCwwLC4yNSl9QG1lZGlhKG1heC13aWR0aDo4MjBw"
    "eCl7Lmxpbmtze2Rpc3BsYXk6bm9uZTtwb3NpdGlvbjphYnNvbHV0ZTt0b3A6NjhweDtsZWZ0OjA7"
    "cmlnaHQ6MDtiYWNrZ3JvdW5kOiNmZmY7ZmxleC1kaXJlY3Rpb246Y29sdW1uO3BhZGRpbmc6MThw"
    "eCAyMnB4O2JvcmRlci1ib3R0b206MXB4IHNvbGlkICNlNmViZjJ9LmxpbmtzLm9wZW57ZGlzcGxh"
    "eTpmbGV4fS5tZW51e2Rpc3BsYXk6YmxvY2t9aDF7Zm9udC1zaXplOjM4cHh9LmdyaWQsLmdyaWQy"
    "LC5zdGF0cywuZm9vdHtncmlkLXRlbXBsYXRlLWNvbHVtbnM6MWZyfS5oZXJve3BhZGRpbmc6NTRw"
    "eCAwfX0KPC9zdHlsZT48L2hlYWQ+PGJvZHk+CjxoZWFkZXI+PGRpdiBjbGFzcz0id3JhcCBuYXYi"
    "PjxhIGNsYXNzPSJsb2dvIiBocmVmPSIjaG9tZSI+Tm9ydGhicmlkZ2U8c3Bhbj4uPC9zcGFuPjwv"
    "YT48bmF2IGNsYXNzPSJsaW5rcyIgaWQ9ImxpbmtzIj48YSBocmVmPSIjc2VydmljZXMiPlNlcnZp"
    "Y2VzPC9hPjxhIGhyZWY9IiN3b3JrIj5Xb3JrPC9hPjxhIGhyZWY9IiNhYm91dCI+QWJvdXQ8L2E+"
    "PGEgaHJlZj0iI3ByaWNpbmciPlByaWNpbmc8L2E+PGEgaHJlZj0iI2luc2lnaHRzIj5JbnNpZ2h0"
    "czwvYT48YSBocmVmPSIjZmFxIj5GQVE8L2E+PGEgaHJlZj0iI2NvbnRhY3QiPkNvbnRhY3Q8L2E+"
    "PC9uYXY+PGRpdj48YSBjbGFzcz0iYnRuIiBocmVmPSIjY29udGFjdCI+Qm9vayBhIGNhbGw8L2E+"
    "IDxidXR0b24gY2xhc3M9Im1lbnUiIGlkPSJtZW51Ij7imLA8L2J1dHRvbj48L2Rpdj48L2Rpdj48"
    "L2hlYWRlcj4KCjxtYWluIGlkPSJob21lIiBjbGFzcz0idmlldyI+CjxkaXYgY2xhc3M9Imhlcm8i"
    "PjxkaXYgY2xhc3M9IndyYXAgZ3JpZDIiPjxkaXY+PGRpdiBjbGFzcz0iZXllYnJvdyI+U29mdHdh"
    "cmUgc3R1ZGlvIMK3IEx1Z2FubyAmIHJlbW90ZTwvZGl2PjxoMT5XZSBidWlsZCBjYWxtLCByZWxp"
    "YWJsZSBzb2Z0d2FyZSBmb3IgZ3Jvd2luZyB0ZWFtcy48L2gxPjxwIGNsYXNzPSJsZWFkIj5Ob3J0"
    "aGJyaWRnZSBkZXNpZ25zLCBkZXZlbG9wcyBhbmQgbWFpbnRhaW5zIHdlYiBwbGF0Zm9ybXMsIGlu"
    "dGVybmFsIHRvb2xzIGFuZCBjdXN0b21lciBwb3J0YWxzIOKAlCB3aXRob3V0IHRoZSBhZ2VuY3kg"
    "dGhlYXRyZS48L3A+PGRpdiBjbGFzcz0iYWN0aW9ucyI+PGEgY2xhc3M9ImJ0biIgaHJlZj0iI2Nv"
    "bnRhY3QiPlN0YXJ0IGEgcHJvamVjdDwvYT48YSBjbGFzcz0iYnRuIGFsdCIgaHJlZj0iI3dvcmsi"
    "PlNlZSBvdXIgd29yazwvYT48L2Rpdj48cCBjbGFzcz0idHJ1c3QiPlRydXN0ZWQgYnkgb3BlcmF0"
    "aW9ucywgbG9naXN0aWNzIGFuZCBwcm9mZXNzaW9uYWwtc2VydmljZSB0ZWFtcyBhY3Jvc3MgRXVy"
    "b3BlIHNpbmNlIDIwMTcuPC9wPjwvZGl2Pgo8ZGl2IGNsYXNzPSJkYXNoIj48c3Ryb25nPkNsaWVu"
    "dCBwb3J0YWwg4oCUIHdlZWtseSBvdmVydmlldzwvc3Ryb25nPjxwIGNsYXNzPSJzbWFsbCI+QWN0"
    "aXZlIHByb2plY3RzPC9wPjxkaXYgY2xhc3M9ImJhciI+PGkgc3R5bGU9IndpZHRoOjgyJSI+PC9p"
    "PjwvZGl2PjxwIGNsYXNzPSJzbWFsbCI+UmVsZWFzZXMgc2hpcHBlZDwvcD48ZGl2IGNsYXNzPSJi"
    "YXIiPjxpIHN0eWxlPSJ3aWR0aDo2NCUiPjwvaT48L2Rpdj48cCBjbGFzcz0ic21hbGwiPlN1cHBv"
    "cnQgcmVzcG9uc2U8L3A+PGRpdiBjbGFzcz0iYmFyIj48aSBzdHlsZT0id2lkdGg6OTMlIj48L2k+"
    "PC9kaXY+PHA+VXB0aW1lIGxhc3QgOTAgZGF5cyZuYnNwOyA8c3Ryb25nPjk5Ljk4JTwvc3Ryb25n"
    "PjwvcD48L2Rpdj48L2Rpdj48L2Rpdj4KPHNlY3Rpb24+PGRpdiBjbGFzcz0id3JhcCI+PGRpdiBj"
    "bGFzcz0ic3RhdHMiPgo8ZGl2PjxkaXYgY2xhc3M9Im51bSIgZGF0YS1uPSI4NCI+MDwvZGl2Pjxw"
    "IGNsYXNzPSJtdXRlZCI+UHJvamVjdHMgZGVsaXZlcmVkPC9wPjwvZGl2PjxkaXY+PGRpdiBjbGFz"
    "cz0ibnVtIiBkYXRhLW49IjM3Ij4wPC9kaXY+PHAgY2xhc3M9Im11dGVkIj5Mb25nLXRlcm0gY2xp"
    "ZW50czwvcD48L2Rpdj48ZGl2PjxkaXYgY2xhc3M9Im51bSIgZGF0YS1uPSI5Ij4wPC9kaXY+PHAg"
    "Y2xhc3M9Im11dGVkIj5ZZWFycyBpbiBidXNpbmVzczwvcD48L2Rpdj48ZGl2PjxkaXYgY2xhc3M9"
    "Im51bSIgZGF0YS1uPSIxNCI+MDwvZGl2PjxwIGNsYXNzPSJtdXRlZCI+UGVvcGxlIG9uIHRoZSB0"
    "ZWFtPC9wPjwvZGl2PjwvZGl2PjwvZGl2Pjwvc2VjdGlvbj4KPHNlY3Rpb24gc3R5bGU9InBhZGRp"
    "bmctdG9wOjAiPjxkaXYgY2xhc3M9IndyYXAiPjxoMj5XaGF0IHdlIGRvPC9oMj48cCBjbGFzcz0i"
    "bGVhZCI+VGhyZWUgc2VydmljZXMsIGRvbmUgcHJvcGVybHkuPC9wPjxkaXYgY2xhc3M9ImdyaWQi"
    "Pgo8ZGl2IGNsYXNzPSJjYXJkIj48ZGl2IGNsYXNzPSJpY29uIj4wMTwvZGl2PjxoMz5XZWIgcGxh"
    "dGZvcm1zPC9oMz48cCBjbGFzcz0ibXV0ZWQiPkN1c3RvbWVyIHBvcnRhbHMsIGJvb2tpbmcgc3lz"
    "dGVtcyBhbmQgZGFzaGJvYXJkcyB0aGF0IHN0YXkgZmFzdCBhcyB5b3UgZ3Jvdy48L3A+PGEgaHJl"
    "Zj0iI3NlcnZpY2VzIj48c3Ryb25nPkV4cGxvcmUg4oaSPC9zdHJvbmc+PC9hPjwvZGl2Pgo8ZGl2"
    "IGNsYXNzPSJjYXJkIj48ZGl2IGNsYXNzPSJpY29uIj4wMjwvZGl2PjxoMz5JbnRlcm5hbCB0b29s"
    "czwvaDM+PHAgY2xhc3M9Im11dGVkIj5SZXBsYWNlIHNwcmVhZHNoZWV0cyBhbmQgbWFudWFsIGhh"
    "bmRvZmZzIHdpdGggdG9vbHMgeW91ciB0ZWFtIGFjdHVhbGx5IGVuam95cy48L3A+PGEgaHJlZj0i"
    "I3NlcnZpY2VzIj48c3Ryb25nPkV4cGxvcmUg4oaSPC9zdHJvbmc+PC9hPjwvZGl2Pgo8ZGl2IGNs"
    "YXNzPSJjYXJkIj48ZGl2IGNsYXNzPSJpY29uIj4wMzwvZGl2PjxoMz5DYXJlICYgbWFpbnRlbmFu"
    "Y2U8L2gzPjxwIGNsYXNzPSJtdXRlZCI+TW9uaXRvcmluZywgdXBkYXRlcywgYmFja3VwcyBhbmQg"
    "c21hbGwgaW1wcm92ZW1lbnRzIGV2ZXJ5IG1vbnRoLjwvcD48YSBocmVmPSIjcHJpY2luZyI+PHN0"
    "cm9uZz5TZWUgcGxhbnMg4oaSPC9zdHJvbmc+PC9hPjwvZGl2PjwvZGl2PjwvZGl2Pjwvc2VjdGlv"
    "bj4KPHNlY3Rpb24gc3R5bGU9ImJhY2tncm91bmQ6I2YyZjZmYyI+PGRpdiBjbGFzcz0id3JhcCI+"
    "PGgyPkNsaWVudHMgc2F5IGl0IGJldHRlcjwvaDI+PGRpdiBjbGFzcz0iY2FyZCI+PHAgY2xhc3M9"
    "InF1b3RlIiBpZD0icXVvdGUiPjwvcD48ZGl2IGNsYXNzPSJwZXJzb24iPjxkaXYgY2xhc3M9ImF2"
    "YSIgaWQ9ImF2YSI+PC9kaXY+PGRpdj48c3Ryb25nIGlkPSJxbmFtZSI+PC9zdHJvbmc+PGRpdiBj"
    "bGFzcz0ibXV0ZWQiIGlkPSJxcm9sZSI+PC9kaXY+PC9kaXY+PC9kaXY+PGRpdiBjbGFzcz0iYWN0"
    "aW9ucyI+PGJ1dHRvbiBjbGFzcz0iYnRuIGFsdCIgaWQ9InByZXYiPuKGkCBQcmV2aW91czwvYnV0"
    "dG9uPjxidXR0b24gY2xhc3M9ImJ0biBhbHQiIGlkPSJuZXh0Ij5OZXh0IOKGkjwvYnV0dG9uPjwv"
    "ZGl2PjwvZGl2PjwvZGl2Pjwvc2VjdGlvbj4KPHNlY3Rpb24+PGRpdiBjbGFzcz0id3JhcCI+PGRp"
    "diBjbGFzcz0iZXllYnJvdyI+SW5kdXN0cmllczwvZGl2PjxoMj5XaGVyZSBvdXIgc29mdHdhcmUg"
    "cnVucyBldmVyeSBkYXk8L2gyPjxkaXYgY2xhc3M9ImdyaWQiPgo8ZGl2IGNsYXNzPSJjYXJkIj48"
    "aDM+TG9naXN0aWNzICYgb3BlcmF0aW9uczwvaDM+PHAgY2xhc3M9Im11dGVkIj5TaGlwbWVudCB0"
    "cmFja2luZywgd2FyZWhvdXNlIHdvcmtmbG93cywgZHJpdmVyIHJlcG9ydGluZyBhbmQgY3VzdG9t"
    "ZXIgbm90aWZpY2F0aW9ucy4gV2UgaW50ZWdyYXRlIHdpdGggdGhlIGNhcnJpZXJzIGFuZCBFUlAg"
    "c3lzdGVtcyB5b3UgYWxyZWFkeSB1c2UgaW5zdGVhZCBvZiByZXBsYWNpbmcgdGhlbS48L3A+PC9k"
    "aXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz5Qcm9mZXNzaW9uYWwgc2VydmljZXM8L2gzPjxwIGNs"
    "YXNzPSJtdXRlZCI+RG9jdW1lbnQgd29ya2Zsb3dzLCBjbGllbnQgb25ib2FyZGluZyBhbmQgZGVh"
    "ZGxpbmUgbWFuYWdlbWVudCBmb3IgZmlkdWNpYXJpZXMsIGxhdyBmaXJtcyBhbmQgY29uc3VsdGFu"
    "Y2llcyB3aG8gY2Fubm90IGFmZm9yZCBsb3N0IGZpbGVzIG9yIG1pc3NlZCBkYXRlcy48L3A+PC9k"
    "aXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz5IZWFsdGhjYXJlICYgY2xpbmljczwvaDM+PHAgY2xh"
    "c3M9Im11dGVkIj5BcHBvaW50bWVudCBzY2hlZHVsaW5nLCByZWNhbGwgcmVtaW5kZXJzIGFuZCBp"
    "bnRha2UgZm9ybXMsIGJ1aWx0IHdpdGggcHJpdmFjeSBhbmQgYXVkaXQgdHJhaWxzIGZyb20gdGhl"
    "IGZpcnN0IHNrZXRjaCwgbm90IGJvbHRlZCBvbiBsYXRlci48L3A+PC9kaXY+CjxkaXYgY2xhc3M9"
    "ImNhcmQiPjxoMz5Ib3NwaXRhbGl0eTwvaDM+PHAgY2xhc3M9Im11dGVkIj5EaXJlY3QgYm9va2lu"
    "ZywgbXVsdGlsaW5ndWFsIGd1ZXN0IGNvbW11bmljYXRpb24gYW5kIGJhY2stb2ZmaWNlIHRvb2xz"
    "IGZvciBob3RlbHMgdGhhdCB3YW50IGZld2VyIGNvbW1pc3Npb25zIGFuZCBoYXBwaWVyIGd1ZXN0"
    "cy48L3A+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz5Db25zdHJ1Y3Rpb248L2gzPjxwIGNs"
    "YXNzPSJtdXRlZCI+T2ZmbGluZS1maXJzdCBzaXRlIHJlcG9ydGluZywgcGhvdG8gZG9jdW1lbnRh"
    "dGlvbiBhbmQgYXBwcm92YWwgZmxvd3MgdGhhdCB3b3JrIGluIGEgYmFzZW1lbnQgd2l0aCBubyBz"
    "aWduYWwgYW5kIHN5bmMgd2hlbiBpdCByZXR1cm5zLjwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2Fy"
    "ZCI+PGgzPlJldGFpbCAmIGUtY29tbWVyY2U8L2gzPjxwIGNsYXNzPSJtdXRlZCI+U3RvcmVmcm9u"
    "dHMsIGludmVudG9yeSBzeW5jIGFuZCBjYXJlIHBsYW5zIHRoYXQga2VlcCBzZWFzb25hbCBwZWFr"
    "cyBib3Jpbmcg4oCUIGluIHRoZSBiZXN0IHBvc3NpYmxlIHdheS48L3A+PC9kaXY+PC9kaXY+PC9k"
    "aXY+PC9zZWN0aW9uPgo8c2VjdGlvbiBzdHlsZT0iYmFja2dyb3VuZDojZjJmNmZjIj48ZGl2IGNs"
    "YXNzPSJ3cmFwIj48ZGl2IGNsYXNzPSJleWVicm93Ij5Ib3cgd2Ugd29yazwvZGl2PjxoMj5Gcm9t"
    "IGZpcnN0IGNhbGwgdG8gbGF1bmNoLCBpbiB0aGUgb3BlbjwvaDI+PGRpdiBjbGFzcz0iZ3JpZCI+"
    "CjxkaXYgY2xhc3M9ImNhcmQiPjxkaXYgY2xhc3M9Imljb24iPjE8L2Rpdj48aDM+RGlzY292ZXJ5"
    "ICh3ZWVrIDEpPC9oMz48cCBjbGFzcz0ibXV0ZWQiPldlIGludGVydmlldyB0aGUgcGVvcGxlIHdo"
    "byB3aWxsIHVzZSB0aGUgc3lzdGVtLCBtYXAgdGhlIGN1cnJlbnQgcHJvY2VzcywgYW5kIHdyaXRl"
    "IGRvd24gd2hhdCBzdWNjZXNzIGxvb2tzIGxpa2UgaW4gbnVtYmVycy48L3A+PC9kaXY+CjxkaXYg"
    "Y2xhc3M9ImNhcmQiPjxkaXYgY2xhc3M9Imljb24iPjI8L2Rpdj48aDM+UHJvdG90eXBlICh3ZWVr"
    "cyAy4oCTMyk8L2gzPjxwIGNsYXNzPSJtdXRlZCI+Q2xpY2thYmxlIHNjcmVlbnMgd2l0aCB5b3Vy"
    "IHJlYWwgZGF0YSBzaGFwZXMuIFlvdSByZWFjdCB0byBzb21ldGhpbmcgY29uY3JldGUgYmVmb3Jl"
    "IHdlIHdyaXRlIHByb2R1Y3Rpb24gY29kZS48L3A+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxk"
    "aXYgY2xhc3M9ImNhcmQiIHN0eWxlPSJib3JkZXI6MDtib3gtc2hhZG93Om5vbmU7cGFkZGluZzow"
    "Ij48ZGl2IGNsYXNzPSJpY29uIj4zPC9kaXY+PGgzPkJ1aWxkIGluIHdlZWtseSBkZW1vczwvaDM+"
    "PHAgY2xhc3M9Im11dGVkIj5FdmVyeSBGcmlkYXkgeW91IGdldCBhIHdvcmtpbmcgYnVpbGQgb24g"
    "YSBzdGFnaW5nIGxpbmssIGEgc2hvcnQgY2hhbmdlbG9nLCBhbmQgdGhlIG5leHQgd2VlaydzIHBs"
    "YW4uIE5vIGJpZyByZXZlYWwgYXQgdGhlIGVuZC48L3A+PC9kaXY+PC9kaXY+CjxkaXYgY2xhc3M9"
    "ImNhcmQiPjxkaXYgY2xhc3M9Imljb24iPjQ8L2Rpdj48aDM+TGF1bmNoICYgdHJhaW5pbmc8L2gz"
    "PjxwIGNsYXNzPSJtdXRlZCI+V2UgbWlncmF0ZSBkYXRhLCB0cmFpbiB5b3VyIHRlYW0gaW4gdHdv"
    "IHNob3J0IHNlc3Npb25zLCBhbmQgc3RheSBvbiBjYWxsIHRocm91Z2ggdGhlIGZpcnN0IHdlZWtz"
    "IG9mIHJlYWwgdXNlLjwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGRpdiBjbGFzcz0iaWNv"
    "biI+NTwvZGl2PjxoMz5NZWFzdXJlPC9oMz48cCBjbGFzcz0ibXV0ZWQiPlRoaXJ0eSBkYXlzIGFm"
    "dGVyIGxhdW5jaCB3ZSBjb21wYXJlIHRoZSBudW1iZXJzIHdlIGFncmVlZCBvbiBpbiBkaXNjb3Zl"
    "cnkgYW5kIHB1Ymxpc2ggdGhlIHJlc3VsdCB0byB5b3UsIGdvb2Qgb3IgYmFkLjwvcD48L2Rpdj4K"
    "PGRpdiBjbGFzcz0iY2FyZCI+PGRpdiBjbGFzcz0iaWNvbiI+NjwvZGl2PjxoMz5JbXByb3ZlIG1v"
    "bnRobHk8L2gzPjxwIGNsYXNzPSJtdXRlZCI+QSBwcmlvcml0aXNlZCBiYWNrbG9nLCBzbWFsbCBy"
    "ZWxlYXNlcyBldmVyeSBtb250aCwgYW5kIGEgcXVhcnRlcmx5IHJvYWRtYXAgY29udmVyc2F0aW9u"
    "IHdpdGggdGhlIHBlb3BsZSB3aG8gYnVpbHQgaXQuPC9wPjwvZGl2PjwvZGl2PjwvZGl2Pjwvc2Vj"
    "dGlvbj4KPHNlY3Rpb24+PGRpdiBjbGFzcz0id3JhcCBncmlkMiI+PGRpdj48ZGl2IGNsYXNzPSJl"
    "eWVicm93Ij5UZWNobm9sb2d5PC9kaXY+PGgyPkJvcmluZyB0ZWNobm9sb2d5LCBjaG9zZW4gb24g"
    "cHVycG9zZTwvaDI+PHAgY2xhc3M9ImxlYWQiPldlIGJ1aWxkIG9uIHByb3Zlbiwgd2VsbC1kb2N1"
    "bWVudGVkIHN0YWNrcyBzbyB5b3VyIHN5c3RlbSBjYW4gYmUgbWFpbnRhaW5lZCBieSBhbnkgY29t"
    "cGV0ZW50IHRlYW0g4oCUIGluY2x1ZGluZyB1cywgdGVuIHllYXJzIGZyb20gbm93LjwvcD48dWwg"
    "Y2xhc3M9ImNoZWNrIj48bGk+UHl0aG9uIGFuZCBOb2RlLmpzIHNlcnZpY2VzPC9saT48bGk+UG9z"
    "dGdyZVNRTCwgUmVkaXMsIG9iamVjdCBzdG9yYWdlPC9saT48bGk+RXVyb3BlYW4gY2xvdWQgcmVn"
    "aW9ucywgZGFpbHkgYmFja3VwczwvbGk+PGxpPkF1dG9tYXRlZCB0ZXN0cyBhbmQgc3RhZ2VkIHJl"
    "bGVhc2VzPC9saT48bGk+QWNjZXNzaWJpbGl0eSBjaGVja2VkIGFnYWluc3QgV0NBRyAyLjIgQUE8"
    "L2xpPjwvdWw+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz5TZWN1cml0eSAmIGNvbXBsaWFu"
    "Y2U8L2gzPjxwIGNsYXNzPSJtdXRlZCI+RW5jcnlwdGlvbiBpbiB0cmFuc2l0IGFuZCBhdCByZXN0"
    "LCBsZWFzdC1wcml2aWxlZ2UgYWNjZXNzLCBhdWRpdCBsb2dzIG9uIHNlbnNpdGl2ZSBhY3Rpb25z"
    "LCBhbmQgZGF0YS1wcm9jZXNzaW5nIGFncmVlbWVudHMgdW5kZXIgU3dpc3MgbkRTRyBhbmQgR0RQ"
    "Ui4gV2UgcnVuIHF1YXJ0ZXJseSByZXN0b3JlIGRyaWxscyDigJQgYmFja3VwcyB5b3UgaGF2ZSBu"
    "ZXZlciB0ZXN0ZWQgYXJlIGp1c3QgaG9wZS48L3A+PHAgY2xhc3M9Im11dGVkIj5JbmRlcGVuZGVu"
    "dCBwZW5ldHJhdGlvbiB0ZXN0IGV2ZXJ5IHllYXI7IHN1bW1hcnkgYXZhaWxhYmxlIHRvIGNsaWVu"
    "dHMgdW5kZXIgTkRBLjwvcD48L2Rpdj48L2Rpdj48L3NlY3Rpb24+CjxzZWN0aW9uIHN0eWxlPSJi"
    "YWNrZ3JvdW5kOiMxMDE4Mjc7Y29sb3I6I2ZmZiI+PGRpdiBjbGFzcz0id3JhcCBncmlkMiI+PGRp"
    "dj48aDI+SGF2ZSBhIHN5c3RlbSB0aGF0IGNyZWFrcyBldmVyeSBNb25kYXkgbW9ybmluZz88L2gy"
    "PjxwIHN0eWxlPSJjb2xvcjojYzdkMmUwIj5Cb29rIGEgZnJlZSAzMC1taW51dGUgY2FsbC4gV2Ug"
    "d2lsbCB0ZWxsIHlvdSBob25lc3RseSB3aGV0aGVyIHdlIGNhbiBoZWxwIOKAlCBhbmQgaWYgbm90"
    "LCB3aG8gY2FuLjwvcD48L2Rpdj48ZGl2PjxhIGNsYXNzPSJidG4iIGhyZWY9IiNjb250YWN0Ij5C"
    "b29rIGEgZnJlZSBjYWxsPC9hPjwvZGl2PjwvZGl2Pjwvc2VjdGlvbj4KPC9tYWluPgo8bWFpbiBp"
    "ZD0ic2VydmljZXMiIGNsYXNzPSJ2aWV3Ij48c2VjdGlvbj48ZGl2IGNsYXNzPSJ3cmFwIj48ZGl2"
    "IGNsYXNzPSJleWVicm93Ij5TZXJ2aWNlczwvZGl2PjxoMT5FdmVyeXRoaW5nIHlvdSBuZWVkIHRv"
    "IHNoaXAgYW5kIGtlZXAgc2hpcHBpbmcuPC9oMT48ZGl2IGNsYXNzPSJ0YWJzIiBpZD0ic3RhYnMi"
    "PjwvZGl2PjxkaXYgY2xhc3M9ImNhcmQiIGlkPSJzZGV0YWlsIj48L2Rpdj48L2Rpdj48L3NlY3Rp"
    "b24+PC9tYWluPgoKPG1haW4gaWQ9IndvcmsiIGNsYXNzPSJ2aWV3Ij48c2VjdGlvbj48ZGl2IGNs"
    "YXNzPSJ3cmFwIj48ZGl2IGNsYXNzPSJleWVicm93Ij5TZWxlY3RlZCB3b3JrPC9kaXY+PGgxPlJl"
    "Y2VudCBwcm9qZWN0czwvaDE+PGRpdiBjbGFzcz0idGFicyIgaWQ9Ind0YWJzIj48L2Rpdj48ZGl2"
    "IGNsYXNzPSJncmlkIiBpZD0id2dyaWQiPjwvZGl2PjwvZGl2Pjwvc2VjdGlvbj48L21haW4+Cgo8"
    "bWFpbiBpZD0iYWJvdXQiIGNsYXNzPSJ2aWV3Ij48c2VjdGlvbj48ZGl2IGNsYXNzPSJ3cmFwIGdy"
    "aWQyIj48ZGl2PjxkaXYgY2xhc3M9ImV5ZWJyb3ciPkFib3V0IHVzPC9kaXY+PGgxPkEgc21hbGwg"
    "dGVhbSwgb24gcHVycG9zZS48L2gxPjxwIGNsYXNzPSJsZWFkIj5XZSBzdGFydGVkIE5vcnRoYnJp"
    "ZGdlIGluIDIwMTcgYWZ0ZXIgYSBkZWNhZGUgaW5zaWRlIGxhcmdlciBhZ2VuY2llcy4gRm91cnRl"
    "ZW4gcGVvcGxlLCBubyBhY2NvdW50LW1hbmFnZXIgbGF5ZXJzOiB0aGUgcGVyc29uIHdobyBzY29w"
    "ZXMgeW91ciBwcm9qZWN0IGlzIHRoZSBwZXJzb24gd2hvIGJ1aWxkcyBpdC48L3A+PHAgY2xhc3M9"
    "Im11dGVkIj5PdXIgb2ZmaWNlIGlzIGluIEx1Z2FubywgU3dpdHplcmxhbmQuIE1vc3QgY2xpZW50"
    "cyB3b3JrIHdpdGggdXMgcmVtb3RlbHkgYWNyb3NzIEV1cm9wZWFuIHRpbWUgem9uZXMsIHdpdGgg"
    "b24tc2l0ZSB3b3Jrc2hvcHMgd2hlbiB0aGV5IGhlbHAuPC9wPjwvZGl2PjxkaXYgY2xhc3M9Imdy"
    "aWQiIHN0eWxlPSJncmlkLXRlbXBsYXRlLWNvbHVtbnM6MWZyIDFmciI+CjxkaXYgY2xhc3M9ImNh"
    "cmQiPjxkaXYgY2xhc3M9ImF2YSI+TUs8L2Rpdj48aDM+TWFydGEgS2VsbGVyPC9oMz48cCBjbGFz"
    "cz0ibXV0ZWQiPkZvdW5kZXIsIHByb2R1Y3QgbGVhZDwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2Fy"
    "ZCI+PGRpdiBjbGFzcz0iYXZhIj5EUjwvZGl2PjxoMz5EYW5pZWwgUm90aDwvaDM+PHAgY2xhc3M9"
    "Im11dGVkIj5UZWNobmljYWwgZGlyZWN0b3I8L3A+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxk"
    "aXYgY2xhc3M9ImF2YSI+U0I8L2Rpdj48aDM+U29maWEgQmVybmFzY29uaTwvaDM+PHAgY2xhc3M9"
    "Im11dGVkIj5EZXNpZ24gbGVhZDwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGRpdiBjbGFz"
    "cz0iYXZhIj5KTTwvZGl2PjxoMz5Kb25hcyBNZWllcjwvaDM+PHAgY2xhc3M9Im11dGVkIj5TdXBw"
    "b3J0ICYgcmVsaWFiaWxpdHk8L3A+PC9kaXY+PC9kaXY+PC9kaXY+PC9zZWN0aW9uPgo8c2VjdGlv"
    "biBzdHlsZT0iYmFja2dyb3VuZDojZjJmNmZjIj48ZGl2IGNsYXNzPSJ3cmFwIj48aDI+T3VyIHN0"
    "b3J5IHNvIGZhcjwvaDI+PGRpdiBjbGFzcz0iZ3JpZCI+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz4y"
    "MDE3PC9oMz48cCBjbGFzcz0ibXV0ZWQiPkZvdW5kZWQgaW4gTHVnYW5vIGJ5IE1hcnRhIEtlbGxl"
    "ciBhbmQgRGFuaWVsIFJvdGggYWZ0ZXIgYSBkZWNhZGUgaW4gbGFyZ2VyIGFnZW5jaWVzLiBGaXJz"
    "dCBjbGllbnQ6IGEgcmVnaW9uYWwgbG9naXN0aWNzIGZpcm0gd2Ugc3RpbGwgd29yayB3aXRoIHRv"
    "ZGF5LjwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGgzPjIwMTk8L2gzPjxwIGNsYXNzPSJt"
    "dXRlZCI+Q2FyZSBwbGFucyBsYXVuY2guIE1haW50ZW5hbmNlIHN0b3BzIGJlaW5nIGFuIGFmdGVy"
    "dGhvdWdodCBhbmQgYmVjb21lcyBoYWxmIG9mIHdoYXQgd2UgZG8g4oCUIGFuZCBtb3N0IG9mIHdo"
    "eSBjbGllbnRzIHN0YXkuPC9wPjwvZGl2Pgo8ZGl2IGNsYXNzPSJjYXJkIj48aDM+MjAyMTwvaDM+"
    "PHAgY2xhc3M9Im11dGVkIj5SZW1vdGUtZmlyc3QgYWNyb3NzIEV1cm9wZS4gVGhlIHRlYW0gZ3Jv"
    "d3MgdG8gdGVuOyBGcmlkYXkgZGVtb3MgYmVjb21lIGEgc3R1ZGlvIHJpdHVhbCBjbGllbnRzIHBs"
    "YW4gYXJvdW5kLjwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGgzPjIwMjM8L2gzPjxwIGNs"
    "YXNzPSJtdXRlZCI+V2UgcGFzcyBmaWZ0eSBkZWxpdmVyZWQgcHJvamVjdHMgYW5kIHB1Ymxpc2gg"
    "b3VyIGZpcnN0IGFubnVhbCByZWxpYWJpbGl0eSByZXBvcnQgdG8gY2xpZW50czogOTkuOTclIHVw"
    "dGltZSBhY3Jvc3MgbWFuYWdlZCBzeXN0ZW1zLjwvcD48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+"
    "PGgzPjIwMjU8L2gzPjxwIGNsYXNzPSJtdXRlZCI+Rm91cnRlZW4gcGVvcGxlLCB0aGlydHktc2V2"
    "ZW4gbG9uZy10ZXJtIGNsaWVudHMsIHplcm8gb3V0c2lkZSBpbnZlc3RvcnMuIFN0aWxsIHNtYWxs"
    "IG9uIHB1cnBvc2UuPC9wPjwvZGl2Pgo8ZGl2IGNsYXNzPSJjYXJkIj48aDM+VG9kYXk8L2gzPjxw"
    "IGNsYXNzPSJtdXRlZCI+V2UgdGFrZSBvbiBmb3VyIHRvIHNpeCBuZXcgcHJvamVjdHMgYSB5ZWFy"
    "IGFuZCBrZWVwIGEgd2FpdGluZyBsaXN0IHJhdGhlciB0aGFuIGdyb3dpbmcgcGFzdCB0aGUgcG9p"
    "bnQgd2hlcmUgcXVhbGl0eSBzbGlwcy48L3A+PC9kaXY+PC9kaXY+PC9kaXY+PC9zZWN0aW9uPgo8"
    "L21haW4+CjxtYWluIGlkPSJwcmljaW5nIiBjbGFzcz0idmlldyI+PHNlY3Rpb24+PGRpdiBjbGFz"
    "cz0id3JhcCI+PGRpdiBjbGFzcz0iZXllYnJvdyI+UHJpY2luZzwvZGl2PjxoMT5DbGVhciBwbGFu"
    "cywgbm8gc3VycHJpc2VzLjwvaDE+PGRpdiBjbGFzcz0idGFicyI+PGJ1dHRvbiBjbGFzcz0idGFi"
    "IG9uIiBkYXRhLW09IjEiPk1vbnRobHk8L2J1dHRvbj48YnV0dG9uIGNsYXNzPSJ0YWIiIGRhdGEt"
    "bT0iMTAiPlllYXJseSAoMiBtb250aHMgZnJlZSk8L2J1dHRvbj48L2Rpdj48ZGl2IGNsYXNzPSJn"
    "cmlkIj4KPGRpdiBjbGFzcz0iY2FyZCI+PGgzPkNhcmU8L2gzPjxkaXYgY2xhc3M9InByaWNlIj5D"
    "SEYgPHNwYW4gY2xhc3M9ImFtdCIgZGF0YS12PSI0OTAiPjQ5MDwvc3Bhbj48c21hbGw+IC8gcGVy"
    "aW9kPC9zbWFsbD48L2Rpdj48dWwgY2xhc3M9ImNoZWNrIj48bGk+TW9uaXRvcmluZyAmIGJhY2t1"
    "cHM8L2xpPjxsaT5TZWN1cml0eSB1cGRhdGVzPC9saT48bGk+TW9udGhseSByZXBvcnQ8L2xpPjxs"
    "aT5FbWFpbCBzdXBwb3J0PC9saT48L3VsPjxhIGNsYXNzPSJidG4gYWx0IiBocmVmPSIjY29udGFj"
    "dCI+Q2hvb3NlIENhcmU8L2E+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiIHN0eWxlPSJib3JkZXIt"
    "Y29sb3I6IzI1NjNlYiI+PGgzPlN0dWRpbzwvaDM+PGRpdiBjbGFzcz0icHJpY2UiPkNIRiA8c3Bh"
    "biBjbGFzcz0iYW10IiBkYXRhLXY9IjE0OTAiPjEsNDkwPC9zcGFuPjxzbWFsbD4gLyBwZXJpb2Q8"
    "L3NtYWxsPjwvZGl2Pjx1bCBjbGFzcz0iY2hlY2siPjxsaT5FdmVyeXRoaW5nIGluIENhcmU8L2xp"
    "PjxsaT4yMCBkZXZlbG9wbWVudCBob3VyczwvbGk+PGxpPlNhbWUtZGF5IHN1cHBvcnQ8L2xpPjxs"
    "aT5RdWFydGVybHkgcm9hZG1hcDwvbGk+PC91bD48YSBjbGFzcz0iYnRuIiBocmVmPSIjY29udGFj"
    "dCI+Q2hvb3NlIFN0dWRpbzwvYT48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGgzPlByb2plY3Q8"
    "L2gzPjxkaXYgY2xhc3M9InByaWNlIj5GaXhlZDxzbWFsbD4gcXVvdGU8L3NtYWxsPjwvZGl2Pjx1"
    "bCBjbGFzcz0iY2hlY2siPjxsaT5TY29wZWQgYmVmb3JlIHdlIHN0YXJ0PC9saT48bGk+V2Vla2x5"
    "IGRlbW9zPC9saT48bGk+U291cmNlIGNvZGUgaXMgeW91cnM8L2xpPjxsaT4zMC1kYXkgd2FycmFu"
    "dHk8L2xpPjwvdWw+PGEgY2xhc3M9ImJ0biBhbHQiIGhyZWY9IiNjb250YWN0Ij5SZXF1ZXN0IGEg"
    "cXVvdGU8L2E+PC9kaXY+PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiIHN0eWxlPSJtYXJnaW4tdG9w"
    "OjI0cHgiPjxoMz5FdmVyeSBwbGFuIGluY2x1ZGVzPC9oMz48ZGl2IGNsYXNzPSJncmlkIj48dWwg"
    "Y2xhc3M9ImNoZWNrIj48bGk+RGFpbHkgb2ZmLXNpdGUgYmFja3VwczwvbGk+PGxpPlVwdGltZSBt"
    "b25pdG9yaW5nLCAxLW1pbnV0ZSBjaGVja3M8L2xpPjwvdWw+PHVsIGNsYXNzPSJjaGVjayI+PGxp"
    "PlNlY3VyaXR5IHBhdGNoaW5nIHdpdGhpbiA3MiBob3VyczwvbGk+PGxpPk1vbnRobHkgd3JpdHRl"
    "biByZXBvcnQ8L2xpPjwvdWw+PHVsIGNsYXNzPSJjaGVjayI+PGxpPlJlc3RvcmUgZHJpbGxzIGV2"
    "ZXJ5IHF1YXJ0ZXI8L2xpPjxsaT5DYW5jZWwgd2l0aCAzMCBkYXlzJyBub3RpY2U8L2xpPjwvdWw+"
    "PC9kaXY+PHAgY2xhc3M9Im11dGVkIj5JZiB3ZSBtaXNzIGEgcmVzcG9uc2UtdGltZSBjb21taXRt"
    "ZW50IHR3aWNlIGluIGEgcXVhcnRlciwgdGhhdCBxdWFydGVyJ3MgY2FyZSBmZWUgaXMgcmVmdW5k"
    "ZWQuIFNpbXBsZSBhcyB0aGF0LjwvcD48L2Rpdj4KPHAgY2xhc3M9Im11dGVkIj5QcmljZXMgZXhj"
    "bHVkZSBWQVQuIENhcmUgcGxhbnMgY2FuIGJlIGNhbmNlbGxlZCBtb250aGx5LjwvcD48L2Rpdj48"
    "L3NlY3Rpb24+PC9tYWluPgoKPG1haW4gaWQ9ImZhcSIgY2xhc3M9InZpZXciPjxzZWN0aW9uPjxk"
    "aXYgY2xhc3M9IndyYXAiIHN0eWxlPSJtYXgtd2lkdGg6ODIwcHgiPjxkaXYgY2xhc3M9ImV5ZWJy"
    "b3ciPkZBUTwvZGl2PjxoMT5RdWVzdGlvbnMsIGFuc3dlcmVkLjwvaDE+PGRpdiBpZD0iZmFxcyI+"
    "PC9kaXY+PC9kaXY+PC9zZWN0aW9uPjwvbWFpbj4KCjxtYWluIGlkPSJjb250YWN0IiBjbGFzcz0i"
    "dmlldyI+PHNlY3Rpb24+PGRpdiBjbGFzcz0id3JhcCBncmlkMiI+PGRpdj48ZGl2IGNsYXNzPSJl"
    "eWVicm93Ij5Db250YWN0PC9kaXY+PGgxPlRlbGwgdXMgYWJvdXQgeW91ciBwcm9qZWN0LjwvaDE+"
    "PHAgY2xhc3M9ImxlYWQiPldlIHJlcGx5IHdpdGhpbiBvbmUgYnVzaW5lc3MgZGF5LjwvcD48cCBj"
    "bGFzcz0ibXV0ZWQiPk5vcnRoYnJpZGdlIFN0dWRpbyBTYWdsPGJyPlZpYSBQcmV0b3JpbyAxNCwg"
    "NjkwMCBMdWdhbm8sIFN3aXR6ZXJsYW5kPGJyPmhlbGxvQG5vcnRoYnJpZGdlLXN0dWRpby5leGFt"
    "cGxlPGJyPis0MSA5MSAwMDAgMDAgMDA8YnI+TW9u4oCTRnJpLCA5OjAw4oCTMTc6MzAgQ0VUPC9w"
    "PjwvZGl2Pgo8Zm9ybSBjbGFzcz0iY2FyZCIgaWQ9ImZvcm0iPjxsYWJlbD5Zb3VyIG5hbWU8aW5w"
    "dXQgcmVxdWlyZWQgbmFtZT0ibmFtZSIgcGxhY2Vob2xkZXI9IkphbmUgU21pdGgiPjwvbGFiZWw+"
    "PGxhYmVsPldvcmsgZW1haWw8aW5wdXQgcmVxdWlyZWQgdHlwZT0iZW1haWwiIG5hbWU9ImVtYWls"
    "IiBwbGFjZWhvbGRlcj0iamFuZUBjb21wYW55LmNvbSI+PC9sYWJlbD48bGFiZWw+UHJvamVjdCB0"
    "eXBlPHNlbGVjdCBuYW1lPSJ0eXBlIj48b3B0aW9uPldlYiBwbGF0Zm9ybTwvb3B0aW9uPjxvcHRp"
    "b24+SW50ZXJuYWwgdG9vbDwvb3B0aW9uPjxvcHRpb24+Q2FyZSAmIG1haW50ZW5hbmNlPC9vcHRp"
    "b24+PG9wdGlvbj5Tb21ldGhpbmcgZWxzZTwvb3B0aW9uPjwvc2VsZWN0PjwvbGFiZWw+PGxhYmVs"
    "PkJ1ZGdldDxzZWxlY3QgbmFtZT0iYnVkZ2V0Ij48b3B0aW9uPkNIRiAxMGvigJMyNWs8L29wdGlv"
    "bj48b3B0aW9uPkNIRiAyNWvigJM1MGs8L29wdGlvbj48b3B0aW9uPkNIRiA1MGsrPC9vcHRpb24+"
    "PG9wdGlvbj5Ob3Qgc3VyZSB5ZXQ8L29wdGlvbj48L3NlbGVjdD48L2xhYmVsPjxsYWJlbD5BYm91"
    "dCB0aGUgcHJvamVjdDx0ZXh0YXJlYSByZXF1aXJlZCByb3dzPSI0IiBwbGFjZWhvbGRlcj0iV2hh"
    "dCBhcmUgeW91IHRyeWluZyB0byBhY2hpZXZlPyI+PC90ZXh0YXJlYT48L2xhYmVsPjxidXR0b24g"
    "Y2xhc3M9ImJ0biIgc3R5bGU9IndpZHRoOjEwMCUiPlNlbmQgZW5xdWlyeTwvYnV0dG9uPjxwIGNs"
    "YXNzPSJvayIgaWQ9Im9rIj5UaGFuayB5b3Ug4oCUIHlvdXIgZW5xdWlyeSBoYXMgYmVlbiBub3Rl"
    "ZC4gV2Ugd2lsbCByZXBseSB3aXRoaW4gb25lIGJ1c2luZXNzIGRheS48L3A+PC9mb3JtPjwvZGl2"
    "Pjwvc2VjdGlvbj48L21haW4+CgoKPG1haW4gaWQ9Imluc2lnaHRzIiBjbGFzcz0idmlldyI+PHNl"
    "Y3Rpb24+PGRpdiBjbGFzcz0id3JhcCI+PGRpdiBjbGFzcz0iZXllYnJvdyI+SW5zaWdodHM8L2Rp"
    "dj48aDE+Tm90ZXMgZnJvbSB0aGUgc3R1ZGlvPC9oMT48cCBjbGFzcz0ibGVhZCI+T2NjYXNpb25h"
    "bCB3cml0aW5nIG9uIGJ1aWxkaW5nIGFuZCBtYWludGFpbmluZyBidXNpbmVzcyBzb2Z0d2FyZS48"
    "L3A+PGRpdiBjbGFzcz0iZ3JpZCIgaWQ9InBvc3RzIj48L2Rpdj48L2Rpdj48L3NlY3Rpb24+PC9t"
    "YWluPgo8bWFpbiBpZD0iY2FyZWVycyIgY2xhc3M9InZpZXciPjxzZWN0aW9uPjxkaXYgY2xhc3M9"
    "IndyYXAiPjxkaXYgY2xhc3M9ImV5ZWJyb3ciPkNhcmVlcnM8L2Rpdj48aDE+V29yayB3aXRoIHVz"
    "PC9oMT48cCBjbGFzcz0ibGVhZCI+Rm91cnRlZW4gcGVvcGxlLCByZW1vdGUtZmlyc3QgaW4gRXVy"
    "b3BlYW4gdGltZSB6b25lcywgb2ZmaWNlIGluIEx1Z2FubyBmb3IgdGhvc2Ugd2hvIHdhbnQgaXQu"
    "IFdlIGhpcmUgc2xvd2x5IGFuZCByYXJlbHkuPC9wPjxkaXYgY2xhc3M9ImdyaWQiPgo8ZGl2IGNs"
    "YXNzPSJjYXJkIj48aDM+U2VuaW9yIGZ1bGwtc3RhY2sgZGV2ZWxvcGVyPC9oMz48cCBjbGFzcz0i"
    "bXV0ZWQiPlB5dGhvbiAvIE5vZGUuanMgwrcgUmVtb3RlIChDRVQgwrEyKSDCtyA4MOKAkzEwMCU8"
    "L3A+PHAgY2xhc3M9Im11dGVkIj5Zb3Ugd2lsbCBvd24gY2xpZW50IHN5c3RlbXMgZW5kIHRvIGVu"
    "ZCwgZnJvbSBkaXNjb3ZlcnkgY2FsbHMgdG8gRnJpZGF5IGRlbW9zLiBGaXZlLXBsdXMgeWVhcnMg"
    "c2hpcHBpbmcgd2ViIHNvZnR3YXJlOyBjYWxtIGNvbW11bmljYXRpb24gbWF0dGVycyBhcyBtdWNo"
    "IGFzIGNvZGUuPC9wPjxhIGNsYXNzPSJidG4gYWx0IiBocmVmPSIjY29udGFjdCI+QXBwbHk8L2E+"
    "PC9kaXY+CjxkaXYgY2xhc3M9ImNhcmQiPjxoMz5Qcm9kdWN0IGRlc2lnbmVyPC9oMz48cCBjbGFz"
    "cz0ibXV0ZWQiPlVYL1VJIMK3IEx1Z2FubyBvciByZW1vdGUgwrcgNjDigJMxMDAlPC9wPjxwIGNs"
    "YXNzPSJtdXRlZCI+RGVzaWduIHRvb2xzIHBlb3BsZSB1c2UgZWlnaHQgaG91cnMgYSBkYXkuIFJl"
    "c2VhcmNoLCBmbG93cywgcHJvdG90eXBlcyBhbmQgZGVzaWduIHN5c3RlbXMsIGluIEdlcm1hbiBv"
    "ciBFbmdsaXNoIHdpdGggY2xpZW50cy48L3A+PGEgY2xhc3M9ImJ0biBhbHQiIGhyZWY9IiNjb250"
    "YWN0Ij5BcHBseTwvYT48L2Rpdj4KPGRpdiBjbGFzcz0iY2FyZCI+PGgzPk5vIHJvbGUgdGhhdCBm"
    "aXRzPzwvaDM+PHAgY2xhc3M9Im11dGVkIj5XZSBrZWVwIGEgc2hvcnQgbGlzdCBvZiBwZW9wbGUg"
    "d2Ugd291bGQgbGlrZSB0byB3b3JrIHdpdGguIFNlbmQgYSBub3RlIGFib3V0IHdoYXQgeW91IGRv"
    "IGJlc3QgYW5kIGEgbGluayB0byBzb21ldGhpbmcgeW91IHNoaXBwZWQuPC9wPjxhIGNsYXNzPSJi"
    "dG4gYWx0IiBocmVmPSIjY29udGFjdCI+SW50cm9kdWNlIHlvdXJzZWxmPC9hPjwvZGl2PjwvZGl2"
    "Pgo8c2VjdGlvbj48ZGl2IGNsYXNzPSJ3cmFwIiBzdHlsZT0icGFkZGluZzowIj48aDI+SG93IHdl"
    "IHdvcmssIGFzIGVtcGxveWVyczwvaDI+PGRpdiBjbGFzcz0iZ3JpZCI+PGRpdiBjbGFzcz0iY2Fy"
    "ZCI+PGgzPk5vIG9uLWNhbGwgdGhlYXRyZTwvaDM+PHAgY2xhc3M9Im11dGVkIj5SZWxpYWJpbGl0"
    "eSB3b3JrIGlzIHBsYW5uZWQsIGNvbXBlbnNhdGVkIGFuZCByb3RhdGVkIGZhaXJseS4gSGVyb2lj"
    "cyBhcmUgYSBidWcsIG5vdCBhIGN1bHR1cmUuPC9wPjwvZGl2PjxkaXYgY2xhc3M9ImNhcmQiPjxo"
    "Mz5Gb3VyLWRheSBzdW1tZXIgd2Vla3M8L2gzPjxwIGNsYXNzPSJtdXRlZCI+SnVseSBhbmQgQXVn"
    "dXN0LCB0aGUgc3R1ZGlvIHJ1bnMgTW9uZGF5IHRvIFRodXJzZGF5IGF0IGZ1bGwgcGF5LjwvcD48"
    "L2Rpdj48ZGl2IGNsYXNzPSJjYXJkIj48aDM+TGVhcm5pbmcgYnVkZ2V0PC9oMz48cCBjbGFzcz0i"
    "bXV0ZWQiPkNIRiAzLDAwMCBhbmQgZml2ZSBkYXlzIGEgeWVhciBmb3IgY291cnNlcywgY29uZmVy"
    "ZW5jZXMgb3IgYSBzaWRlIHByb2plY3Qgd2l0aCBhIHdyaXRlLXVwLjwvcD48L2Rpdj48L2Rpdj48"
    "L2Rpdj48L3NlY3Rpb24+PC9kaXY+PC9zZWN0aW9uPjwvbWFpbj4KPG1haW4gaWQ9ImxlZ2FsIiBj"
    "bGFzcz0idmlldyI+PHNlY3Rpb24+PGRpdiBjbGFzcz0id3JhcCIgc3R5bGU9Im1heC13aWR0aDo4"
    "MjBweCI+PGRpdiBjbGFzcz0iZXllYnJvdyI+TGVnYWw8L2Rpdj48aDE+UHJpdmFjeSwgdGVybXMg"
    "JiBpbXByaW50PC9oMT48aDIgc3R5bGU9Im1hcmdpbi10b3A6MzJweCI+UHJpdmFjeTwvaDI+PHAg"
    "Y2xhc3M9Im11dGVkIj5UaGlzIHdlYnNpdGUgdXNlcyBlc3NlbnRpYWwgY29va2llcyBvbmx5IGFu"
    "ZCBjb2xsZWN0cyBubyBhbmFseXRpY3MgcHJvZmlsZXMuIEVucXVpcmllcyBzZW50IHRocm91Z2gg"
    "dGhlIGNvbnRhY3QgZm9ybSBhcmUgdXNlZCBzb2xlbHkgdG8gcmVwbHkgYW5kIGFyZSBkZWxldGVk"
    "IGFmdGVyIHR3ZWx2ZSBtb250aHMuIENsaWVudCBkYXRhIGlzIHByb2Nlc3NlZCB1bmRlciB3cml0"
    "dGVuIGFncmVlbWVudHMgY29tcGxpYW50IHdpdGggU3dpc3MgbkRTRyBhbmQgR0RQUiwgaG9zdGVk"
    "IGluIEV1cm9wZWFuIGRhdGEgY2VudHJlcy48L3A+PGgyIHN0eWxlPSJtYXJnaW4tdG9wOjMycHgi"
    "PlRlcm1zPC9oMj48cCBjbGFzcz0ibXV0ZWQiPlByb2plY3Qgd29yayBpcyBnb3Zlcm5lZCBieSBp"
    "bmRpdmlkdWFsIHdyaXR0ZW4gYWdyZWVtZW50cy4gQ2FyZSBwbGFucyByZW5ldyBtb250aGx5IGFu"
    "ZCBjYW4gYmUgY2FuY2VsbGVkIHdpdGggdGhpcnR5IGRheXMnIG5vdGljZS4gQWxsIGludGVsbGVj"
    "dHVhbCBwcm9wZXJ0eSBjcmVhdGVkIGZvciBhIGNsaWVudCB0cmFuc2ZlcnMgdG8gdGhhdCBjbGll"
    "bnQgb24gcGF5bWVudC48L3A+PGgyIHN0eWxlPSJtYXJnaW4tdG9wOjMycHgiPkltcHJpbnQ8L2gy"
    "PjxwIGNsYXNzPSJtdXRlZCI+Tm9ydGhicmlkZ2UgU3R1ZGlvIFNhZ2wsIFZpYSBQcmV0b3JpbyAx"
    "NCwgNjkwMCBMdWdhbm8sIFN3aXR6ZXJsYW5kLiBDb21tZXJjaWFsIHJlZ2lzdGVyOiBDSEUtMDAw"
    "LjAwMC4wMDAuIE1hbmFnaW5nIGRpcmVjdG9yOiBNYXJ0YSBLZWxsZXIuIFZBVDogQ0hFLTAwMC4w"
    "MDAuMDAwIE1XU1QuPC9wPjwvZGl2Pjwvc2VjdGlvbj48L21haW4+Cjxmb290ZXI+PGRpdiBjbGFz"
    "cz0id3JhcCI+PGRpdiBjbGFzcz0iZm9vdCI+PGRpdj48ZGl2IGNsYXNzPSJsb2dvIiBzdHlsZT0i"
    "Y29sb3I6I2ZmZiI+Tm9ydGhicmlkZ2U8c3Bhbj4uPC9zcGFuPjwvZGl2PjxwIGNsYXNzPSJzbWFs"
    "bCI+U29mdHdhcmUgZm9yIGdyb3dpbmcgdGVhbXMuPGJyPkx1Z2FubywgU3dpdHplcmxhbmQuPC9w"
    "PjwvZGl2Pgo8ZGl2PjxzdHJvbmc+Q29tcGFueTwvc3Ryb25nPjxhIGhyZWY9IiNhYm91dCI+QWJv"
    "dXQ8L2E+PGEgaHJlZj0iI3dvcmsiPldvcms8L2E+PGEgaHJlZj0iI3ByaWNpbmciPlByaWNpbmc8"
    "L2E+PC9kaXY+CjxkaXY+PHN0cm9uZz5TZXJ2aWNlczwvc3Ryb25nPjxhIGhyZWY9IiNzZXJ2aWNl"
    "cyI+V2ViIHBsYXRmb3JtczwvYT48YSBocmVmPSIjc2VydmljZXMiPkludGVybmFsIHRvb2xzPC9h"
    "PjxhIGhyZWY9IiNzZXJ2aWNlcyI+Q2FyZSBwbGFuczwvYT48L2Rpdj4KPGRpdj48c3Ryb25nPlN1"
    "cHBvcnQ8L3N0cm9uZz48YSBocmVmPSIjaW5zaWdodHMiPkluc2lnaHRzPC9hPjxhIGhyZWY9IiNm"
    "YXEiPkZBUTwvYT48YSBocmVmPSIjY29udGFjdCI+Q29udGFjdDwvYT48YSBocmVmPSIjaG9tZSI+"
    "U3RhdHVzOiBhbGwgc3lzdGVtcyBub3JtYWw8L2E+PC9kaXY+PC9kaXY+CjxwIGNsYXNzPSJzbWFs"
    "bCIgc3R5bGU9Im1hcmdpbi10b3A6MzZweCI+wqkgMjAxN+KAkzIwMjYgTm9ydGhicmlkZ2UgU3R1"
    "ZGlvIFNhZ2wuIDxhIGhyZWY9IiNsZWdhbCIgc3R5bGU9ImRpc3BsYXk6aW5saW5lIj5Qcml2YWN5"
    "IMK3IFRlcm1zIMK3IEltcHJpbnQ8L2E+IMK3IDxhIGhyZWY9IiNjYXJlZXJzIiBzdHlsZT0iZGlz"
    "cGxheTppbmxpbmUiPkNhcmVlcnM8L2E+PC9wPjwvZGl2PjwvZm9vdGVyPgo8ZGl2IGNsYXNzPSJj"
    "b29raWUiIGlkPSJjb29raWUiPjxzcGFuPldlIHVzZSBlc3NlbnRpYWwgY29va2llcyBvbmx5LiBO"
    "byB0cmFja2luZywgbm8gYWRzLjwvc3Bhbj48YnV0dG9uIGNsYXNzPSJidG4iIGlkPSJjb2siPkFj"
    "Y2VwdDwvYnV0dG9uPjwvZGl2Pgo8c2NyaXB0Pgpjb25zdCB2aWV3cz1kb2N1bWVudC5xdWVyeVNl"
    "bGVjdG9yQWxsKCcudmlldycpOwpmdW5jdGlvbiByb3V0ZSgpe2xldCBoPShsb2NhdGlvbi5oYXNo"
    "fHwnI2hvbWUnKS5zbGljZSgxKTtpZighZG9jdW1lbnQuZ2V0RWxlbWVudEJ5SWQoaCkpaD0naG9t"
    "ZSc7dmlld3MuZm9yRWFjaCh2PT52LmNsYXNzTGlzdC50b2dnbGUoJ29uJyx2LmlkPT09aCkpO2Rv"
    "Y3VtZW50LmdldEVsZW1lbnRCeUlkKCdsaW5rcycpLmNsYXNzTGlzdC5yZW1vdmUoJ29wZW4nKTt3"
    "aW5kb3cuc2Nyb2xsVG8oMCwwKX0KYWRkRXZlbnRMaXN0ZW5lcignaGFzaGNoYW5nZScscm91dGUp"
    "O3JvdXRlKCk7CmRvY3VtZW50LmdldEVsZW1lbnRCeUlkKCdtZW51Jykub25jbGljaz0oKT0+ZG9j"
    "dW1lbnQuZ2V0RWxlbWVudEJ5SWQoJ2xpbmtzJykuY2xhc3NMaXN0LnRvZ2dsZSgnb3BlbicpOwpk"
    "b2N1bWVudC5xdWVyeVNlbGVjdG9yQWxsKCcubnVtJykuZm9yRWFjaChlbD0+e2xldCBuPStlbC5k"
    "YXRhc2V0Lm4saT0wLHQ9c2V0SW50ZXJ2YWwoKCk9PntpKys7ZWwudGV4dENvbnRlbnQ9aTtpZihp"
    "Pj1uKWNsZWFySW50ZXJ2YWwodCl9LDMwKX0pOwpjb25zdCBxdW90ZXM9W1siTm9ydGhicmlkZ2Ug"
    "cmVidWlsdCBvdXIgY3VzdG9tZXIgcG9ydGFsIGluIHRlbiB3ZWVrcy4gU3VwcG9ydCB0aWNrZXRz"
    "IGRyb3BwZWQgYnkgaGFsZiBpbiB0aGUgZmlyc3QgbW9udGguIiwiTGF1cmEgRmlzY2hlciIsIk9w"
    "ZXJhdGlvbnMgTWFuYWdlciwgQWxwaW5lIExvZ2lzdGljcyIsIkxGIl0sWyJUaGUgZmlyc3QgYWdl"
    "bmN5IHRoYXQgdGVsbHMgdXMgd2hhdCBub3QgdG8gYnVpbGQuIFRoYXQgYWxvbmUgc2F2ZWQgdXMg"
    "YSB5ZWFyLiIsIk1hcmt1cyBCcnVubmVyIiwiTWFuYWdpbmcgRGlyZWN0b3IsIEJydW5uZXIgVHJl"
    "dWhhbmQiLCJNQiJdLFsiQ2FsbSwgcHJlY2lzZSBhbmQgZmFzdC4gT3VyIGludGVybmFsIHRvb2wg"
    "ZmluYWxseSBtYXRjaGVzIGhvdyB0aGUgdGVhbSBhY3R1YWxseSB3b3Jrcy4iLCJFbGVuYSBDb250"
    "aSIsIkhlYWQgb2YgU2VydmljZSwgTWVkaWNhIEdyb3VwIiwiRUMiXV07CmxldCBxaT0wO2Z1bmN0"
    "aW9uIHNob3dRKCl7bGV0IHE9cXVvdGVzW3FpXTtxdW90ZS50ZXh0Q29udGVudD0n4oCcJytxWzBd"
    "KyfigJ0nO3FuYW1lLnRleHRDb250ZW50PXFbMV07cXJvbGUudGV4dENvbnRlbnQ9cVsyXTthdmEu"
    "dGV4dENvbnRlbnQ9cVszXX0KcHJldi5vbmNsaWNrPSgpPT57cWk9KHFpK3F1b3Rlcy5sZW5ndGgt"
    "MSklcXVvdGVzLmxlbmd0aDtzaG93USgpfTtuZXh0Lm9uY2xpY2s9KCk9PntxaT0ocWkrMSklcXVv"
    "dGVzLmxlbmd0aDtzaG93USgpfTtzaG93USgpO3NldEludGVydmFsKCgpPT57cWk9KHFpKzEpJXF1"
    "b3Rlcy5sZW5ndGg7c2hvd1EoKX0sNzAwMCk7CmNvbnN0IHN2Yz1bWyJXZWIgcGxhdGZvcm1zIiwi"
    "UG9ydGFscywgZGFzaGJvYXJkcyBhbmQgYm9va2luZyBmbG93cy4iLCJEaXNjb3ZlcnksIFVYIGRl"
    "c2lnbiwgZGV2ZWxvcG1lbnQsIGludGVncmF0aW9ucywgYW5hbHl0aWNzIGFuZCBsYXVuY2ggc3Vw"
    "cG9ydC4gVHlwaWNhbCB0aW1lbGluZTogNuKAkzE0IHdlZWtzLiJdLFsiSW50ZXJuYWwgdG9vbHMi"
    "LCJTb2Z0d2FyZSBzaGFwZWQgYXJvdW5kIHlvdXIgcHJvY2Vzcy4iLCJXb3JrZmxvdyBtYXBwaW5n"
    "LCByb2xlLWJhc2VkIGFjY2VzcywgcmVwb3J0aW5nIGFuZCB0cmFpbmluZy4gVHlwaWNhbCB0aW1l"
    "bGluZTogNOKAkzEwIHdlZWtzLiJdLFsiQ2FyZSAmIG1haW50ZW5hbmNlIiwiS2VlcCB3aGF0IHlv"
    "dSBoYXZlIGhlYWx0aHkuIiwiTW9uaXRvcmluZywgcGF0Y2hpbmcsIGJhY2t1cHMsIHBlcmZvcm1h"
    "bmNlIHJldmlld3MgYW5kIGEgbW9udGhseSBpbXByb3ZlbWVudCBiYWNrbG9nLiJdXTsKc3RhYnMu"
    "aW5uZXJIVE1MPXN2Yy5tYXAoKHMsaSk9PmA8YnV0dG9uIGNsYXNzPSJ0YWIke2k/Jyc6JyBvbid9"
    "IiBkYXRhLWk9IiR7aX0iPiR7c1swXX08L2J1dHRvbj5gKS5qb2luKCcnKTsKZnVuY3Rpb24gc2hv"
    "d1MoaSl7c2RldGFpbC5pbm5lckhUTUw9YDxoMj4ke3N2Y1tpXVswXX08L2gyPjxwIGNsYXNzPSJs"
    "ZWFkIj4ke3N2Y1tpXVsxXX08L3A+PHAgY2xhc3M9Im11dGVkIj4ke3N2Y1tpXVsyXX08L3A+PGEg"
    "Y2xhc3M9ImJ0biIgaHJlZj0iI2NvbnRhY3QiPkRpc2N1c3MgdGhpcyBzZXJ2aWNlPC9hPmA7c3Rh"
    "YnMucXVlcnlTZWxlY3RvckFsbCgnLnRhYicpLmZvckVhY2goKHQsaik9PnQuY2xhc3NMaXN0LnRv"
    "Z2dsZSgnb24nLGo9PWkpKX0Kc3RhYnMub25jbGljaz1lPT57aWYoZS50YXJnZXQuZGF0YXNldC5p"
    "IT09dW5kZWZpbmVkKXNob3dTKCtlLnRhcmdldC5kYXRhc2V0LmkpfTtzaG93UygwKTsKY29uc3Qg"
    "d29yaz1bWyJBbHBpbmUgTG9naXN0aWNzIiwiUGxhdGZvcm0iLCJDdXN0b21lciBwb3J0YWwgd2l0"
    "aCBsaXZlIHNoaXBtZW50IHRyYWNraW5nLiIsIuKIkjUyJSBzdXBwb3J0IHRpY2tldHMiXSxbIkJy"
    "dW5uZXIgVHJldWhhbmQiLCJUb29sIiwiRG9jdW1lbnQgd29ya2Zsb3cgZm9yIGEgNDAtcGVyc29u"
    "IGZpZHVjaWFyeS4iLCI2IGhycyBzYXZlZCB3ZWVrbHkiXSxbIk1lZGljYSBHcm91cCIsIlBsYXRm"
    "b3JtIiwiQXBwb2ludG1lbnQgYW5kIHJlY2FsbCBzeXN0ZW0gZm9yIDEyIGNsaW5pY3MuIiwiOTgl"
    "IG9uLXRpbWUgcmVtaW5kZXJzIl0sWyJIb3RlbCBBdXJvcmEiLCJQbGF0Zm9ybSIsIkRpcmVjdCBi"
    "b29raW5nIGVuZ2luZSwgdGhyZWUgbGFuZ3VhZ2VzLiIsIiszMSUgZGlyZWN0IGJvb2tpbmdzIl0s"
    "WyJGZXJyYXJvIEJhdSIsIlRvb2wiLCJTaXRlIHJlcG9ydGluZyBmcm9tIHRoZSBmaWVsZCwgb2Zm"
    "bGluZS1maXJzdC4iLCJSZXBvcnRzIHNhbWUgZGF5Il0sWyJDYXNhIFZlcmRlIiwiQ2FyZSIsIkNh"
    "cmUgcGxhbiBmb3IgYSByZXRhaWwgZ3JvdXAncyB3ZWIgc2hvcHMuIiwiOTkuOTglIHVwdGltZSJd"
    "XTsKd3RhYnMuaW5uZXJIVE1MPVsnQWxsJywnUGxhdGZvcm0nLCdUb29sJywnQ2FyZSddLm1hcCgo"
    "YyxpKT0+YDxidXR0b24gY2xhc3M9InRhYiR7aT8nJzonIG9uJ30iIGRhdGEtYz0iJHtjfSI+JHtj"
    "fTwvYnV0dG9uPmApLmpvaW4oJycpOwpmdW5jdGlvbiBzaG93VyhjKXt3Z3JpZC5pbm5lckhUTUw9"
    "d29yay5maWx0ZXIodz0+Yz09J0FsbCd8fHdbMV09PWMpLm1hcCh3PT5gPGRpdiBjbGFzcz0iY2Fy"
    "ZCI+PGRpdiBjbGFzcz0iZXllYnJvdyI+JHt3WzFdfTwvZGl2PjxoMz4ke3dbMF19PC9oMz48cCBj"
    "bGFzcz0ibXV0ZWQiPiR7d1syXX08L3A+PHN0cm9uZz4ke3dbM119PC9zdHJvbmc+PC9kaXY+YCku"
    "am9pbignJyk7d3RhYnMucXVlcnlTZWxlY3RvckFsbCgnLnRhYicpLmZvckVhY2godD0+dC5jbGFz"
    "c0xpc3QudG9nZ2xlKCdvbicsdC5kYXRhc2V0LmM9PWMpKX0Kd3RhYnMub25jbGljaz1lPT57aWYo"
    "ZS50YXJnZXQuZGF0YXNldC5jKXNob3dXKGUudGFyZ2V0LmRhdGFzZXQuYyl9O3Nob3dXKCdBbGwn"
    "KTsKZG9jdW1lbnQucXVlcnlTZWxlY3RvckFsbCgnI3ByaWNpbmcgLnRhYicpLmZvckVhY2godD0+"
    "dC5vbmNsaWNrPSgpPT57ZG9jdW1lbnQucXVlcnlTZWxlY3RvckFsbCgnI3ByaWNpbmcgLnRhYicp"
    "LmZvckVhY2goeD0+eC5jbGFzc0xpc3QudG9nZ2xlKCdvbicseD09dCkpO2RvY3VtZW50LnF1ZXJ5"
    "U2VsZWN0b3JBbGwoJy5hbXQnKS5mb3JFYWNoKGE9PmEudGV4dENvbnRlbnQ9KCthLmRhdGFzZXQu"
    "diordC5kYXRhc2V0Lm0pLnRvTG9jYWxlU3RyaW5nKCdlbi1VUycpKX0pOwpjb25zdCBmYXFzPVtb"
    "IkhvdyBkbyBwcm9qZWN0cyBzdGFydD8iLCJXaXRoIGEgZnJlZSAzMC1taW51dGUgY2FsbCwgdGhl"
    "biBhIHdyaXR0ZW4gcHJvcG9zYWwgd2l0aCBzY29wZSwgdGltZWxpbmUgYW5kIGZpeGVkIHByaWNl"
    "IHdpdGhpbiBmaXZlIGJ1c2luZXNzIGRheXMuIl0sWyJXaG8gb3ducyB0aGUgY29kZT8iLCJZb3Ug"
    "ZG8uIFJlcG9zaXRvcmllcywgZG9jdW1lbnRhdGlvbiBhbmQgY3JlZGVudGlhbHMgYXJlIGhhbmRl"
    "ZCBvdmVyIGF0IGxhdW5jaC4iXSxbIkNhbiB5b3UgdGFrZSBvdmVyIGFuIGV4aXN0aW5nIHN5c3Rl"
    "bT8iLCJZZXMg4oCUIHdlIHN0YXJ0IHdpdGggYSBzaG9ydCBhdWRpdCBjb3ZlcmluZyBzZWN1cml0"
    "eSwgcGVyZm9ybWFuY2UgYW5kIG1haW50YWluYWJpbGl0eS4iXSxbIldoZXJlIGFyZSB5b3UgYmFz"
    "ZWQ/IiwiTHVnYW5vLCBTd2l0emVybGFuZCwgd29ya2luZyByZW1vdGVseSB3aXRoIGNsaWVudHMg"
    "YWNyb3NzIEV1cm9wZS4iXSxbIldoYXQgZG9lcyBzdXBwb3J0IGxvb2sgbGlrZT8iLCJSZWFsIGVu"
    "Z2luZWVycywgc2FtZS1kYXkgcmVzcG9uc2Ugb24gU3R1ZGlvIHBsYW5zLCBhbmQgYSBtb250aGx5"
    "IHdyaXR0ZW4gcmVwb3J0LiJdXTsKZmFxc0VsPWRvY3VtZW50LmdldEVsZW1lbnRCeUlkKCdmYXFz"
    "Jyk7ZmFxc0VsLmlubmVySFRNTD1mYXFzLm1hcChmPT5gPGRpdiBjbGFzcz0iZmFxIj48YnV0dG9u"
    "PiR7ZlswXX08L2J1dHRvbj48ZGl2PiR7ZlsxXX08L2Rpdj48L2Rpdj5gKS5qb2luKCcnKTsKZmFx"
    "c0VsLm9uY2xpY2s9ZT0+e2lmKGUudGFyZ2V0LnRhZ05hbWU9PSdCVVRUT04nKWUudGFyZ2V0LnBh"
    "cmVudEVsZW1lbnQuY2xhc3NMaXN0LnRvZ2dsZSgnb3BlbicpfTsKZm9ybS5vbnN1Ym1pdD1lPT57"
    "ZS5wcmV2ZW50RGVmYXVsdCgpO29rLnN0eWxlLmRpc3BsYXk9J2Jsb2NrJztmb3JtLnF1ZXJ5U2Vs"
    "ZWN0b3IoJ2J1dHRvbicpLnRleHRDb250ZW50PSdFbnF1aXJ5IHNlbnQg4pyTJ307CmNvbnN0IHBv"
    "c3RzPVtbIlRoZSBzcHJlYWRzaGVldCBpcyBub3QgdGhlIGVuZW15IiwiV2h5IHRoZSBiZXN0IGlu"
    "dGVybmFsIHRvb2xzIHN0YXJ0IGJ5IHJlc3BlY3RpbmcgdGhlIHNwcmVhZHNoZWV0IHRoZXkgcmVw"
    "bGFjZS4iLCJPcGVyYXRpb25zIMK3IDYgbWluIl0sWyJGcmlkYXkgZGVtb3MsIGV2ZXJ5IEZyaWRh"
    "eSIsIlRoZSBzaW5nbGUgaGFiaXQgdGhhdCBwcmV2ZW50cyBtb3N0IHByb2plY3Qgc3VycHJpc2Vz"
    "LiIsIlByb2Nlc3MgwrcgNCBtaW4iXSxbIkJhY2t1cHMgeW91IGhhdmUgbmV2ZXIgcmVzdG9yZWQi"
    "LCJPdXIgcXVhcnRlcmx5IHJlc3RvcmUgZHJpbGwsIGFuZCB3aGF0IGl0IGhhcyBjYXVnaHQuIiwi"
    "UmVsaWFiaWxpdHkgwrcgNSBtaW4iXSxbIldoYXQgYSBjYXJlIHBsYW4gYWN0dWFsbHkgZG9lcyIs"
    "Ik1vbml0b3JpbmcsIHBhdGNoaW5nIGFuZCB0aGUgbW9udGhseSByZXBvcnQsIGV4cGxhaW5lZCB3"
    "aXRob3V0IGphcmdvbi4iLCJNYWludGVuYW5jZSDCtyA1IG1pbiJdLFsiSGlyaW5nIHNsb3dseSIs"
    "IldoeSB3ZSB3b3VsZCByYXRoZXIga2VlcCBhIHdhaXRpbmcgbGlzdCB0aGFuIGdyb3cgcGFzdCBm"
    "b3VydGVlbi4iLCJTdHVkaW8gwrcgMyBtaW4iXSxbIkFjY2Vzc2liaWxpdHkgaXMgbm90IGEgZmVh"
    "dHVyZSIsIldDQUcgY2hlY2tzIGluIG91ciBkZWZpbml0aW9uIG9mIGRvbmUuIiwiRGVzaWduIMK3"
    "IDYgbWluIl1dOwpwb3N0c0VsPWRvY3VtZW50LmdldEVsZW1lbnRCeUlkKCdwb3N0cycpO2lmKHBv"
    "c3RzRWwpcG9zdHNFbC5pbm5lckhUTUw9cG9zdHMubWFwKHA9PmA8ZGl2IGNsYXNzPSJjYXJkIj48"
    "ZGl2IGNsYXNzPSJleWVicm93Ij4ke3BbMl19PC9kaXY+PGgzPiR7cFswXX08L2gzPjxwIGNsYXNz"
    "PSJtdXRlZCI+JHtwWzFdfTwvcD48c3Ryb25nPlJlYWQgYXJ0aWNsZSDihpI8L3N0cm9uZz48L2Rp"
    "dj5gKS5qb2luKCcnKTsKY29rLm9uY2xpY2s9KCk9PmNvb2tpZS5zdHlsZS5kaXNwbGF5PSdub25l"
    "JzsKPC9zY3JpcHQ+PC9ib2R5PjwvaHRtbD4K"
)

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
            page = INDEX_HTML
            local = Path(__file__).resolve().parent / "index.html"
            try:
                if local.exists():
                    page = local.read_bytes()
            except OSError:
                pass
            self.respond(200, page, "text/html; charset=utf-8")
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
