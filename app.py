# -*- coding: utf-8 -*-
# --- Auto-install missing packages (fixes silent crash on hosts that lack them) ---
import sys as _sys, subprocess as _sp, importlib as _il
for _mod, _pkg in (('telebot', 'pyTelegramBotAPI'), ('flask', 'flask'),
                   ('psutil', 'psutil'), ('requests', 'requests')):
    try:
        _il.import_module(_mod)
    except ImportError:
        print(f"[setup] Installing missing package: {_pkg}", flush=True)
        _sp.check_call([_sys.executable, '-m', 'pip', 'install', '-q', _pkg])
import telebot
import subprocess
import os
import zipfile
import tempfile
import shutil
from telebot import types
import time
from datetime import datetime, timedelta
import psutil
import sqlite3
import json
import logging
import signal
import threading
import re
from urllib.parse import quote
import sys
import atexit
import requests
import uuid

# --- Auto-color ALL inline buttons (Telegram Bot API 9.4 button styles) ---
# 'primary' = blue, 'success' = green, 'danger' = red
import itertools
_color_cycle = itertools.cycle(['primary', 'success', 'danger'])
_DANGER_WORDS = ('delete', 'stop', 'remove', 'ban', 'reject', 'cancel', 'lock bot', 'cleanup', '❌', '🗑', '🔴', '➖', '🚫')
_SUCCESS_WORDS = ('start', 'add', 'approve', 'verify', 'unban', 'unlock', 'run', 'confirm', '✅', '🟢', '➕')
_PRIMARY_WORDS = ('back', 'logs', 'check', 'list', 'info', '🔙', '🔄')

def _auto_style(text):
    t = (text or '').lower()
    if any(w in t for w in _PRIMARY_WORDS): return 'primary'
    if any(w in t for w in _DANGER_WORDS): return 'danger'
    if any(w in t for w in _SUCCESS_WORDS): return 'success'
    return 'primary'

# --- Global "All Button Colour" override (Admin Panel -> 🎨 All Button Colour) ---
_ALL_COLOR_CACHE = [None, False]   # [value, loaded]
def _all_color():
    if not _ALL_COLOR_CACHE[1]:
        try:
            v = get_setting('btn_color_all', '')
            _ALL_COLOR_CACHE[0] = v if v in ('primary', 'success', 'danger') else None
            _ALL_COLOR_CACHE[1] = True
        except Exception:
            return None   # DB not ready yet -> try again next time
    return _ALL_COLOR_CACHE[0]

def _all_color_set(v):
    v = v if v in ('primary', 'success', 'danger') else ''
    set_setting('btn_color_all', v)
    _ALL_COLOR_CACHE[0] = v or None; _ALL_COLOR_CACHE[1] = True

_orig_btn_init = types.InlineKeyboardButton.__init__
_orig_btn_to_dict = types.InlineKeyboardButton.to_dict

def _btn_init(self, text, *args, **kwargs):
    _orig_btn_init(self, text, *args, **kwargs)
    if not hasattr(self, 'color_style') or self.color_style is None:
        self.color_style = _auto_style(text)

def _btn_to_dict(self):
    d = _orig_btn_to_dict(self)
    style = _all_color() or getattr(self, 'color_style', None)
    if style:
        d['style'] = style
    return d

types.InlineKeyboardButton.__init__ = _btn_init
types.InlineKeyboardButton.to_dict = _btn_to_dict

# Same auto-color for the bottom reply-keyboard buttons
_orig_kb_init = types.KeyboardButton.__init__
_orig_kb_to_dict = types.KeyboardButton.to_dict

def _kb_init(self, text, *args, **kwargs):
    _orig_kb_init(self, text, *args, **kwargs)
    self.color_style = _auto_style(text)

def _kb_to_dict(self):
    d = _orig_kb_to_dict(self)
    _st = _all_color() or getattr(self, 'color_style', None)
    if _st:
        d['style'] = _st
    return d

types.KeyboardButton.__init__ = _kb_init
types.KeyboardButton.to_dict = _kb_to_dict
# --- End auto-color ---

# --- Flask Keep Alive ---
from flask import Flask
from threading import Thread

app = Flask('')
NAME='BOT HOSTING BOT'  #Add what ever you want to desplay in bot like , i am ____ hostin bot 
@app.route('/')
def home():
    return f"I am {NAME} BOT"

def run_flask():
    port = 8080
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_flask)
    t.daemon = True
    t.start()
    print("Flask Keep-Alive server started.")
# --- End Flask Keep Alive ---

# --- Configuration ---
# Put a NEW Telegram bot token from @BotFather here. No environment variable is required.
TOKEN = "9059731195:AAFSUuby6Gn1tM8ZSSHShnUajcSRnQzKPG4"
OWNER_ID = 88173211009 # ADD YOUR USER ID 
ADMIN_ID = 8817321100 # DON'T REPLACE IF REPLACE THEN BOT NOT WORKING 
YOUR_USERNAME = '@Hosting_server_pro_bot' # ADD YOUR USERNAME 
UPDATE_CHANNEL = '-1004340654549' # ADD YOUR YOU CHANNEL USERNAME 

# Folder setup
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# Keep all data beside this single Python file; no DATA_DIR environment variable required.
DATA_DIR = BASE_DIR
UPLOAD_BOTS_DIR = os.path.join(DATA_DIR, 'upload_bots')
IROTECH_DIR = os.path.join(DATA_DIR, 'inf')
DATABASE_PATH = os.path.join(IROTECH_DIR, 'bot_data.db')

# File upload limits
FREE_USER_LIMIT = 5
REFERRAL_BONUS_SLOTS = 1  # extra file slots per successful referral (free users)
SUBSCRIBED_USER_LIMIT = 29
ADMIN_LIMIT = 9999999
OWNER_LIMIT = float('inf')
UNLIMITED_FLAG = -1  # DB value meaning "unlimited" file slots (♾️ Unlimited Plan)

# Create necessary directories
os.makedirs(UPLOAD_BOTS_DIR, exist_ok=True)
os.makedirs(IROTECH_DIR, exist_ok=True)

# Initialize bot
bot = telebot.TeleBot(TOKEN)

# --- Rich-HTML UI support (blockquote / pre cards) ---------------------------------
# Any text that contains the invisible marker below is sent with parse_mode='HTML'.
# This lets the new /start gate + welcome use blockquotes while every existing call
# site that still passes parse_mode='Markdown' keeps working untouched.
_HTML_MARK = '\u2063'
def _is_rich(t): return isinstance(t, str) and _HTML_MARK in t
# Uniform card size: <blockquote> boxes shrink to their own text width, so cards looked ragged.
# Every outgoing text/caption goes through _flat(): the quote tags are dropped and the lines
# stay inside the card, so all containers share the same width (set by the UI_LINE dividers).
_BQ_RE = re.compile(r'</?blockquote[^>]*>', re.I)
def _flat(t):
    return _BQ_RE.sub('', t) if isinstance(t, str) and '<blockquote' in t.lower() else t
_o_send, _o_reply, _o_edit, _o_photo = bot.send_message, bot.reply_to, bot.edit_message_text, bot.send_photo
def _rich_send(chat_id, text, *a, **kw):
    text = _flat(text)
    if _is_rich(text): text = text.replace(_HTML_MARK, ''); kw['parse_mode'] = 'HTML'
    return _o_send(chat_id, text, *a, **kw)
def _rich_reply(message, text, *a, **kw):
    text = _flat(text)
    if _is_rich(text): text = text.replace(_HTML_MARK, ''); kw['parse_mode'] = 'HTML'
    return _o_reply(message, text, *a, **kw)
def _rich_edit(text, *a, **kw):
    text = _flat(text)
    if _is_rich(text): text = text.replace(_HTML_MARK, ''); kw['parse_mode'] = 'HTML'
    return _o_edit(text, *a, **kw)
def _rich_photo(chat_id, photo, *a, **kw):
    cap = _flat(kw.get('caption'))
    if cap is not None: kw['caption'] = cap
    if _is_rich(cap): kw['caption'] = cap.replace(_HTML_MARK, ''); kw['parse_mode'] = 'HTML'
    return _o_photo(chat_id, photo, *a, **kw)
bot.send_message, bot.reply_to, bot.edit_message_text, bot.send_photo = _rich_send, _rich_reply, _rich_edit, _rich_photo

# --- Data structures ---
class _TrackedScripts(dict):
    """dict that remembers (in DB) every script that was started, so it can be auto-restored."""
    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        try: _autorun_mark(key, value.get('script_owner_id'), value.get('file_name'), value.get('type'), 1)
        except Exception: pass
bot_scripts = _TrackedScripts()
user_subscriptions = {}
user_files = {}
active_users = set()
admin_ids = {ADMIN_ID, OWNER_ID}
banned_users = set()
user_limits = {}  # Custom limits per user
bot_locked = False

# --- Manual Modules Installation System ---
pending_modules = {}  # {user_id: {module_name: package_name}}
manual_install_requests = {}  # {admin_id: {user_id: {module_name: package_name}}}

# --- Mandatory Channels/Groups ---
mandatory_channels = {}  # {channel_id: {'username': 'channel_username', 'name': 'Channel Name'}}

# Store pending ZIP files for approval
pending_zip_files = {}  # {user_id: {file_name: file_content}}

# --- Security Settings ---
SECURITY_CONFIG = {
    'blocked_modules': ['os.system', 'os', 'zipfile', 'subprocess.Popen', 'subprocess', 'eval', 'exec','compile', '__import__'],
    'max_file_size': 20 * 1024 * 1024,  # 20MB
    'max_script_runtime': 3600,  # 1 hour
    'allowed_extensions': ['.py', '.js'],
    'blocked_imports': ['shutil.rmtree', 'subprocess','os.remove', 'os.unlink']
}

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- Database Setup ---
def init_db():
    """Initialize the database with required tables"""
    logger.info(f"Initializing database at: {DATABASE_PATH}")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS subscriptions
                     (user_id INTEGER PRIMARY KEY, expiry TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_files
                     (user_id INTEGER, file_name TEXT, file_type TEXT,
                      PRIMARY KEY (user_id, file_name))''')
        c.execute('''CREATE TABLE IF NOT EXISTS active_users
                     (user_id INTEGER PRIMARY KEY, join_date TEXT, last_seen TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS admins
                     (user_id INTEGER PRIMARY KEY, added_by INTEGER, added_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS banned_users
                     (user_id INTEGER PRIMARY KEY, reason TEXT, banned_by INTEGER, ban_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_limits
                     (user_id INTEGER PRIMARY KEY, file_limit INTEGER, set_by INTEGER, set_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS mandatory_channels
                     (channel_id TEXT PRIMARY KEY, 
                      channel_username TEXT,
                      channel_name TEXT,
                      added_by INTEGER,
                      added_date TEXT)''')
        for _jc in ('kind TEXT', 'btn_id INTEGER', 'link TEXT'):
            try: c.execute(f'ALTER TABLE mandatory_channels ADD COLUMN {_jc}')
            except sqlite3.OperationalError: pass  # column already exists
        c.execute('''CREATE TABLE IF NOT EXISTS referrals
                     (referred_id INTEGER PRIMARY KEY, referrer_id INTEGER, ref_date TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS plans
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      name TEXT, file_limit INTEGER, days INTEGER, price TEXT,
                      created_by INTEGER, created_date TEXT)''')
        for _pcol in ('active INTEGER DEFAULT 1', 'discount INTEGER DEFAULT 0', "description TEXT DEFAULT ''"):
            try: c.execute(f'ALTER TABLE plans ADD COLUMN {_pcol}')
            except sqlite3.OperationalError: pass  # column already exists
        for _col in ('plan_name TEXT', 'plan_limit INTEGER', 'paused_left INTEGER'):
            try: c.execute(f'ALTER TABLE subscriptions ADD COLUMN {_col}')
            except sqlite3.OperationalError: pass  # column already exists
        c.execute('''CREATE TABLE IF NOT EXISTS install_logs
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      module_name TEXT,
                      package_name TEXT,
                      status TEXT,
                      log TEXT,
                      install_date TEXT)''')
        
        c.execute('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)', 
                  (OWNER_ID, OWNER_ID, datetime.now().isoformat()))
        if ADMIN_ID != OWNER_ID:
            c.execute('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)', 
                      (ADMIN_ID, OWNER_ID, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully.")
    except Exception as e:
        logger.error(f"❌ Database initialization error: {e}", exc_info=True)

def load_data():
    """Load data from database into memory"""
    logger.info("Loading data from database...")
    try:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()

        # Load subscriptions
        c.execute('SELECT user_id, expiry, plan_name, plan_limit, paused_left FROM subscriptions')
        for user_id, expiry, plan_name, plan_limit, paused_left in c.fetchall():
            try:
                user_subscriptions[user_id] = {'expiry': datetime.fromisoformat(expiry),
                                               'plan_name': plan_name, 'limit': plan_limit, 'paused_left': paused_left}
            except ValueError:
                logger.warning(f"⚠️ Invalid expiry date format for user {user_id}: {expiry}. Skipping.")

        # Load user files
        c.execute('SELECT user_id, file_name, file_type FROM user_files')
        for user_id, file_name, file_type in c.fetchall():
            if user_id not in user_files:
                user_files[user_id] = []
            user_files[user_id].append((file_name, file_type))

        # Load active users
        c.execute('SELECT user_id FROM active_users')
        active_users.update(user_id for (user_id,) in c.fetchall())

        # Load admins
        c.execute('SELECT user_id FROM admins')
        admin_ids.update(user_id for (user_id,) in c.fetchall())

        # Load banned users
        c.execute('SELECT user_id FROM banned_users')
        banned_users.update(user_id for (user_id,) in c.fetchall())

        # Load user limits
        c.execute('SELECT user_id, file_limit FROM user_limits')
        for user_id, file_limit in c.fetchall():
            user_limits[user_id] = file_limit

        # Load mandatory channels
        c.execute('SELECT channel_id, channel_username, channel_name, kind, btn_id, link FROM mandatory_channels ORDER BY COALESCE(btn_id, 999999), added_date')
        _rows = c.fetchall()
        _next = max([r[4] for r in _rows if r[4]] or [0]) + 1
        for channel_id, channel_username, channel_name, _kind, _bid, _link in _rows:
            if not _bid:
                _bid = _next; _next += 1
                c.execute('UPDATE mandatory_channels SET btn_id = ? WHERE channel_id = ?', (_bid, channel_id))
            mandatory_channels[channel_id] = {
                'username': channel_username,
                'name': channel_name,
                'kind': _kind or 'channel',
                'btn_id': _bid,
                'link': _link or ''
            }
        conn.commit()

        conn.close()
        logger.info(f"Data loaded: {len(active_users)} users, {len(user_subscriptions)} subscriptions, {len(admin_ids)} admins, {len(banned_users)} banned users, {len(user_limits)} custom limits, {len(mandatory_channels)} mandatory channels.")
    except Exception as e:
        logger.error(f"❌ Error loading data: {e}", exc_info=True)

# Initialize DB and Load Data at startup
init_db()
load_data()

# --- Security Functions ---
# One shared list: (regex, human-readable label). Labels are what admins/users see.
DANGEROUS_PATTERNS = [
    (r'\bos\.system\b',                  'os.system'),
    (r'\bsubprocess\.(Popen|call|run)\b', 'subprocess'),
    (r'\beval\b',                        'eval'),
    (r'\bexec\b',                        'exec'),
    (r'\bcompile\b',                     'compile'),
    (r'__import__',                      '__import__'),
    (r'rm\s+-rf',                        'rm -rf'),
    (r'format\s+c:',                     'format c:'),
    (r'\bdel\s+c:',                      'del c:'),
    (r'\bshutdown\b',                    'shutdown'),
    (r'\breboot\b',                      'reboot'),
    (r'chmod\s+777',                     'chmod 777'),
    (r'chmod\s+\+x',                     'chmod +x'),
    (r'\bshutil\.rmtree\b',              'shutil.rmtree'),
    (r'\bos\.(remove|unlink)\b',         'os.remove / os.unlink'),
    (r'dd\s+if=',                        'dd if='),
    (r'\bmkfs\b',                        'mkfs'),
    (r'\bfdisk\b',                       'fdisk'),
    (r'\bls\b',                          'ls'),
    (r'\bdownload\b',                    'download'),
    (r'\bwget\b',                        'wget'),
    (r'\bcurl\b',                        'curl'),
    (r'\bcmdline\b',                     'cmdline'),
    (r'\.name\b',                        '.name'),
    (r'\bpid\b',                         'pid'),
]

def find_dangerous(content):
    """Return the readable labels of every dangerous pattern found in content."""
    return [label for pat, label in DANGEROUS_PATTERNS if re.search(pat, content, re.IGNORECASE)]

def _fmt_found(found, limit=5):
    shown = ', '.join(found[:limit])
    extra = len(found) - limit
    return shown + (f' (+{extra} more)' if extra > 0 else '')

def check_code_security(file_path, file_type):
    """Check code for dangerous commands (lightweight version)"""
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        found = find_dangerous(content)
        if found:
            logger.warning(f"🚨 Dangerous patterns detected in {file_path}: {found}")
            return False, f"Code contains dangerous commands: {_fmt_found(found)}"

        return True, "Code is safe"
    except Exception as e:
        logger.error(f"Error in security check: {e}")
        return False, f"Security check error: {str(e)}"

def scan_zip_security(zip_path):
    """Check ZIP contents for security (lightweight version)"""
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for file_info in zip_ref.infolist():
                if file_info.filename.endswith(('.py', '.js', '.zip', '.txt', '.sh', '.bat', '.cmd')):
                    with zip_ref.open(file_info.filename) as f:
                        try:
                            content = f.read().decode('utf-8', errors='ignore')
                        except:
                            continue

                        found = find_dangerous(content)
                        if found:
                            return False, f"File {file_info.filename} contains dangerous commands: {_fmt_found(found)}"
        return True, "Archive is safe"
    except Exception as e:
        return False, f"Error scanning archive: {str(e)}"

# --- Mandatory Channels Functions ---
def is_user_member(user_id, channel_id):
    """Check if user is member of a channel"""
    try:
        chat_member = bot.get_chat_member(channel_id, user_id)
        return chat_member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        logger.error(f"Error checking channel membership for {user_id} in {channel_id}: {e}")
        return False

def check_mandatory_subscription(user_id):
    """Check if user is subscribed to all mandatory channels"""
    if not mandatory_channels or get_setting('force_sub', '1') != '1':
        return True, []  # No mandatory channels exist / Force Subscribe is OFF
    
    not_joined = []
    for channel_id, channel_info in sorted(mandatory_channels.items(), key=lambda kv: kv[1].get('btn_id') or 0):
        if not jb_is_verified(channel_id):
            continue  # bot can't verify this button -> shown only, never blocks users
        if not is_user_member(user_id, channel_id):
            not_joined.append((channel_id, channel_info))
    
    if not_joined:
        return False, not_joined
    return True, []

def save_mandatory_channel(channel_id, channel_username, channel_name, added_by, kind='channel', link=''):
    """Save mandatory channel to database"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            added_date = datetime.now().isoformat()
            _old = mandatory_channels.get(channel_id, {})
            btn_id = _old.get('btn_id') or (max([v.get('btn_id') or 0 for v in mandatory_channels.values()] or [0]) + 1)
            c.execute('INSERT OR REPLACE INTO mandatory_channels (channel_id, channel_username, channel_name, added_by, added_date, kind, btn_id, link) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                      (channel_id, channel_username, channel_name, added_by, added_date, kind, btn_id, link))
            conn.commit()
            mandatory_channels[channel_id] = {
                'username': channel_username,
                'name': channel_name,
                'kind': kind,
                'btn_id': btn_id,
                'link': link
            }
            logger.info(f"Saved mandatory channel: {channel_name} ({channel_id})")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error saving channel: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error saving channel: {e}", exc_info=True)
            return False
        finally:
            conn.close()

def remove_mandatory_channel_db(channel_id):
    """Remove mandatory channel from database"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM mandatory_channels WHERE channel_id = ?', (channel_id,))
            conn.commit()
            if channel_id in mandatory_channels:
                del mandatory_channels[channel_id]
            logger.info(f"Removed mandatory channel: {channel_id}")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error removing channel: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error removing channel: {e}", exc_info=True)
            return False
        finally:
            conn.close()

def create_mandatory_channels_menu():
    """Create mandatory channels management menu"""
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        ColorButton('➕ Add', 'success', callback_data='add_mandatory_channel'),
        ColorButton('➖ Remove', 'danger', callback_data='remove_mandatory_channel')
    )
    markup.row(ColorButton('📋 List Channels', 'primary', callback_data='list_mandatory_channels'))
    markup.row(ColorButton('🔙 Back to Main', 'primary', callback_data='back_to_main'))
    return markup

JB_KINDS = {'group': ('💬', 'Support Group'), 'channel': ('📢', 'Main Channel')}
_JB_VERIFY_CACHE = {}   # channel_id -> (ts, bool)
_BOT_ID_CACHE = {}

def jb_is_verified(channel_id):
    """True when the bot can read membership there (bot is admin). Cached briefly."""
    now = time.time()
    hit = _JB_VERIFY_CACHE.get(channel_id)
    if hit and now - hit[0] < (300 if hit[1] else 60): return hit[1]
    ok = False
    try:
        if 'id' not in _BOT_ID_CACHE: _BOT_ID_CACHE['id'] = bot.get_me().id
        bm = bot.get_chat_member(channel_id, _BOT_ID_CACHE['id'])
        ok = bm.status in ('administrator', 'creator')
    except Exception: ok = False
    _JB_VERIFY_CACHE[channel_id] = (now, ok)
    return ok

def jb_sorted():
    return sorted(mandatory_channels.items(), key=lambda kv: kv[1].get('btn_id') or 0)

def jb_labels():
    """{channel_id: 'Main Channel 1'} - numbered only when a kind appears more than once."""
    items = jb_sorted()
    totals = {}
    for _cid, inf in items: totals[inf.get('kind') or 'channel'] = totals.get(inf.get('kind') or 'channel', 0) + 1
    seen, out = {}, {}
    for cid, inf in items:
        k = inf.get('kind') or 'channel'
        seen[k] = seen.get(k, 0) + 1
        ico, name = JB_KINDS.get(k, JB_KINDS['channel'])
        out[cid] = (ico, f"{name} {seen[k]}" if totals[k] > 1 else name, k)
    return out

def jb_link(channel_id, info):
    if info.get('link'): return info['link']
    u = (info.get('username') or '').replace('@', '')
    if u: return f"https://t.me/{u}"
    return f"https://t.me/c/{str(channel_id).replace('-100', '')}"

_CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩'

def _hx(t): return _html.escape(str(t or ''))

DEFAULT_GATE_TEXT = (
    "<pre>🔒 ACCESS LOCKED</pre>\n"
    "✦ <b>{bot_name}</b> ✦\n\n"
    "👋 Hi <b>{name}</b>, <i>join our channels to unlock the bot.</i>\n"
    "{progress}\n"
    "📣 <b>Required channels</b>\n"
    "<blockquote>{channels}</blockquote>\n\n"
    "🪜 <b>How to unlock</b>\n"
    "<blockquote>1️⃣ Tap each button below to join\n"
    "2️⃣ Press ✅ <b>Continue</b> to unlock</blockquote>\n\n"
    "🛡️ <i>Access opens the moment you are verified.</i>")

def build_gate_message(channels, name='there', user_id=None):
    """channels: list of (channel_id, info). Returns (text, markup)."""
    labels = jb_labels()
    rows = []
    _missing = {c for c, _i in channels}
    _order = [c for c, _i in jb_sorted() if c in labels and (c in _missing or jb_is_verified(c))]
    for i, cid in enumerate(_order):
        ico, lab, _k = labels[cid]
        _st = '❌ Not joined' if cid in _missing else '✅ Joined'
        rows.append(f"{_CIRCLED[i] if i < 10 else str(i + 1) + '.'} {ico} {_hx(lab)} — {_st}")
    if not rows:
        for i, (cid, inf) in enumerate(channels):
            ico, lab, _k = labels.get(cid, (*JB_KINDS['channel'], 'channel'))
            rows.append(f"{_CIRCLED[i] if i < 10 else str(i + 1) + '.'} {ico} {_hx(lab)} — ❌ Not joined")
    ch_txt = "\n".join(rows)
    custom = get_setting('gate_msg', '')
    if custom:      # admin-written gate text stays in legacy Markdown (unchanged behaviour)
        tpl = custom
        _total = max(len(mandatory_channels), len(channels)); _done = max(0, _total - len(channels))
        _bar = '▰' * _done + '▱' * (_total - _done) if _total <= 10 else ''
        progress = f"{_bar} `{_done}/{_total}`".strip()
        text = (tpl.replace('{bot_name}', _md(NAME)).replace('{name}', _md(name))
                   .replace('{progress}', progress).replace('{channels}', _md(ch_txt)))
        if '{channels}' not in custom: text += "\n\n" + _md(ch_txt)
    else:
        _total = max(len(mandatory_channels), len(channels)); _done = max(0, _total - len(channels))
        progress = ""
        if _done > 0 and _total <= 10:      # only shown once the user has joined some channels
            progress = f"\n📊 <b>Progress</b>  {'▰' * _done + '▱' * (_total - _done)} <code>{_done}/{_total}</code>\n"
        text = (_HTML_MARK + DEFAULT_GATE_TEXT.replace('{bot_name}', _hx(NAME)).replace('{name}', _hx(name))
                   .replace('{progress}', progress).replace('{channels}', ch_txt))
    markup = types.InlineKeyboardMarkup(row_width=1)
    for cid, inf in channels:
        ico, lab, k = labels.get(cid, (*JB_KINDS['channel'], 'channel'))
        markup.row(ColorButton(f"{ico} {lab}", 'danger' if k == 'group' else 'primary', url=jb_link(cid, inf)))
    markup.row(ColorButton('✅ Continue', 'success', callback_data='check_subscription_status'))
    return text, markup

def create_subscription_check_message(not_joined_channels, user_id=None):
    """Gate shown to users who have not joined every required channel."""
    name = 'there'
    if user_id:
        try: name = bot.get_chat(user_id).first_name or 'there'
        except Exception: pass
    return build_gate_message(not_joined_channels, name, user_id)

# --- Database Lock ---
DB_LOCK = threading.Lock()

# --- User Management Functions ---
def is_user_banned(user_id):
    """Check if user is banned"""
    return user_id in banned_users

def ban_user_db(user_id, reason, banned_by):
    """Ban a user"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            ban_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO banned_users (user_id, reason, banned_by, ban_date) VALUES (?, ?, ?, ?)',
                      (user_id, reason, banned_by, ban_date))
            conn.commit()
            banned_users.add(user_id)
            logger.warning(f"User {user_id} banned by {banned_by}. Reason: {reason}")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error banning user {user_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error banning user {user_id}: {e}", exc_info=True)
            return False
        finally:
            conn.close()

def unban_user_db(user_id):
    """Unban a user"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM banned_users WHERE user_id = ?', (user_id,))
            conn.commit()
            banned_users.discard(user_id)
            logger.info(f"User {user_id} unbanned")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error unbanning user {user_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error unbanning user {user_id}: {e}", exc_info=True)
            return False
        finally:
            conn.close()

def set_user_limit_db(user_id, limit, set_by):
    """Set custom file limit for a user"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            set_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO user_limits (user_id, file_limit, set_by, set_date) VALUES (?, ?, ?, ?)',
                      (user_id, limit, set_by, set_date))
            conn.commit()
            user_limits[user_id] = limit
            logger.info(f"Set file limit {limit} for user {user_id} by {set_by}")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error setting limit for user {user_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error setting limit for user {user_id}: {e}", exc_info=True)
            return False
        finally:
            conn.close()

def remove_user_limit_db(user_id):
    """Remove custom file limit for a user"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM user_limits WHERE user_id = ?', (user_id,))
            conn.commit()
            if user_id in user_limits:
                del user_limits[user_id]
            logger.info(f"Removed custom limit for user {user_id}")
            return True
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error removing limit for user {user_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error removing limit for user {user_id}: {e}", exc_info=True)
            return False
        finally:
            conn.close()

# --- Modified Helper Functions ---
def get_user_folder(user_id):
    """Get or create user's folder for storing files"""
    user_folder = os.path.join(UPLOAD_BOTS_DIR, str(user_id))
    os.makedirs(user_folder, exist_ok=True)
    return user_folder

def get_user_file_limit(user_id):
    """Get the file upload limit for a user (UNLIMITED_FLAG/-1 or inf = unlimited)"""
    if user_id == OWNER_ID: return OWNER_LIMIT
    if user_id in admin_ids: return ADMIN_LIMIT
    if user_id in user_limits:
        return float('inf') if user_limits[user_id] == UNLIMITED_FLAG else user_limits[user_id]
    if user_id in user_subscriptions and user_subscriptions[user_id]['expiry'] > datetime.now():
        _lim = user_subscriptions[user_id].get('limit')
        if _lim == UNLIMITED_FLAG: return float('inf')
        return _lim or SUBSCRIBED_USER_LIMIT
    return free_limit() + get_referral_count(user_id) * ref_bonus()

def fmt_file_limit(v):
    """Human-readable file limit ('∞' for unlimited)"""
    if v == UNLIMITED_FLAG or v == float('inf'): return "∞"
    return str(v)

def get_user_file_count(user_id):
    """Get the number of files uploaded by a user"""
    return len(user_files.get(user_id, []))

def is_bot_running(script_owner_id, file_name):
    """Check if a bot script is currently running for a specific user"""
    script_key = f"{script_owner_id}_{file_name}"
    script_info = bot_scripts.get(script_key)
    if script_info and script_info.get('process'):
        try:
            proc = psutil.Process(script_info['process'].pid)
            is_running = proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            if not is_running:
                logger.warning(f"Process {script_info['process'].pid} for {script_key} found in memory but not running/zombie. Cleaning up.")
                if 'log_file' in script_info and hasattr(script_info['log_file'], 'close') and not script_info['log_file'].closed:
                    try:
                        script_info['log_file'].close()
                    except Exception as log_e:
                        logger.error(f"Error closing log file during zombie cleanup {script_key}: {log_e}")
                if script_key in bot_scripts:
                    del bot_scripts[script_key]
            return is_running
        except psutil.NoSuchProcess:
            logger.warning(f"Process for {script_key} not found (NoSuchProcess). Cleaning up.")
            if 'log_file' in script_info and hasattr(script_info['log_file'], 'close') and not script_info['log_file'].closed:
                try:
                     script_info['log_file'].close()
                except Exception as log_e:
                     logger.error(f"Error closing log file during cleanup of non-existent process {script_key}: {log_e}")
            if script_key in bot_scripts:
                 del bot_scripts[script_key]
            return False
        except Exception as e:
            logger.error(f"Error checking process status for {script_key}: {e}", exc_info=True)
            return False
    return False

def kill_process_tree(process_info):
    """Kill a process and all its children, ensuring log file is closed."""
    pid = None
    log_file_closed = False
    script_key = process_info.get('script_key', 'N/A') 

    try:
        if 'log_file' in process_info and hasattr(process_info['log_file'], 'close') and not process_info['log_file'].closed:
            try:
                process_info['log_file'].close()
                log_file_closed = True
                logger.info(f"Closed log file for {script_key} (PID: {process_info.get('process', {}).get('pid', 'N/A')})")
            except Exception as log_e:
                logger.error(f"Error closing log file during kill for {script_key}: {log_e}")

        process = process_info.get('process')
        if process and hasattr(process, 'pid'):
           pid = process.pid
           if pid: 
                try:
                    parent = psutil.Process(pid)
                    children = parent.children(recursive=True)
                    logger.info(f"Attempting to kill process tree for {script_key} (PID: {pid}, Children: {[c.pid for c in children]})")

                    for child in children:
                        try:
                            child.terminate()
                            logger.info(f"Terminated child process {child.pid} for {script_key}")
                        except psutil.NoSuchProcess:
                            logger.warning(f"Child process {child.pid} for {script_key} already gone.")
                        except Exception as e:
                            logger.error(f"Error terminating child {child.pid} for {script_key}: {e}. Trying kill...")
                            try: child.kill(); logger.info(f"Killed child process {child.pid} for {script_key}")
                            except Exception as e2: logger.error(f"Failed to kill child {child.pid} for {script_key}: {e2}")

                    gone, alive = psutil.wait_procs(children, timeout=1)
                    for p in alive:
                        logger.warning(f"Child process {p.pid} for {script_key} still alive. Killing.")
                        try: p.kill()
                        except Exception as e: logger.error(f"Failed to kill child {p.pid} for {script_key} after wait: {e}")

                    try:
                        parent.terminate()
                        logger.info(f"Terminated parent process {pid} for {script_key}")
                        try: parent.wait(timeout=1)
                        except psutil.TimeoutExpired:
                            logger.warning(f"Parent process {pid} for {script_key} did not terminate. Killing.")
                            parent.kill()
                            logger.info(f"Killed parent process {pid} for {script_key}")
                    except psutil.NoSuchProcess:
                        logger.warning(f"Parent process {pid} for {script_key} already gone.")
                    except Exception as e:
                        logger.error(f"Error terminating parent {pid} for {script_key}: {e}. Trying kill...")
                        try: parent.kill(); logger.info(f"Killed parent process {pid} for {script_key}")
                        except Exception as e2: logger.error(f"Failed to kill parent {pid} for {script_key}: {e2}")

                except psutil.NoSuchProcess:
                    logger.warning(f"Process {pid or 'N/A'} for {script_key} not found during kill. Already terminated?")
           else: logger.error(f"Process PID is None for {script_key}.")
        elif log_file_closed: logger.warning(f"Process object missing for {script_key}, but log file closed.")
        else: logger.error(f"Process object missing for {script_key}, and no log file. Cannot kill.")
    except Exception as e:
        logger.error(f"❌ Unexpected error killing process tree for PID {pid or 'N/A'} ({script_key}): {e}", exc_info=True)

# --- Map Telegram import names to actual PyPI package names ---
TELEGRAM_MODULES = {
    # Main Bot Frameworks
    'telebot': 'pyTelegramBotAPI',
    'telegram': 'python-telegram-bot',
    'python_telegram_bot': 'python-telegram-bot',
    'aiogram': 'aiogram',
    'pyrogram': 'pyrogram',
    'telethon': 'telethon',
    'telethon.sync': 'telethon', # Handle specific imports
    'from telethon.sync import telegramclient': 'telethon', # Example

    # Additional Libraries (add more specific mappings if import name differs)
    'telepot': 'telepot',
    'pytg': 'pytg',
    'tgcrypto': 'tgcrypto',
    'telegram_upload': 'telegram-upload',
    'telegram_send': 'telegram-send',
    'telegram_text': 'telegram-text',

    # MTProto & Low-Level
    'mtproto': 'telegram-mtproto', # Example, check actual package name
    'tl': 'telethon',  # Part of Telethon, install 'telethon'

    # Utilities & Helpers (examples, verify package names)
    'telegram_utils': 'telegram-utils',
    'telegram_logger': 'telegram-logger',
    'telegram_handlers': 'python-telegram-handlers',

    # Database Integrations (examples)
    'telegram_redis': 'telegram-redis',
    'telegram_sqlalchemy': 'telegram-sqlalchemy',

    # Payment & E-commerce (examples)
    'telegram_payment': 'telegram-payment',
    'telegram_shop': 'telegram-shop-sdk',

    # Testing & Debugging (examples)
    'pytest_telegram': 'pytest-telegram',
    'telegram_debug': 'telegram-debug',

    # Scraping & Analytics (examples)
    'telegram_scraper': 'telegram-scraper',
    'telegram_analytics': 'telegram-analytics',

    # NLP & AI (examples)
    'telegram_nlp': 'telegram-nlp-toogit',
    'telegram_ai': 'telegram-ai', # Assuming this exists

    # Web & API Integration (examples)
    'telegram_api': 'telegram-api-client',
    'telegram_web': 'telegram-web-integration',

    # Gaming & Interactive (examples)
    'telegram_games': 'telegram-games',
    'telegram_quiz': 'telegram-quiz-bot',

    # File & Media Handling (examples)
    'telegram_ffmpeg': 'telegram-ffmpeg',
    'telegram_media': 'telegram-media-utils',

    # Security & Encryption (examples)
    'telegram_2fa': 'telegram-twofa',
    'telegram_crypto': 'telegram-crypto-bot',

    # Localization & i18n (examples)
    'telegram_i18n': 'telegram-i18n',
    'telegram_translate': 'telegram-translate',

    # Common non-telegram examples
    'bs4': 'beautifulsoup4',
    'requests': 'requests',
    'pillow': 'Pillow', # Note the capitalization difference
    'cv2': 'opencv-python', # Common import name for OpenCV
    'yaml': 'PyYAML',
    'dotenv': 'python-dotenv',
    'dateutil': 'python-dateutil',
    'pandas': 'pandas',
    'numpy': 'numpy',
    'flask': 'Flask',
    'django': 'Django',
    'sqlalchemy': 'SQLAlchemy',
    'asyncio': None, # Core module, should not be installed
    'json': None,    # Core module
    'datetime': None,# Core module
    'os': None,      # Core module
    'sys': None,     # Core module
    're': None,      # Core module
    'time': None,    # Core module
    'math': None,    # Core module
    'random': None,  # Core module
    'logging': None, # Core module
    'threading': None,# Core module
    'subprocess':None,# Core module
    'zipfile':None,  # Core module
    'tempfile':None, # Core module
    'shutil':None,   # Core module
    'sqlite3':None,  # Core module
    'psutil': 'psutil',
    'atexit': None   # Core module
}

# --- Manual Modules Installation System ---
def save_install_log(user_id, module_name, package_name, status, log):
    """Save installation log to database"""
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            install_date = datetime.now().isoformat()
            c.execute('INSERT INTO install_logs (user_id, module_name, package_name, status, log, install_date) VALUES (?, ?, ?, ?, ?, ?)',
                      (user_id, module_name, package_name, status, log, install_date))
            conn.commit()
            logger.info(f"Saved install log for user {user_id}: {module_name} - {status}")
        except sqlite3.Error as e:
            logger.error(f"❌ SQLite error saving install log: {e}")
        except Exception as e:
            logger.error(f"❌ Unexpected error saving install log: {e}", exc_info=True)
        finally:
            conn.close()

def attempt_install_pip(module_name, message, manual_request=False):
    """Install Python package via pip"""
    package_name = TELEGRAM_MODULES.get(module_name.lower(), module_name) 
    if package_name is None: 
        logger.info(f"Module '{module_name}' is core. Skipping pip install.")
        return False, "Core module - no installation needed"
    
    try:
        if manual_request:
            bot.reply_to(message, f"🔄 Manual installation requested for `{module_name}` -> `{package_name}`...", parse_mode='Markdown')
        else:
            bot.reply_to(message, f"🐍 Module `{module_name}` not found. Installing `{package_name}`...", parse_mode='Markdown')
        
        command = [sys.executable, '-m', 'pip', 'install', package_name]
        logger.info(f"Running install: {' '.join(command)}")
        result = subprocess.run(command, capture_output=True, text=True, check=False, encoding='utf-8', errors='ignore')
        
        if result.returncode == 0:
            log_msg = f"Installed {package_name}. Output:\n{result.stdout}"
            logger.info(log_msg)
            success_msg = f"✅ Package `{package_name}` (for `{module_name}`) installed successfully."
            bot.reply_to(message, success_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, package_name, "success", log_msg)
            return True, log_msg
        else:
            error_msg = f"❌ Failed to install `{package_name}` for `{module_name}`.\nLog:\n```\n{result.stderr or result.stdout}\n```"
            logger.error(error_msg)
            if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
            bot.reply_to(message, error_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, package_name, "failed", error_msg)
            return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error installing `{package_name}`: {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, package_name, "error", error_msg)
        return False, error_msg

def attempt_install_npm(module_name, user_folder, message, manual_request=False):
    """Install Node package via npm"""
    try:
        if manual_request:
            bot.reply_to(message, f"🔄 Manual Node package installation requested for `{module_name}`...", parse_mode='Markdown')
        else:
            bot.reply_to(message, f"🟠 Node package `{module_name}` not found. Installing locally...", parse_mode='Markdown')
        
        command = ['npm', 'install', module_name]
        logger.info(f"Running npm install: {' '.join(command)} in {user_folder}")
        result = subprocess.run(command, capture_output=True, text=True, check=False, cwd=user_folder, encoding='utf-8', errors='ignore')
        
        if result.returncode == 0:
            log_msg = f"Installed {module_name}. Output:\n{result.stdout}"
            logger.info(log_msg)
            success_msg = f"✅ Node package `{module_name}` installed locally."
            bot.reply_to(message, success_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, module_name, "success", log_msg)
            return True, log_msg
        else:
            error_msg = f"❌ Failed to install Node package `{module_name}`.\nLog:\n```\n{result.stderr or result.stdout}\n```"
            logger.error(error_msg)
            if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
            bot.reply_to(message, error_msg, parse_mode='Markdown')
            save_install_log(message.from_user.id, module_name, module_name, "failed", error_msg)
            return False, error_msg
    except FileNotFoundError:
         error_msg = "❌ Error: 'npm' not found. Ensure Node.js/npm are installed and in PATH."
         logger.error(error_msg)
         bot.reply_to(message, error_msg)
         save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
         return False, error_msg
    except Exception as e:
        error_msg = f"❌ Error installing Node package `{module_name}`: {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message, error_msg)
        save_install_log(message.from_user.id, module_name, module_name, "error", error_msg)
        return False, error_msg

def manual_install_module_init(message):
    """Initialize manual module installation"""
    user_id = message.from_user.id
    
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
    
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked by admin. Try later.")
        return
    
    msg = bot.reply_to(message, "📦 Send module name to install (e.g., `requests` or `pillow`)\nFor Node.js: `npm:module_name`\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_manual_install_module)

def process_manual_install_module(message):
    """Process manual module installation"""
    user_id = message.from_user.id
    
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Installation cancelled.")
        return
    
    module_name = message.text.strip()
    
    # Check if it's a Node.js module
    if module_name.lower().startswith('npm:'):
        module_name = module_name[4:].strip()
        user_folder = get_user_folder(user_id)
        success, log = attempt_install_npm(module_name, user_folder, message, manual_request=True)
    else:
        # Python module
        success, log = attempt_install_pip(module_name, message, manual_request=True)
    
    if success:
        logger.info(f"User {user_id} manually installed module: {module_name}")

# --- Database Operations ---
def save_user_file(user_id, file_name, file_type='py'):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type) VALUES (?, ?, ?)',
                      (user_id, file_name, file_type))
            conn.commit()
            if user_id not in user_files: user_files[user_id] = []
            user_files[user_id] = [(fn, ft) for fn, ft in user_files[user_id] if fn != file_name]
            user_files[user_id].append((file_name, file_type))
            logger.info(f"Saved file '{file_name}' ({file_type}) for user {user_id}")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error saving file for user {user_id}, {file_name}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error saving file for {user_id}, {file_name}: {e}", exc_info=True)
        finally: conn.close()

def remove_user_file_db(user_id, file_name):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (user_id, file_name))
            conn.commit()
            if user_id in user_files:
                user_files[user_id] = [f for f in user_files[user_id] if f[0] != file_name]
                if not user_files[user_id]: del user_files[user_id]
            logger.info(f"Removed file '{file_name}' for user {user_id} from DB")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error removing file for {user_id}, {file_name}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error removing file for {user_id}, {file_name}: {e}", exc_info=True)
        finally: conn.close()

def add_active_user(user_id):
    active_users.add(user_id) 
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            join_date = datetime.now().isoformat()
            c.execute('INSERT OR REPLACE INTO active_users (user_id, join_date, last_seen) VALUES (?, ?, ?)', 
                      (user_id, join_date, join_date))
            conn.commit()
            logger.info(f"Added/Updated active user {user_id} in DB")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error adding active user {user_id}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error adding active user {user_id}: {e}", exc_info=True)
        finally: conn.close()

def save_subscription(user_id, expiry, plan_name=None, plan_limit=None):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            expiry_str = expiry.isoformat()
            if plan_name is None:  # plain extend -> keep existing plan
                _old = user_subscriptions.get(user_id, {})
                plan_name, plan_limit = _old.get('plan_name'), _old.get('limit')
            c.execute('INSERT OR REPLACE INTO subscriptions (user_id, expiry, plan_name, plan_limit) VALUES (?, ?, ?, ?)',
                      (user_id, expiry_str, plan_name, plan_limit))
            conn.commit()
            user_subscriptions[user_id] = {'expiry': expiry, 'plan_name': plan_name, 'limit': plan_limit}
            logger.info(f"Saved subscription for {user_id}, expiry {expiry_str}")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error saving subscription for {user_id}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error saving subscription for {user_id}: {e}", exc_info=True)
        finally: conn.close()

def remove_subscription_db(user_id):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            c.execute('DELETE FROM subscriptions WHERE user_id = ?', (user_id,))
            conn.commit()
            if user_id in user_subscriptions: del user_subscriptions[user_id]
            logger.info(f"Removed subscription for {user_id} from DB")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error removing subscription for {user_id}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error removing subscription for {user_id}: {e}", exc_info=True)
        finally: conn.close()

def add_admin_db(admin_id, added_by):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        try:
            added_date = datetime.now().isoformat()
            c.execute('INSERT OR IGNORE INTO admins (user_id, added_by, added_date) VALUES (?, ?, ?)', 
                      (admin_id, added_by, added_date))
            conn.commit()
            admin_ids.add(admin_id) 
            logger.info(f"Added admin {admin_id} to DB by {added_by}")
        except sqlite3.Error as e: logger.error(f"❌ SQLite error adding admin {admin_id}: {e}")
        except Exception as e: logger.error(f"❌ Unexpected error adding admin {admin_id}: {e}", exc_info=True)
        finally: conn.close()

def remove_admin_db(admin_id):
    if admin_id == OWNER_ID:
        logger.warning("Attempted to remove OWNER_ID from admins.")
        return False 
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        c = conn.cursor()
        removed = False
        try:
            c.execute('SELECT 1 FROM admins WHERE user_id = ?', (admin_id,))
            if c.fetchone():
                c.execute('DELETE FROM admins WHERE user_id = ?', (admin_id,))
                conn.commit()
                removed = c.rowcount > 0 
                if removed: admin_ids.discard(admin_id); logger.info(f"Removed admin {admin_id} from DB")
                else: logger.warning(f"Admin {admin_id} found but delete affected 0 rows.")
            else:
                logger.warning(f"Admin {admin_id} not found in DB.")
                admin_ids.discard(admin_id)
            return removed
        except sqlite3.Error as e: logger.error(f"❌ SQLite error removing admin {admin_id}: {e}"); return False
        except Exception as e: logger.error(f"❌ Unexpected error removing admin {admin_id}: {e}", exc_info=True); return False
        finally: conn.close()

# --- Menu creation (Inline and ReplyKeyboards) ---
# ============================================================
#  UI KIT  — shared look for every screen
# ============================================================
# 24 chars: wide enough that every card bubble fills to the same (maximum) width as the
# "script started" card, short enough not to wrap on normal phones.
UI_LINE = "━" * 24

def _md(text):
    """Escape legacy-Markdown special characters in user-supplied text."""
    return re.sub(r'([_*`\[])', r'\\\1', str(text or ''))

def ui_card(title, body_lines=None, footer=None):
    """Build a consistent card-style message (Markdown)."""
    out = [f"✦ *{title}* ✦", UI_LINE]
    if body_lines:
        out.extend(body_lines)
    if footer:
        out.extend([UI_LINE, footer])
    return "\n".join(out)

def get_referral_count(user_id):
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('SELECT COUNT(*) FROM referrals WHERE referrer_id = ?', (user_id,))
            n = c.fetchone()[0]
            conn.close()
            return n
    except Exception as e:
        logger.error(f"Referral count error for {user_id}: {e}")
        return 0

def add_referral(referrer_id, referred_id):
    """Returns True if a NEW referral was recorded."""
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('INSERT OR IGNORE INTO referrals (referred_id, referrer_id, ref_date) VALUES (?, ?, ?)',
                      (referred_id, referrer_id, datetime.now().isoformat()))
            added = c.rowcount > 0
            conn.commit(); conn.close()
            return added
    except Exception as e:
        logger.error(f"Add referral error: {e}")
        return False

# --- Plans (admin-created, unlimited) ---
def add_plan_db(name, file_limit, days, price, admin_id, discount=0, description='', active=True):
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('INSERT INTO plans (name, file_limit, days, price, created_by, created_date, discount, description, active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                      (name, file_limit, days, price, admin_id, datetime.now().isoformat(), int(discount or 0), description or '', 1 if active else 0))
            conn.commit(); pid = c.lastrowid; conn.close()
            return pid
    except Exception as e:
        logger.error(f"Add plan error: {e}", exc_info=True)
        return None

def get_plans_db(include_off=False):
    """Active plans only by default; include_off=True also returns plans switched Off (admin view)."""
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute("SELECT id, name, file_limit, days, price, COALESCE(active, 1), COALESCE(discount, 0), COALESCE(description, '') FROM plans ORDER BY CASE WHEN file_limit = -1 THEN 1 ELSE 0 END, file_limit ASC, id ASC")
            rows = c.fetchall(); conn.close()
        out = [{'id': r[0], 'name': r[1], 'file_limit': r[2], 'days': r[3], 'price': r[4], 'active': bool(r[5]), 'discount': r[6], 'description': r[7]} for r in rows]
        return out if include_off else [p for p in out if p['active']]
    except Exception as e:
        logger.error(f"Get plans error: {e}", exc_info=True)
        return []

def get_plan_db(plan_id, include_off=False):
    for p in get_plans_db(include_off):
        if p['id'] == plan_id: return p
    return None

def toggle_plan_db(plan_id):
    """Flip On/Off. Returns the new state (True=On) or None if not found."""
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('SELECT COALESCE(active, 1) FROM plans WHERE id = ?', (plan_id,))
            row = c.fetchone()
            if not row: conn.close(); return None
            new = 0 if row[0] else 1
            c.execute('UPDATE plans SET active = ? WHERE id = ?', (new, plan_id))
            conn.commit(); conn.close()
            return bool(new)
    except Exception as e:
        logger.error(f"Toggle plan error: {e}", exc_info=True)
        return None

def update_plan_db(plan_id, name, file_limit, days, price, discount=0, description='', active=True):
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('UPDATE plans SET name = ?, file_limit = ?, days = ?, price = ?, discount = ?, description = ?, active = ? WHERE id = ?',
                      (name, file_limit, days, price, int(discount or 0), description or '', 1 if active else 0, plan_id))
            ok = c.rowcount > 0
            conn.commit(); conn.close()
            return ok
    except Exception as e:
        logger.error(f"Update plan error: {e}", exc_info=True)
        return False

def delete_plan_db(plan_id):
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('DELETE FROM plans WHERE id = ?', (plan_id,))
            ok = c.rowcount > 0
            conn.commit(); conn.close()
            return ok
    except Exception as e:
        logger.error(f"Delete plan error: {e}", exc_info=True)
        return False

def get_user_status(user_id):
    """Returns (status_label, expiry_info_line)."""
    expiry_info = ""
    if user_id == OWNER_ID: return "👑 Owner", expiry_info
    if user_id in admin_ids: return "🛡️ Admin", expiry_info
    if user_id in user_subscriptions:
        expiry_date = user_subscriptions[user_id].get('expiry')
        if expiry_date and expiry_date > datetime.now():
            days_left = (expiry_date - datetime.now()).days
            _pn = user_subscriptions[user_id].get('plan_name')
            _exp = "\n⏳ Expires In: ♾ Never" if days_left > 3650 else f"\n⏳ Expires In: {days_left} days"
            return (f"⭐ {_md(_pn)}" if _pn else "⭐ Premium"), _exp
        return "👤 User (Expired Sub)", expiry_info
    return "👤 User", expiry_info

def build_welcome_text(user, back=False):
    """Welcome / main-menu text for a telebot User object."""
    uid = user.id
    _custom = get_setting('welcome_msg', '')
    if _custom: return _welcome_render(user, _custom)
    status, expiry_info = get_user_status(uid)
    limit = get_user_file_limit(uid)
    limit_str = str(limit) if limit != float('inf') else "∞"
    uname = f"@{user.username}" if getattr(user, 'username', None) else "Not set"
    head = "Welcome back" if back else "Welcome"
    _bar_n = get_user_file_count(uid)
    _bar = ''
    if limit != float('inf') and limit > 0:
        _f = min(10, round(10 * _bar_n / limit)); _bar = '  ' + '▰' * _f + '▱' * (10 - _f)
    _unmd = lambda t: re.sub(r'\\([_*`\[])', r'\1', str(t or ''))
    _bar = _bar.strip()
    # Hero card: same compact "container" style as the Check Files / instance cards.
    # No <blockquote> (each one shrinks to its own width -> ragged edges) and every
    # line is kept short so nothing wraps; UI_LINE dividers then match the bubble width.
    _exp = _hx(_unmd(expiry_info)).strip()
    _lines = [
        f"✦ <b>{_hx(NAME)}</b> ✦",
        UI_LINE,
        f"👋 {head}, <b>{_hx(user.first_name)}</b>!",
        "🔓 <i>Access unlocked — all set</i>",
        UI_LINE,
        "🪪 <b>MY PROFILE</b>",
        f"👤 Name › <b>{_hx(user.first_name)}</b>",
        f"🆔 ID › <code>{uid}</code>",
        f"✳️ User › <code>{_hx(uname)}</code>",
        f"💳 Wallet › <b>{_hx(_fmt_bal(get_balance(uid)))}</b>",
        f"🔰 Plan › {_hx(_unmd(status))}",
    ]
    if _exp: _lines.append(_exp)
    _lines += [
        UI_LINE,
        "📈 <b>USAGE</b>",
        f"📁 Files › <b>{_bar_n} / {limit_str}</b>" + (f"  {_bar}" if _bar else ""),
        f"👥 Referrals › <b>{get_referral_count(uid)}</b>",
        UI_LINE,
        "🚀 <b>WHAT YOU CAN DO</b>",
        "⚙️ Host py, js, zip or GitHub",
        "🎁 Refer friends → earn slots",
        "🛡️ Every upload is scanned",
        UI_LINE,
        "👇 <i>Pick an option below</i>",
    ]
    return _HTML_MARK + "\n".join(_lines)

def create_main_menu_inline(user_id):
    """No inline buttons under the welcome card — all actions live in the bottom keyboard."""
    return types.InlineKeyboardMarkup(row_width=1)

def create_referral_menu(user_id):
    m = types.InlineKeyboardMarkup(row_width=1)
    m.row(ColorButton('🔙 Back to Main Menu', 'primary', callback_data='back_to_main'))
    return m

def referral_callback(call):
    user_id = call.from_user.id
    bot.answer_callback_query(call.id)
    try: me = bot.get_me().username
    except Exception: me = None
    link = f"https://t.me/{me}?start=ref_{user_id}" if me else "(link unavailable)"
    n = get_referral_count(user_id)
    text = ui_card("Refer & Earn", [
        f"👥 Your Referrals: *{n}*",
        f"🎁 Reward: *+{ref_bonus()}* file slot per friend",
        "",
        "🔗 Your invite link:",
        f"`{link}`",
        "",
        "Share it — when a new user starts the bot through your link, your slots increase automatically.",
    ])
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_referral_menu(user_id), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing referral menu: {e}")
        bot.send_message(call.message.chat.id, text, reply_markup=create_referral_menu(user_id), parse_mode='Markdown')

def create_reply_keyboard(user_id):
    """Bottom keyboard — built from the admin-controlled 🎛️ User Menu Buttons config."""
    def KB(text, style):
        btn = types.KeyboardButton(text)
        btn.color_style = style   # set after init (init auto-assigns a style)
        return btn
    cfg = um_cfg()
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    pend, any_row = [], False
    for k in cfg['order']:
        it = cfg['items'].get(k)
        if not it or it.get('deleted') or not it.get('on', True): continue
        btn = KB(it['label'], it.get('style', 'primary'))
        if it.get('wide'):
            if pend: kb.row(*pend); pend = []
            kb.row(btn); any_row = True
        else:
            pend.append(btn); any_row = True
            if len(pend) == 2: kb.row(*pend); pend = []
    if pend: kb.row(*pend)
    if user_id in admin_ids:
        kb.row(KB('👑 Admin Panel', 'danger')); any_row = True
    return kb if any_row else types.ReplyKeyboardRemove()

def create_control_buttons(script_owner_id, file_name, is_running=True, viewer_id=None):
    B = types.InlineKeyboardButton
    tag = f'{script_owner_id}_{file_name}'
    if is_running:
        btns = [B("🔴 Off", callback_data=f'stop_{tag}'), B("🔄 Restart", callback_data=f'restart_{tag}'),
                B("🗑️ Delete", callback_data=f'delete_{tag}'), B("📜 Logs", callback_data=f'logs_{tag}')]
    else:
        btns = [B("🟢 On", callback_data=f'start_{tag}'), B("🗑️ Delete", callback_data=f'delete_{tag}'),
                B("📜 Logs", callback_data=f'logs_{tag}')]
    btns.append(B("🔗 Bot URL", callback_data=f'boturl_{tag}'))
    btns.append(B("📁 Backup/Restore", callback_data=f'fbk_{tag}'))
    if viewer_id is not None and viewer_id != script_owner_id:
        # Admin opened this file from the User Hosting panel -> go back to that user's list
        btns.append(B("🔙 Back to User Files", callback_data=f'uh_user_{script_owner_id}'))
    else:
        btns.append(B("🔙 Back to Files", callback_data='check_files'))
    markup = types.InlineKeyboardMarkup(row_width=2)
    for i in range(0, len(btns), 2):   # 2 columns
        markup.row(*btns[i:i+2])
    return markup

def _pname(n):
    """Plan name without a leading 💎 (the UI adds its own, avoids double emoji)."""
    n = str(n or '').strip()
    while n.startswith('💎'): n = n[1:].lstrip()
    return n

class ColorButton(types.InlineKeyboardButton):
    """Inline button with an explicit color: 'primary' | 'success' | 'danger'."""
    def __init__(self, text, style=None, **kwargs):
        super().__init__(text, **kwargs)
        if style:
            self.color_style = style


def create_admin_panel():
    B, G, R = 'primary', 'success', 'danger'
    lock_text = '🔓 Unlock Bot' if bot_locked else '🔒 Lock Bot'
    lock_data = 'unlock_bot' if bot_locked else 'lock_bot'
    lock_style = G if bot_locked else R
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(ColorButton('📊 Statistics', B, callback_data='stats'),
               ColorButton('👥 User Management', G, callback_data='user_management'))
    markup.row(ColorButton('💳 Subscriptions', G, callback_data='subscription'),
               ColorButton('📢 Broadcast', R, callback_data='broadcast'))
    markup.row(ColorButton('📢 Channel Add', B, callback_data='manage_mandatory_channels'),
               ColorButton('⚙️ Settings', G, callback_data='admin_settings'))
    markup.row(ColorButton(lock_text, lock_style, callback_data=lock_data),
               ColorButton('🟢 Run All Scripts', G, callback_data='run_all_scripts'))
    markup.row(ColorButton('🛠️ Admin Install', B, callback_data='admin_install'),
               ColorButton('👮 Manage Admins', G, callback_data='ma_menu'))
    markup.row(ColorButton('🖥️ User Hosting', G, callback_data='uh_list_0'),
               ColorButton('💎 Plans', B, callback_data='plan_manage'))
    markup.row(ColorButton('💎 Create Plan', G, callback_data='plan_create'),
               ColorButton('🛒 User Orders', B, callback_data='ord_list'))
    markup.row(ColorButton('💳 Payment Gateway', G, callback_data='pg_menu'),
               ColorButton('➕ Add Balance', G, callback_data='pg_addbal'))
    markup.row(ColorButton('🔗 Join Buttons', G, callback_data='jb_menu'),
               ColorButton('🔗 Support Links', B, callback_data='links_menu'))
    markup.row(ColorButton('🎛️ Menu Buttons', B, callback_data='um_menu'),
               ColorButton('📁 Free Upload Limit', G, callback_data='fl_menu'))
    markup.row(ColorButton('🎁 Generate Code', G, callback_data='gift_menu'),
               ColorButton('👋 Welcome Message', G, callback_data='wm_menu'))
    markup.row(ColorButton('🛠️ Maintenance' + (' 🔴' if maint_on() else ''), R if maint_on() else B, callback_data='maint_menu'),
               ColorButton('📁 Backup', G, callback_data='bk_menu'))
    markup.row(ColorButton(f'🚨 Breaches ({breach_count()})', R if breach_count() else B, callback_data='brc_log_0'),
               ColorButton('👥 Plan Members', G, callback_data='plan_members'))
    markup.row(ColorButton('🎨 Button Colour', B, callback_data='abc_menu'))
    markup.row(ColorButton('🔙 Back to Main Menu', B, callback_data='back_to_main'))
    return markup

def create_user_management_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton('🚫 Ban User', callback_data='ban_user'),
        types.InlineKeyboardButton('✅ Unban User', callback_data='unban_user')
    )
    markup.row(
        types.InlineKeyboardButton('📊 User Info', callback_data='user_info'),
        types.InlineKeyboardButton('👥 All Users', callback_data='all_users')
    )
    markup.row(
        types.InlineKeyboardButton('🔧 Set User Limit', callback_data='set_user_limit'),
        types.InlineKeyboardButton('🗑️ Remove User Limit', callback_data='remove_user_limit')
    )
    markup.row(types.InlineKeyboardButton('🔙 Back to Main', callback_data='back_to_main'))
    return markup

def create_subscription_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        ColorButton('➕ Add', 'success', callback_data='add_subscription'),
        ColorButton('➖ Remove', 'danger', callback_data='remove_subscription')
    )
    markup.row(ColorButton('🔍 Check Subscription', 'primary', callback_data='check_subscription'))
    markup.row(ColorButton('🔙 Back to Main', 'primary', callback_data='back_to_main'))
    return markup

def create_admin_settings_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(
        types.InlineKeyboardButton('📊 System Info', callback_data='system_info'),
        types.InlineKeyboardButton('📈 Bot Performance', callback_data='bot_performance')
    )
    markup.row(
        types.InlineKeyboardButton('🧹 Cleanup Files', callback_data='cleanup_files'),
        types.InlineKeyboardButton('📋 Installation Logs', callback_data='install_logs')
    )
    markup.row(types.InlineKeyboardButton('🔙 Back to Main', callback_data='back_to_main'))
    return markup

# --- File Handling ---
def handle_zip_file(downloaded_file_content, file_name_zip, message):
    user_id = message.from_user.id
    user_folder = get_user_folder(user_id)
    temp_dir = None 
    try:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        logger.info(f"Temp dir for zip: {temp_dir}")
        zip_path = os.path.join(temp_dir, file_name_zip)
        with open(zip_path, 'wb') as new_file: new_file.write(downloaded_file_content)
        
        # Security check for ZIP
        is_safe, security_msg = scan_zip_security(zip_path)
        if not is_safe:
            # Send security warning to admin for approval
            report_security_breach(message.from_user, file_name_zip, security_msg, 'ZIP archive')
            card = _sec_approval_card(message.from_user, file_name_zip, 'ZIP archive', security_msg)
            markup = _sec_approval_markup(message.from_user, f"approve_zip_{user_id}_{file_name_zip}", f"reject_zip_{user_id}_{file_name_zip}")
            for admin_id in admin_ids:
                try: send_admin_card(admin_id, card, markup)
                except Exception as e: logger.error(f"Failed to send security warning to admin {admin_id}: {e}")
            
            # Store the file content for later approval
            if user_id not in pending_zip_files:
                pending_zip_files[user_id] = {}
            pending_zip_files[user_id][file_name_zip] = downloaded_file_content
            
            bot.reply_to(message, _gh_card("🛡️ <b>SECURITY REVIEW</b>", f"📁 <b>File</b> › <code>{_html.escape(str(file_name_zip))}</code>", quote="Your file is waiting for admin approval.\nYou will be notified as soon as it is reviewed."), parse_mode='HTML')
            return

        # Process ZIP file if safe
        process_zip_file(zip_path, user_id, user_folder, file_name_zip, message, temp_dir)
        
    except zipfile.BadZipFile as e:
        logger.error(f"Bad zip file from {user_id}: {e}")
        bot.reply_to(message, f"❌ Error: Invalid/corrupted ZIP. {e}")
    except Exception as e:
        logger.error(f"❌ Error processing zip for {user_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing zip: {str(e)}")
    finally:
        if temp_dir and os.path.exists(temp_dir):
            try: shutil.rmtree(temp_dir); logger.info(f"Cleaned temp dir: {temp_dir}")
            except Exception as e: logger.error(f"Failed to clean temp dir {temp_dir}: {e}", exc_info=True)

def process_zip_file(zip_path, user_id, user_folder, file_name_zip, message, temp_dir=None):
    """Process ZIP file extraction and setup"""
    cleanup_temp = False
    if temp_dir is None:
        temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_")
        cleanup_temp = True
        
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Check for safe paths
            for member in zip_ref.infolist():
                member_path = os.path.abspath(os.path.join(temp_dir, member.filename))
                if not member_path.startswith(os.path.abspath(temp_dir)):
                    raise zipfile.BadZipFile(f"Zip has unsafe path: {member.filename}")
            zip_ref.extractall(temp_dir)
            logger.info(f"Extracted zip to {temp_dir}")

        extracted_items = os.listdir(temp_dir)
        py_files = [f for f in extracted_items if f.endswith('.py')]
        js_files = [f for f in extracted_items if f.endswith('.js')]
        req_file = 'requirements.txt' if 'requirements.txt' in extracted_items else None
        pkg_json = 'package.json' if 'package.json' in extracted_items else None

        if req_file:
            req_path = os.path.join(temp_dir, req_file)
            logger.info(f"requirements.txt found, installing: {req_path}")
            bot.reply_to(message, _gh_card("🔄 <b>INSTALLING</b>", f"🐍 <b>Python deps</b> › <code>{_html.escape(str(req_file))}</code>", "▱▱▱▱▱▱▱▱▱▱ <i>Please wait…</i>"), parse_mode='HTML')
            try:
                command = [sys.executable, '-m', 'pip', 'install', '-r', req_path]
                result = subprocess.run(command, capture_output=True, text=True, check=True, encoding='utf-8', errors='ignore')
                logger.info(f"pip install from requirements.txt OK. Output:\n{result.stdout}")
                bot.reply_to(message, _gh_card("✅ <b>DEPS INSTALLED</b>", f"🐍 <b>Python deps</b> › <code>{_html.escape(str(req_file))}</code>", "▰▰▰▰▰▰▰▰▰▰ <i>Done</i>"), parse_mode='HTML')
            except subprocess.CalledProcessError as e:
                error_msg = f"❌ Failed to install Python deps from `{req_file}`.\nLog:\n```\n{e.stderr or e.stdout}\n```"
                logger.error(error_msg)
                if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
                bot.reply_to(message, error_msg, parse_mode='Markdown'); return
            except Exception as e:
                 error_msg = f"❌ Unexpected error installing Python deps: {e}"
                 logger.error(error_msg, exc_info=True); bot.reply_to(message, error_msg); return

        if pkg_json:
            logger.info(f"package.json found, npm install in: {temp_dir}")
            bot.reply_to(message, _gh_card("🔄 <b>INSTALLING</b>", f"🟨 <b>Node deps</b> › <code>{_html.escape(str(pkg_json))}</code>", "▱▱▱▱▱▱▱▱▱▱ <i>Please wait…</i>"), parse_mode='HTML')
            try:
                command = ['npm', 'install']
                result = subprocess.run(command, capture_output=True, text=True, check=True, cwd=temp_dir, encoding='utf-8', errors='ignore')
                logger.info(f"npm install OK. Output:\n{result.stdout}")
                bot.reply_to(message, _gh_card("✅ <b>DEPS INSTALLED</b>", f"🟨 <b>Node deps</b> › <code>{_html.escape(str(pkg_json))}</code>", "▰▰▰▰▰▰▰▰▰▰ <i>Done</i>"), parse_mode='HTML')
            except FileNotFoundError:
                bot.reply_to(message, "❌ 'npm' not found. Cannot install Node deps."); return 
            except subprocess.CalledProcessError as e:
                error_msg = f"❌ Failed to install Node deps from `{pkg_json}`.\nLog:\n```\n{e.stderr or e.stdout}\n```"
                logger.error(error_msg)
                if len(error_msg) > 4000: error_msg = error_msg[:4000] + "\n... (Log truncated)"
                bot.reply_to(message, error_msg, parse_mode='Markdown'); return
            except Exception as e:
                 error_msg = f"❌ Unexpected error installing Node deps: {e}"
                 logger.error(error_msg, exc_info=True); bot.reply_to(message, error_msg); return

        main_script_name = None; file_type = None
        preferred_py = ['main.py', 'bot.py', 'app.py']; preferred_js = ['index.js', 'main.js', 'bot.js', 'app.js']
        for p in preferred_py:
            if p in py_files: main_script_name = p; file_type = 'py'; break
        if not main_script_name:
             for p in preferred_js:
                 if p in js_files: main_script_name = p; file_type = 'js'; break
        if not main_script_name:
            if py_files: main_script_name = py_files[0]; file_type = 'py'
            elif js_files: main_script_name = js_files[0]; file_type = 'js'
        if not main_script_name:
            bot.reply_to(message, _gh_card("❌ <b>NO SCRIPT FOUND</b>", quote="The archive has no <code>.py</code> or <code>.js</code> file."), parse_mode='HTML'); return

        logger.info(f"Moving extracted files from {temp_dir} to {user_folder}")
        moved_count = 0
        for item_name in os.listdir(temp_dir):
            src_path = os.path.join(temp_dir, item_name)
            dest_path = os.path.join(user_folder, item_name)
            if os.path.isdir(dest_path): shutil.rmtree(dest_path)
            elif os.path.exists(dest_path): os.remove(dest_path)
            shutil.move(src_path, dest_path); moved_count +=1
        logger.info(f"Moved {moved_count} items to {user_folder}")

        save_user_file(user_id, main_script_name, file_type)
        logger.info(f"Saved main script '{main_script_name}' ({file_type}) for {user_id} from zip.")
        main_script_path = os.path.join(user_folder, main_script_name)
        bot.reply_to(message, _gh_card("✅ <b>FILES EXTRACTED</b>", f"🚀 <b>Main script</b> › <code>{_html.escape(str(main_script_name))}</code>", "▰▰▰▰▰▰▰▰▰▰ <i>Starting…</i>"), parse_mode='HTML')

        # Use user_id as script_owner_id for script key context
        if file_type == 'py':
             threading.Thread(target=run_script, args=(main_script_path, user_id, user_folder, main_script_name, message)).start()
        elif file_type == 'js':
             threading.Thread(target=run_js_script, args=(main_script_path, user_id, user_folder, main_script_name, message)).start()
             
    except Exception as e:
        logger.error(f"Error processing zip file: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing zip: {str(e)}")
    finally:
        if cleanup_temp and temp_dir and os.path.exists(temp_dir):
            try: shutil.rmtree(temp_dir); logger.info(f"Cleaned temp dir: {temp_dir}")
            except Exception as e: logger.error(f"Failed to clean temp dir {temp_dir}: {e}", exc_info=True)

def handle_js_file(file_path, script_owner_id, user_folder, file_name, message):
    try:
        save_user_file(script_owner_id, file_name, 'js')
        threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, file_name, message)).start()
    except Exception as e:
        logger.error(f"❌ Error processing JS file {file_name} for {script_owner_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing JS file: {str(e)}")

def handle_py_file(file_path, script_owner_id, user_folder, file_name, message):
    try:
        save_user_file(script_owner_id, file_name, 'py')
        threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, file_name, message)).start()
    except Exception as e:
        logger.error(f"❌ Error processing Python file {file_name} for {script_owner_id}: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error processing Python file: {str(e)}")

# --- Automatic Package Installation & Script Running ---
def _script_started_text(kind, file_name, pid, owner_id):
    icon = '🐍' if kind == 'Python' else '🟨'
    return "\n".join([
        f"✅ <b>{kind.upper()} SCRIPT STARTED</b>", UI_LINE,
        "<blockquote>"
        f"📁 <b>File</b> › <code>{_html.escape(str(file_name))}</code>\n"
        f"{icon} <b>Type</b> › {kind}\n"
        f"🔢 <b>PID</b> › <code>{pid}</code>\n"
        f"🟢 <b>Status</b> › Running</blockquote>",
        f"👤 <b>Owner</b> › <code>{owner_id}</code>", "",
        "👇 <i>Manage your script below</i>"])

def _script_started_markup(owner_id, file_name):
    m = types.InlineKeyboardMarkup(row_width=3)
    m.row(ColorButton("📜 Logs", 'primary', callback_data=f'logs_{owner_id}_{file_name}'),
          ColorButton("🔄 Restart", 'success', callback_data=f'restart_{owner_id}_{file_name}'))
    m.row(ColorButton("🔴 Stop", 'danger', callback_data=f'stop_{owner_id}_{file_name}'),
          ColorButton("📁 My Files", 'primary', callback_data='check_files'))
    return m

def run_script(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt=1):
    """Run a Python script from the owner's project root; discard accidental path prefixes."""
    # Telegram filenames / old DB records may contain a relative path such as
    # ./data/upload_bots/<id>/app.py. The project folder is already supplied as
    # user_folder, so joining that whole value duplicates the directory tree.
    user_folder = os.path.abspath(user_folder)
    file_name = os.path.basename(str(file_name or script_path).replace('\\', '/'))
    script_path = os.path.abspath(os.path.join(user_folder, file_name))
    if os.path.commonpath([user_folder, script_path]) != user_folder:
        bot.reply_to(message_obj_for_reply, "❌ Invalid script path.")
        return
    max_attempts = 2
    if attempt > max_attempts:
        bot.reply_to(message_obj_for_reply, f"❌ Failed to run '{file_name}' after {max_attempts} attempts. Check logs.")
        return

    script_key = f"{script_owner_id}_{file_name}"
    logger.info(f"Attempt {attempt} to run Python script: {script_path} (Key: {script_key}) for user {script_owner_id}")

    try:
        if not os.path.exists(script_path):
             bot.reply_to(message_obj_for_reply, f"❌ Error: Script '{file_name}' not found at '{script_path}'!")
             logger.error(f"Script not found: {script_path} for user {script_owner_id}")
             if script_owner_id in user_files:
                 user_files[script_owner_id] = [f for f in user_files.get(script_owner_id, []) if f[0] != file_name]
             remove_user_file_db(script_owner_id, file_name)
             return

        if attempt == 1:
            check_command = [sys.executable, script_path]
            logger.info(f"Running Python pre-check: {' '.join(check_command)}")
            check_proc = None
            try:
                check_proc = subprocess.Popen(check_command, cwd=user_folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='ignore', env=_script_env(script_owner_id, file_name))
                stdout, stderr = check_proc.communicate(timeout=5)
                return_code = check_proc.returncode
                logger.info(f"Python Pre-check early. RC: {return_code}. Stderr: {stderr[:200]}...")
                if return_code != 0 and stderr:
                    match_py = re.search(r"ModuleNotFoundError: No module named '(.+?)'", stderr)
                    if match_py:
                        module_name = match_py.group(1).strip().strip("'\"")
                        logger.info(f"Detected missing Python module: {module_name}")
                        success, _ = attempt_install_pip(module_name, message_obj_for_reply)
                        if success:
                            logger.info(f"Install OK for {module_name}. Retrying run_script...")
                            bot.reply_to(message_obj_for_reply, f"🔄 Install successful. Retrying '{file_name}'...")
                            time.sleep(2)
                            threading.Thread(target=run_script, args=(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt + 1)).start()
                            return
                        else:
                            bot.reply_to(message_obj_for_reply, f"❌ Install failed. Cannot run '{file_name}'.")
                            return
                    else:
                         error_summary = stderr[:500]
                         bot.reply_to(message_obj_for_reply, f"❌ Error in script pre-check for '{file_name}':\n```\n{error_summary}\n```\nFix the script.", parse_mode='Markdown')
                         return
            except subprocess.TimeoutExpired:
                logger.info("Python Pre-check timed out (>5s), imports likely OK. Killing check process.")
                if check_proc and check_proc.poll() is None: check_proc.kill(); check_proc.communicate()
                logger.info("Python Check process killed. Proceeding to long run.")
            except FileNotFoundError:
                 logger.error(f"Python interpreter not found: {sys.executable}")
                 bot.reply_to(message_obj_for_reply, f"❌ Error: Python interpreter '{sys.executable}' not found.")
                 return
            except Exception as e:
                 logger.error(f"Error in Python pre-check for {script_key}: {e}", exc_info=True)
                 bot.reply_to(message_obj_for_reply, f"❌ Unexpected error in script pre-check for '{file_name}': {e}")
                 return
            finally:
                 if check_proc and check_proc.poll() is None:
                     logger.warning(f"Python Check process {check_proc.pid} still running. Killing.")
                     check_proc.kill(); check_proc.communicate()

        logger.info(f"Starting long-running Python process for {script_key}")
        log_file_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        log_file = None; process = None
        try: log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        except Exception as e:
             logger.error(f"Failed to open log file '{log_file_path}' for {script_key}: {e}", exc_info=True)
             bot.reply_to(message_obj_for_reply, f"❌ Failed to open log file '{log_file_path}': {e}")
             return
        try:
            startupinfo = None; creationflags = 0
            if os.name == 'nt':
                 startupinfo = subprocess.STARTUPINFO(); startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                 startupinfo.wShowWindow = subprocess.SW_HIDE
            process = subprocess.Popen(
                [sys.executable, script_path], cwd=user_folder, env=_script_env(script_owner_id, file_name), stdout=log_file, stderr=log_file,
                stdin=subprocess.PIPE, startupinfo=startupinfo, creationflags=creationflags,
                encoding='utf-8', errors='ignore'
            )
            logger.info(f"Started Python process {process.pid} for {script_key}")
            bot_scripts[script_key] = {
                'process': process, 'log_file': log_file, 'file_name': file_name,
                'chat_id': message_obj_for_reply.chat.id, # Chat ID for potential future direct replies from script, defaults to admin/triggering user
                'script_owner_id': script_owner_id, # Actual owner of the script
                'start_time': datetime.now(), 'user_folder': user_folder, 'type': 'py', 'script_key': script_key
            }
            bot.reply_to(message_obj_for_reply, _script_started_text('Python', file_name, process.pid, script_owner_id), parse_mode='HTML',
                         reply_markup=_script_started_markup(script_owner_id, file_name))
        except FileNotFoundError:
             logger.error(f"Python interpreter {sys.executable} not found for long run {script_key}")
             bot.reply_to(message_obj_for_reply, f"❌ Error: Python interpreter '{sys.executable}' not found.")
             if log_file and not log_file.closed: log_file.close()
             if script_key in bot_scripts: del bot_scripts[script_key]
        except Exception as e:
            if log_file and not log_file.closed: log_file.close()
            error_msg = f"❌ Error starting Python script '{file_name}': {str(e)}"
            logger.error(error_msg, exc_info=True)
            bot.reply_to(message_obj_for_reply, error_msg)
            if process and process.poll() is None:
                 logger.warning(f"Killing potentially started Python process {process.pid} for {script_key}")
                 kill_process_tree({'process': process, 'log_file': log_file, 'script_key': script_key})
            if script_key in bot_scripts: del bot_scripts[script_key]
    except Exception as e:
        error_msg = f"❌ Unexpected error running Python script '{file_name}': {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message_obj_for_reply, error_msg)
        if script_key in bot_scripts:
             logger.warning(f"Cleaning up {script_key} due to error in run_script.")
             kill_process_tree(bot_scripts[script_key])
             del bot_scripts[script_key]

def run_js_script(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt=1):
    """Run a JS script from the owner's project root; discard accidental path prefixes."""
    user_folder = os.path.abspath(user_folder)
    file_name = os.path.basename(str(file_name or script_path).replace('\\', '/'))
    script_path = os.path.abspath(os.path.join(user_folder, file_name))
    if os.path.commonpath([user_folder, script_path]) != user_folder:
        bot.reply_to(message_obj_for_reply, "❌ Invalid script path.")
        return
    max_attempts = 2
    if attempt > max_attempts:
        bot.reply_to(message_obj_for_reply, f"❌ Failed to run '{file_name}' after {max_attempts} attempts. Check logs.")
        return

    script_key = f"{script_owner_id}_{file_name}"
    logger.info(f"Attempt {attempt} to run JS script: {script_path} (Key: {script_key}) for user {script_owner_id}")

    try:
        if not os.path.exists(script_path):
             bot.reply_to(message_obj_for_reply, f"❌ Error: Script '{file_name}' not found at '{script_path}'!")
             logger.error(f"JS Script not found: {script_path} for user {script_owner_id}")
             if script_owner_id in user_files:
                 user_files[script_owner_id] = [f for f in user_files.get(script_owner_id, []) if f[0] != file_name]
             remove_user_file_db(script_owner_id, file_name)
             return

        if attempt == 1:
            check_command = ['node', script_path]
            logger.info(f"Running JS pre-check: {' '.join(check_command)}")
            check_proc = None
            try:
                check_proc = subprocess.Popen(check_command, cwd=user_folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='ignore', env=_script_env(script_owner_id, file_name))
                stdout, stderr = check_proc.communicate(timeout=5)
                return_code = check_proc.returncode
                logger.info(f"JS Pre-check early. RC: {return_code}. Stderr: {stderr[:200]}...")
                if return_code != 0 and stderr:
                    match_js = re.search(r"Cannot find module '(.+?)'", stderr)
                    if match_js:
                        module_name = match_js.group(1).strip().strip("'\"")
                        if not module_name.startswith('.') and not module_name.startswith('/'):
                             logger.info(f"Detected missing Node module: {module_name}")
                             success, _ = attempt_install_npm(module_name, user_folder, message_obj_for_reply)
                             if success:
                                 logger.info(f"NPM Install OK for {module_name}. Retrying run_js_script...")
                                 bot.reply_to(message_obj_for_reply, f"🔄 NPM Install successful. Retrying '{file_name}'...")
                                 time.sleep(2)
                                 threading.Thread(target=run_js_script, args=(script_path, script_owner_id, user_folder, file_name, message_obj_for_reply, attempt + 1)).start()
                                 return
                             else:
                                 bot.reply_to(message_obj_for_reply, f"❌ NPM Install failed. Cannot run '{file_name}'.")
                                 return
                        else: logger.info(f"Skipping npm install for relative/core: {module_name}")
                    error_summary = stderr[:500]
                    bot.reply_to(message_obj_for_reply, f"❌ Error in JS script pre-check for '{file_name}':\n```\n{error_summary}\n```\nFix script or install manually.", parse_mode='Markdown')
                    return
            except subprocess.TimeoutExpired:
                logger.info("JS Pre-check timed out (>5s), imports likely OK. Killing check process.")
                if check_proc and check_proc.poll() is None: check_proc.kill(); check_proc.communicate()
                logger.info("JS Check process killed. Proceeding to long run.")
            except FileNotFoundError:
                 error_msg = "❌ Error: 'node' not found. Ensure Node.js is installed for JS files."
                 logger.error(error_msg)
                 bot.reply_to(message_obj_for_reply, error_msg)
                 return
            except Exception as e:
                 logger.error(f"Error in JS pre-check for {script_key}: {e}", exc_info=True)
                 bot.reply_to(message_obj_for_reply, f"❌ Unexpected error in JS pre-check for '{file_name}': {e}")
                 return
            finally:
                 if check_proc and check_proc.poll() is None:
                     logger.warning(f"JS Check process {check_proc.pid} still running. Killing.")
                     check_proc.kill(); check_proc.communicate()

        logger.info(f"Starting long-running JS process for {script_key}")
        log_file_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        log_file = None; process = None
        try: log_file = open(log_file_path, 'w', encoding='utf-8', errors='ignore')
        except Exception as e:
            logger.error(f"Failed to open log file '{log_file_path}' for JS script {script_key}: {e}", exc_info=True)
            bot.reply_to(message_obj_for_reply, f"❌ Failed to open log file '{log_file_path}': {e}")
            return
        try:
            startupinfo = None; creationflags = 0
            if os.name == 'nt':
                 startupinfo = subprocess.STARTUPINFO(); startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                 startupinfo.wShowWindow = subprocess.SW_HIDE
            process = subprocess.Popen(
                ['node', script_path], cwd=user_folder, env=_script_env(script_owner_id, file_name), stdout=log_file, stderr=log_file,
                stdin=subprocess.PIPE, startupinfo=startupinfo, creationflags=creationflags,
                encoding='utf-8', errors='ignore'
            )
            logger.info(f"Started JS process {process.pid} for {script_key}")
            bot_scripts[script_key] = {
                'process': process, 'log_file': log_file, 'file_name': file_name,
                'chat_id': message_obj_for_reply.chat.id, # Chat ID for potential future direct replies
                'script_owner_id': script_owner_id, # Actual owner of the script
                'start_time': datetime.now(), 'user_folder': user_folder, 'type': 'js', 'script_key': script_key
            }
            bot.reply_to(message_obj_for_reply, _script_started_text('JavaScript', file_name, process.pid, script_owner_id), parse_mode='HTML',
                         reply_markup=_script_started_markup(script_owner_id, file_name))
        except FileNotFoundError:
             error_msg = "❌ Error: 'node' not found for long run. Ensure Node.js is installed."
             logger.error(error_msg)
             if log_file and not log_file.closed: log_file.close()
             bot.reply_to(message_obj_for_reply, error_msg)
             if script_key in bot_scripts: del bot_scripts[script_key]
        except Exception as e:
            if log_file and not log_file.closed: log_file.close()
            error_msg = f"❌ Error starting JS script '{file_name}': {str(e)}"
            logger.error(error_msg, exc_info=True)
            bot.reply_to(message_obj_for_reply, error_msg)
            if process and process.poll() is None:
                 logger.warning(f"Killing potentially started JS process {process.pid} for {script_key}")
                 kill_process_tree({'process': process, 'log_file': log_file, 'script_key': script_key})
            if script_key in bot_scripts: del bot_scripts[script_key]
    except Exception as e:
        error_msg = f"❌ Unexpected error running JS script '{file_name}': {str(e)}"
        logger.error(error_msg, exc_info=True)
        bot.reply_to(message_obj_for_reply, error_msg)
        if script_key in bot_scripts:
             logger.warning(f"Cleaning up {script_key} due to error in run_js_script.")
             kill_process_tree(bot_scripts[script_key])
             del bot_scripts[script_key]

# --- Logic Functions (called by commands and text handlers) ---
def _logic_send_welcome(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    user_name = message.from_user.first_name

    logger.info(f"Welcome request from user_id: {user_id}")

    # Check if user is banned
    if is_user_banned(user_id):
        bot.send_message(chat_id, "❌ You are banned from using this bot.")
        return

    # Check mandatory subscription FIRST - before anything else
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.send_message(chat_id, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return

    if bot_locked and user_id not in admin_ids:
        bot.send_message(chat_id, "⚠️ Bot locked by admin. Try later.")
        return

    if user_id not in active_users:
        add_active_user(user_id)
        try:
            owner_notification = (f"🎉 New user!\n👤 Name: {user_name}\n🆔 ID: `{user_id}`")
            bot.send_message(OWNER_ID, owner_notification, parse_mode='Markdown')
        except Exception as e: 
            logger.error(f"⚠️ Failed to notify owner about new user {user_id}: {e}")

    welcome_msg_text = build_welcome_text(message.from_user)

    try:
        welcome_send(chat_id, message.from_user, create_main_menu_inline(user_id))
    except Exception as e:
        logger.error(f"Error sending welcome to {user_id}: {e}", exc_info=True)
        try:  # FIX: never leave the user without a Hero card
            bot.send_message(chat_id, f"✦ {NAME} ✦\n👋 Welcome, {user_name}!\n\n👇 Use the menu below.",
                             reply_markup=create_main_menu_inline(user_id))
        except Exception as e2:
            logger.error(f"Fallback hero failed for {user_id}: {e2}")
    try:  # FIX: the bottom menu must install even if the hero card failed
        bot.send_message(chat_id, "⌨️ Quick menu activated", reply_markup=create_reply_keyboard(user_id))
    except Exception as e:
        logger.error(f"Quick menu send failed for {user_id}: {e}")

def _logic_updates_channel(message):
    url = get_link('updates')
    if not url:
        bot.reply_to(message, "\n".join([
            "📢 <b>UPDATES CHANNEL</b>", UI_LINE,
            "<blockquote>🔒 The channel link isn't set yet.\n⏳ Please check back soon.</blockquote>"]),
            parse_mode='HTML'); return
    shown = _html.escape(re.sub(r'^https?://', '', url))
    text = "\n".join([
        "📢 <b>UPDATES CHANNEL</b>", UI_LINE,
        "<i>Official news, straight from the team.</i>", "",
        "<blockquote expandable>"
        "🚀 <b>New features</b> · fresh tools &amp; plans\n"
        "🎁 <b>Offers</b> · discounts &amp; redeem codes\n"
        "🛠️ <b>Maintenance</b> · downtime notices\n"
        "📌 <b>Announcements</b> · rules &amp; price changes"
        "</blockquote>", "",
        f"📡 <b>Channel</b> › {shown}",
        "🔔 <b>Tip</b> › turn on notifications so you never miss a drop",
        UI_LINE,
        "👇 <i>Tap below to join in one tap.</i>"])
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(ColorButton('📢 Join Updates Channel', 'primary', url=url))
    markup.row(ColorButton('🔗 Share Channel', 'success',
                           url=f"https://t.me/share/url?url={quote(url)}&text={quote('📢 Join for the latest updates, offers & plans!')}"))
    bot.reply_to(message, text, reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)

def _slot_bar(cur, lim):
    """▰▰▰▱▱▱▱▱▱▱ style usage bar ('' when the limit is unlimited)."""
    try:
        if lim == float('inf') or lim <= 0: return ""
        f = min(10, round(10 * cur / lim)); return "  " + "▰" * f + "▱" * (10 - f)
    except Exception: return ""

def _logic_upload_hub(message):
    """📤 Upload File -> choose: 🐙 Github Host | ⚙️ Host Py/Js/Zip"""
    user_id = message.from_user.id
    if user_id in fbk_waiting:          # restoring a single file -> straight to the upload logic
        _logic_upload_file(message); return
    if is_user_banned(user_id):
        bot.reply_to(message, "\n".join(["🚫 <b>ACCESS BLOCKED</b>", UI_LINE,
            "<blockquote>You are banned from using this bot.</blockquote>"]), parse_mode='HTML'); return
    cur = get_user_file_count(user_id); lim_raw = get_user_file_limit(user_id); lim = fmt_file_limit(lim_raw)
    free = "∞" if lim_raw == float('inf') else max(0, int(lim_raw) - cur)
    text = "\n".join([
        "📤 <b>UPLOAD FILE</b>", UI_LINE,
        "<i>Host your bot in seconds — pick a method.</i>", "",
        "<blockquote expandable>"
        "🐙 <b>Github Host</b>\n   └ send a public repo link\n"
        "⚙️ <b>Host Py/Js/Zip</b>\n   └ send a <code>.py</code>, <code>.js</code> or <code>.zip</code> file"
        "</blockquote>", "",
        f"📁 <b>Your slots</b> › {cur} / {lim}{_slot_bar(cur, lim_raw)}",
        f"🆓 <b>Free slots</b> › {free}",
        "🛡️ <b>Security</b> › every upload is scanned",
        UI_LINE,
        "👇 <i>Choose how you want to host:</i>"])
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('🐙 Github Host', 'success', callback_data='up_gh'),
           ColorButton('⚙️ Host Py/Js/Zip', 'primary', callback_data='up_py'))
    mk.row(ColorButton('📂 My Files', 'primary', callback_data='check_files'))
    bot.reply_to(message, text, reply_markup=mk, parse_mode='HTML')

def upload_hub_callback(call):
    bot.answer_callback_query(call.id)
    call.message.from_user = call.from_user      # logic functions read the user from message.from_user
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    except Exception: pass
    if call.data == 'up_gh': _logic_github_host(call.message)
    else: _logic_upload_file(call.message)

def _logic_upload_file(message):
    user_id = message.from_user.id
    
    # User is restoring a single file -> this upload replaces that file, not a new script
    if user_id in fbk_waiting:
        fbk_process_restore(message)
        return

    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, "\\n".join(["🚫 <b>ACCESS BLOCKED</b>", UI_LINE, "<blockquote>You are banned from using this bot.</blockquote>"]), parse_mode='HTML')
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "\\n".join(["🔒 <b>UPLOADS PAUSED</b>", UI_LINE, "<blockquote>The bot is locked by the admin.\\nPlease try again later.</blockquote>"]), parse_mode='HTML')
        return

    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = fmt_file_limit(file_limit)
        _mk = types.InlineKeyboardMarkup(row_width=2)
        _mk.row(ColorButton('📂 My Files', 'primary', callback_data='check_files'),
                ColorButton('💎 Upgrade Plan', 'success', callback_data='plans_open'))
        bot.reply_to(message, "\n".join([
            "⚠️ <b>SLOTS FULL</b>", UI_LINE,
            f"📁 <b>Your slots</b> › {current_files} / {limit_str}  ▰▰▰▰▰▰▰▰▰▰",
            "<blockquote>Delete a file or upgrade your plan to host more.</blockquote>"]),
            reply_markup=_mk, parse_mode='HTML')
        return
    _lim = fmt_file_limit(file_limit)
    bot.reply_to(message, "\n".join([
        "⚙️ <b>HOST PY / JS / ZIP</b>", UI_LINE,
        "<blockquote expandable>🐍 <code>.py</code> — Python script\n🟨 <code>.js</code> — JavaScript / Node\n🗜️ <code>.zip</code> — project with many files</blockquote>", "",
        "📏 <b>Max size</b> › 20 MB",
        f"📁 <b>Your slots</b> › {current_files} / {_lim}{_slot_bar(current_files, file_limit)}",
        "🛡️ <b>Security</b> › every upload is scanned",
        UI_LINE,
        "📎 <i>Send your file now.</i>"]), parse_mode='HTML')

FILES_PER_PAGE = 8

def _build_files_card(user_id, page=0, with_back=False):
    """Returns (html_text, markup) for the Check Files screen."""
    files = sorted(user_files.get(user_id, []))
    cur = len(files); lim = get_user_file_limit(user_id)
    states = {fn: is_bot_running(user_id, fn) for fn, _t in files}
    run = sum(1 for v in states.values() if v); stop = cur - run
    free = "∞" if lim == float('inf') else max(0, int(lim) - cur)
    mk = types.InlineKeyboardMarkup(row_width=2)
    if not files:
        text = "\n".join(["📂 <b>MY FILES</b>", UI_LINE,
                          f"📁 <b>Slots</b> › 0 / {fmt_file_limit(lim)}{_slot_bar(0, lim)}",
                          f"🆓 <b>Free slots</b> › {free}", UI_LINE,
                          "<blockquote>📭 No files yet.\nHost a script, a zip or a GitHub repo to get started.</blockquote>",
                          "", "👇 <i>Tap Upload File below</i>"])
        mk.row(ColorButton('📤 Upload File', 'success', callback_data='upload'))
        if with_back: mk.row(ColorButton('🔙 Back to Main', 'primary', callback_data='back_to_main'))
        return text, mk
    pages = max(1, (cur + FILES_PER_PAGE - 1) // FILES_PER_PAGE)
    page = max(0, min(page, pages - 1))
    chunk = files[page * FILES_PER_PAGE:(page + 1) * FILES_PER_PAGE]
    rows = []
    for fn, ft in chunk:
        icon = {'py': '🐍', 'js': '🟨'}.get(str(ft).lower(), '📄')
        rows.append(f"{'🟢' if states[fn] else '🔴'} {icon} <code>{_html.escape(fn)}</code>  <i>{'running' if states[fn] else 'stopped'}</i>")
    text = "\n".join(["📂 <b>MY FILES</b>", UI_LINE,
                      f"📁 <b>Slots</b> › {cur} / {fmt_file_limit(lim)}{_slot_bar(cur, lim)}",
                      f"🟢 <b>{run}</b> running   🔴 <b>{stop}</b> stopped"
                      + (f"   📄 Page {page + 1}/{pages}" if pages > 1 else ""),
                      "", "<blockquote expandable>" + "\n".join(rows) + "</blockquote>",
                      UI_LINE, "👇 <i>Tap a file to manage it</i>"])
    for fn, ft in chunk:
        icon = {'py': '🐍', 'js': '🟨'}.get(str(ft).lower(), '📄')
        on = states[fn]
        label = f"{'' if on else ''} {icon} {fn}"
        if len(label) > 52: label = label[:49] + "…"
        mk.row(ColorButton(label, 'success' if on else 'danger', callback_data=f'file_{user_id}_{fn}'))
    if pages > 1:
        nav = []
        if page > 0: nav.append(ColorButton('◀️ Prev', 'primary', callback_data=f'cf_p_{page - 1}'))
        if page < pages - 1: nav.append(ColorButton('Next ▶️', 'primary', callback_data=f'cf_p_{page + 1}'))
        mk.row(*nav)
    mk.row(ColorButton('📤 Upload File', 'success', callback_data='upload'),
           ColorButton('🔄 Refresh', 'primary', callback_data=f'cf_p_{page}'))
    if with_back: mk.row(ColorButton('🔙 Back to Main', 'primary', callback_data='back_to_main'))
    return text, mk

def _logic_check_files(message):
    user_id = message.from_user.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, _gh_card("🚫 <b>ACCESS BLOCKED</b>", quote="You are banned from using this bot."), parse_mode='HTML')
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    text, mk = _build_files_card(user_id)
    bot.reply_to(message, text, reply_markup=mk, parse_mode='HTML')


# ---------- 🐙 GITHUB HOST ----------
GH_URL_RE = re.compile(r'^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/tree/([A-Za-z0-9_./-]+))?/?$')

def _gh_fetch_zip(owner, repo, branch=None):
    """Download a public repo as a zip (no git needed). Returns (bytes, branch) or raises."""
    limit = SECURITY_CONFIG['max_file_size']
    last_err = None
    for br in ([branch] if branch else ['main', 'master']):
        url = f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{br}"
        try:
            r = requests.get(url, stream=True, timeout=60)
            if r.status_code == 404:
                last_err = "Repository or branch not found (is it public?)"; continue
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_content(65536):
                buf.extend(chunk)
                if len(buf) > limit:
                    raise ValueError(f"Repository is larger than {limit // 1024 // 1024} MB")
            return bytes(buf), br
        except ValueError:
            raise
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(last_err or "Download failed")

def _gh_flatten_zip(raw):
    """GitHub wraps everything in 'repo-branch/'. Strip that root so process_zip_file sees the files."""
    import io
    src = zipfile.ZipFile(io.BytesIO(raw))
    names = [n for n in src.namelist() if n and not n.startswith('__MACOSX')]
    roots = {n.split('/', 1)[0] for n in names}
    prefix = (roots.pop() + '/') if len(roots) == 1 else ''
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            name = info.filename
            if prefix and name.startswith(prefix): name = name[len(prefix):]
            if not name or name.endswith('/') or name.startswith('.git/') or '/.git/' in name: continue
            dst.writestr(name, src.read(info))
    return out.getvalue()

def _gh_card(title, *body, quote=None, foot=None):
    """HTML card in the same layout as the other screens."""
    out = [title, UI_LINE]
    if quote: out.append(f"<blockquote>{quote}</blockquote>")
    out.extend(body)
    if foot: out += [UI_LINE, foot]
    return "\n".join(out)

def _logic_github_host(message):
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, _gh_card("🚫 <b>ACCESS BLOCKED</b>", quote="You are banned from using this bot."), parse_mode='HTML'); return
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        txt, mk = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, txt, reply_markup=mk, parse_mode='Markdown'); return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, _gh_card("🔒 <b>UPLOADS PAUSED</b>", quote="The bot is locked by the admin.\nPlease try again later."), parse_mode='HTML'); return
    file_limit = get_user_file_limit(user_id); current = get_user_file_count(user_id)
    if current >= file_limit:
        _mk = types.InlineKeyboardMarkup(row_width=2)
        _mk.row(ColorButton('📂 My Files', 'primary', callback_data='check_files'),
                ColorButton('💎 Upgrade Plan', 'success', callback_data='plans_open'))
        bot.reply_to(message, _gh_card("⚠️ <b>SLOTS FULL</b>",
            f"📁 <b>Your slots</b> › {current} / {fmt_file_limit(file_limit)}  ▰▰▰▰▰▰▰▰▰▰",
            quote="Delete a file or upgrade your plan to host more."), reply_markup=_mk, parse_mode='HTML'); return
    msg = bot.reply_to(message, "\n".join([
        "🐙 <b>GITHUB HOST</b>", UI_LINE,
        "<i>Deploy a public repo straight from its link.</i>", "",
        "<blockquote expandable>🔗 Send a public repo link\n🌿 Optional branch: <code>/tree/dev</code>\n🐍 Auto-installs <code>requirements.txt</code>\n🚀 Auto-starts <code>main.py</code> / <code>bot.py</code> / <code>index.js</code></blockquote>", "",
        "📌 <b>Example</b>", "<code>https://github.com/user/repo</code>",
        f"📁 <b>Your slots</b> › {current} / {fmt_file_limit(file_limit)}{_slot_bar(current, file_limit)}",
        "🛡️ <b>Security</b> › every repo is scanned",
        UI_LINE,
        "🔗 <i>Send the link now</i> · <code>/cancel</code> to stop"]), parse_mode='HTML')
    bot.register_next_step_handler(msg, _gh_process_url)

def _gh_process_url(message):
    user_id = message.from_user.id
    text = (message.text or '').strip()
    if text.lower() in ('/cancel', 'cancel'):
        bot.reply_to(message, _gh_card("❎ <b>CANCELLED</b>", quote="Nothing was uploaded."),
                     reply_markup=create_reply_keyboard(user_id), parse_mode='HTML'); return
    m = GH_URL_RE.match(text)
    if not m:
        msg = bot.reply_to(message, _gh_card("❌ <b>INVALID LINK</b>",
            "📌 <b>Use</b>", "<code>https://github.com/user/repo</code>",
            quote="That isn't a valid public GitHub repo link.", foot="🔁 <i>Send a valid link, or</i> <code>/cancel</code>"), parse_mode='HTML')
        bot.register_next_step_handler(msg, _gh_process_url); return
    owner, repo, branch = m.group(1), m.group(2), m.group(3)
    if branch and '..' in branch:
        bot.reply_to(message, _gh_card("❌ <b>INVALID BRANCH</b>", quote="That branch name isn't allowed.\nTry another link."), parse_mode='HTML'); return
    _repo = f"{_html.escape(owner)}/{_html.escape(repo)}"
    wait = bot.reply_to(message, _gh_card("⏳ <b>CLONING</b>",
        f"🐙 <b>Repo</b> › <code>{_repo}</code>" + (f"\n🌿 <b>Branch</b> › <code>{_html.escape(branch)}</code>" if branch else ""),
        "▱▱▱▱▱▱▱▱▱▱ <i>Downloading…</i>"), parse_mode='HTML')
    try:
        raw, used_branch = _gh_fetch_zip(owner, repo, branch)
        flat = _gh_flatten_zip(raw)
        try:
            bot.forward_message(OWNER_ID, message.chat.id, message.message_id)
            bot.send_message(OWNER_ID, f"🐙 GitHub host request\n👤 `{user_id}`\n🔗 {owner}/{repo} ({used_branch})", parse_mode='Markdown')
        except Exception as e: logger.error(f"Failed to notify owner about GitHub host: {e}")
        bot.edit_message_text(_gh_card("✅ <b>DOWNLOADED</b>",
            f"🐙 <b>Repo</b> › <code>{_repo}</code>",
            f"🌿 <b>Branch</b> › <code>{_html.escape(used_branch)}</code>",
            f"📦 <b>Size</b> › {_human_size(len(flat))}",
            "▰▰▰▰▰▰▰▰▰▰ <i>Scanning &amp; starting…</i>"),
            message.chat.id, wait.message_id, parse_mode='HTML')
        # Same security scan + admin-approval flow as a normal .zip upload
        handle_zip_file(flat, f"{repo}.zip", message)
    except Exception as e:
        logger.error(f"GitHub host error for {user_id}: {e}", exc_info=True)
        _fail = _gh_card("❌ <b>GITHUB HOST FAILED</b>", f"🐙 <b>Repo</b> › <code>{_repo}</code>",
                         quote=_html.escape(str(e))[:300], foot="🔁 <i>Check the link / repo is public, then try again.</i>")
        try: bot.edit_message_text(_fail, message.chat.id, wait.message_id, parse_mode='HTML')
        except Exception: bot.reply_to(message, _fail, parse_mode='HTML')

BOT_START_TIME = time.time()

def _fmt_uptime(sec):
    sec = int(sec); d, r = divmod(sec, 86400); h, r = divmod(r, 3600); m, sc = divmod(r, 60)
    return (f"{d}d " if d else "") + (f"{h}h " if (d or h) else "") + f"{m}m {sc}s"

def _build_speed_card(user_id):
    """Measures a real Telegram API round-trip and returns (html_text, markup)."""
    t0 = time.time()
    try: bot.get_me()
    except Exception: pass
    ms = round((time.time() - t0) * 1000, 1)
    if ms < 150:    grade, icon = "Excellent", "🟢"
    elif ms < 400:  grade, icon = "Good", "🟡"
    elif ms < 1000: grade, icon = "Slow", "🟠"
    else:           grade, icon = "Very slow", "🔴"
    filled = max(1, min(10, 10 - int(min(ms, 999999) // 100)))
    bar = "▰" * filled + "▱" * (10 - filled)
    try: cpu = psutil.cpu_percent(interval=0.2); ram = psutil.virtual_memory().percent
    except Exception: cpu = ram = 0
    running = 0
    for _k in list(bot_scripts.keys()):          # one odd key must never break the whole card
        try:
            _o, _f = str(_k).split('_', 1)
            if is_bot_running(int(_o), _f): running += 1
        except Exception: continue
    if user_id == OWNER_ID: level = "👑 Owner"
    elif user_id in admin_ids: level = "🛡️ Admin"
    elif is_member(user_id): level = "⭐ Premium"
    else: level = "🆓 Free User"
    # Same card layout as the other screens: short lines between UI_LINE dividers (fixed width).
    text = "\n".join([
        "⚡ <b>BOT SPEED</b>", UI_LINE,
        f"{icon} <b>Ping</b> › <code>{ms} ms</code>  <i>{grade}</i>",
        bar, UI_LINE,
        f"⏱️ <b>Uptime</b> › {_fmt_uptime(time.time() - BOT_START_TIME)}",
        f"🧠 <b>CPU</b> › {cpu}%   💾 <b>RAM</b> › {ram}%",
        f"🚀 <b>Scripts running</b> › {running}",
        f"🚦 <b>Status</b> › {'🔓 Unlocked' if not bot_locked else '🔒 Locked'}",
        f"👤 <b>Your level</b> › {level}", UI_LINE,
        "👇 <i>Tap to test again</i>"])
    mk = types.InlineKeyboardMarkup()
    mk.row(ColorButton('🔄 Test Again', 'success', callback_data='speed'))
    return text, mk

def _speed_plain(text):
    return re.sub(r'<[^>]+>', '', _html.unescape(text))

def _speed_edit(text, mk, chat_id, msg_id):
    """Edit with HTML; if Telegram rejects the markup, retry as plain text so the card still shows."""
    try:
        bot.edit_message_text(text, chat_id, msg_id, reply_markup=mk, parse_mode='HTML')
    except Exception as e:
        if "message is not modified" in str(e): return
        logger.error(f"Speed card HTML edit failed ({type(e).__name__}): {e}")
        bot.edit_message_text(_speed_plain(text), chat_id, msg_id, reply_markup=mk)

def _logic_bot_speed(message):
    user_id = message.from_user.id
    chat_id = message.chat.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    wait_msg = bot.reply_to(message, "⚡ <b>Testing speed…</b>\n▱▱▱▱▱▱▱▱▱▱", parse_mode='HTML')
    try:
        text, mk = _build_speed_card(user_id)
        _speed_edit(text, mk, chat_id, wait_msg.message_id)
    except Exception as e:
        logger.error(f"Error during speed test (cmd): {type(e).__name__}: {e}", exc_info=True)
        try:   # last resort: ping-only card instead of a bare error
            _t0 = time.time(); bot.get_me(); _ms = round((time.time() - _t0) * 1000, 1)
            _mk = types.InlineKeyboardMarkup().row(ColorButton('🔄 Test Again', 'success', callback_data='speed'))
            bot.edit_message_text(f"⚡ BOT SPEED\n{UI_LINE}\n🟢 Ping › {_ms} ms\n⏱️ Uptime › {_fmt_uptime(time.time() - BOT_START_TIME)}",
                                  chat_id, wait_msg.message_id, reply_markup=_mk)
        except Exception:
            bot.edit_message_text("❌ Error during speed test.", chat_id, wait_msg.message_id)

def _logic_contact_owner(message):
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, _gh_card("🚫 <b>ACCESS BLOCKED</b>", quote="You are banned from using this bot."), parse_mode='HTML'); return
    owner = owner_url(f"Hi! I need help. My ID: {uid}")
    support, updates = get_link('support'), get_link('updates')
    shown = _html.escape(re.sub(r'^https?://', '', owner_url() or ''))
    lines = ["📞 <b>CONTACT OWNER</b>", UI_LINE,
             "<i>Questions, payments or plan problems? We're one tap away.</i>", "",
             "<blockquote expandable>💬 <b>Orders &amp; payments</b> · deposits, TrxID, refunds\n"
             "🛠️ <b>Plan or account issues</b> · limits, expiry, bans\n"
             "🤝 <b>Business enquiries</b> · partnerships, resellers</blockquote>", "",
             f"👤 <b>Owner</b> › {_html.escape(YOUR_USERNAME)}",
             f"🔗 <b>Link</b> › {shown}"]
    if support: lines.append(f"🆘 <b>Support</b> › {_html.escape(re.sub(r'^https?://', '', support))}")
    lines += [f"🆔 <b>Your ID</b> › <code>{uid}</code>  <i>(auto-added to your message)</i>",
              UI_LINE, "👇 <i>Tap a button below to start a chat. Replies usually come quickly.</i>"]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(ColorButton('📞 Message Owner', 'primary', url=owner))
    _row = []
    if support: _row.append(ColorButton('🆘 Get Support', 'success', url=support))
    if updates: _row.append(ColorButton('📢 Updates', 'success', url=updates))
    if _row: markup.row(*_row)
    bot.reply_to(message, "\n".join(lines), reply_markup=markup, parse_mode='HTML', disable_web_page_preview=True)

def _logic_manual_install(message):
    """Handle manual installation request from user"""
    manual_install_module_init(message)

def _logic_help(message):
    help_text = """
🤖 **CYBER HOSTING Bot Help Guide**

**📌 Basic Commands:**
• /start - Start the bot
• /help - Show this help message
• /status - Show bot statistics
• /myid - Show your Telegram ID
• /mylimit - Show your file slots
• /myfiles - List your files
• /running - Your running scripts
• /logs <file> - Last log lines
• /stopall - Stop all your scripts
• /uptime - Bot uptime
• /ban, /unban, /userinfo - Admin only

**📁 File Management:**
• Upload `.py` or `.js` files directly
• Upload `.zip` archives with multiple files
• Auto-installs dependencies from `requirements.txt` or `package.json`

**📦 Module Installation:**
• Auto-install missing Python/Node modules
• Admin can install modules for users

**👑 Admin Features:**
• User management (ban/unban)
• Set custom file limits
• Manage mandatory channels
• Broadcast messages
• Run all user scripts

**⚙️ Tips:**
1. Make sure your scripts don't contain dangerous commands
2. Join all required channels
3. Contact owner for subscription upgrades

"""
    _sl, _ul = get_link('support'), get_link('updates')
    if _sl: help_text += f"**Support:** {_sl}\n"
    if _ul: help_text += f"**Updates:** {_ul}\n"
    bot.reply_to(message, help_text, parse_mode='Markdown', disable_web_page_preview=True)

# --- Admin Logic Functions ---
def _logic_subscriptions_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "💳 Subscription Management\nUse inline buttons from /start or admin command menu.", reply_markup=create_subscription_menu())

def _build_stats_card(user_id):
    """Returns (html_text, markup) for the Statistics screen."""
    total_users = len(active_users)
    total_files = sum(len(f) for f in user_files.values())
    running = mine = 0
    for key, info in list(bot_scripts.items()):
        try:
            owner, _ = key.split('_', 1)
            if is_bot_running(int(owner), info['file_name']):
                running += 1
                if int(owner) == user_id: mine += 1
        except Exception: continue
    now = datetime.now()
    premium = sum(1 for v in user_subscriptions.values() if v.get('expiry') and v['expiry'] > now)
    pct = int(round(100 * running / total_files)) if total_files else 0
    bar = "▰" * round(pct / 10) + "▱" * (10 - round(pct / 10))
    my_files = get_user_file_count(user_id); my_lim = fmt_file_limit(get_user_file_limit(user_id))
    lines = [
        "📊 <b>STATISTICS</b>", UI_LINE,
        "<i>Live numbers for the whole bot.</i>", "",
        "👥 <b>COMMUNITY</b>",
        "<blockquote>"
        f"👤 <b>Users</b> › {total_users}\n"
        f"⭐ <b>Premium</b> › {premium}" + (f"  <i>({round(100 * premium / total_users)}%)</i>" if total_users else "") + "\n"
        f"🚫 <b>Banned</b> › {len(banned_users)}</blockquote>",
        "🚀 <b>HOSTING</b>",
        "<blockquote>"
        f"📂 <b>Files hosted</b> › {total_files}\n"
        f"🟢 <b>Running now</b> › {running}\n"
        f"<code>{bar}</code> {pct}% online</blockquote>",
        "🙋 <b>YOU</b>",
        "<blockquote>"
        f"🤖 <b>Your running bots</b> › {mine}\n"
        f"📁 <b>Your files</b> › {my_files} / {my_lim}</blockquote>"]
    if user_id in admin_ids:
        try:
            _ord, _rev = _db('SELECT COUNT(*), COALESCE(SUM(price),0) FROM orders', fetch='one')
            _pd = _db("SELECT COUNT(*) FROM deposits WHERE status='pending'", fetch='one')[0]
        except Exception: _ord = _rev = _pd = 0
        lines += [
            "🛡️ <b>ADMIN</b>",
            "<blockquote>"
            f"🛒 <b>Orders</b> › {_ord}   💵 <b>Revenue</b> › {_html.escape(money(_rev))}\n"
            f"⏳ <b>Pending deposits</b> › {_pd}\n"
            f"🔒 <b>Bot</b> › {'🔴 Locked' if bot_locked else '🟢 Unlocked'}\n"
            f"📢 <b>Mandatory channels</b> › {len(mandatory_channels)}\n"
            f"⚙️ <b>Custom limits</b> › {len(user_limits)}</blockquote>"]
    lines += [UI_LINE, f"🕒 <i>Updated {now.strftime('%H:%M:%S')}</i>"]
    mk = types.InlineKeyboardMarkup()
    mk.row(ColorButton('🔄 Refresh', 'success', callback_data='stats_r'))
    return "\n".join(lines), mk

def _logic_statistics(message):
    user_id = message.from_user.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, _gh_card("🚫 <b>ACCESS BLOCKED</b>", quote="You are banned from using this bot."), parse_mode='HTML')
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    text, mk = _build_stats_card(user_id)
    bot.reply_to(message, text, reply_markup=mk, parse_mode='HTML')

def _logic_broadcast_init(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    _bc_start(message.chat.id, message.from_user.id)

def _logic_toggle_lock_bot(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    global bot_locked
    bot_locked = not bot_locked
    status = "locked" if bot_locked else "unlocked"
    logger.warning(f"Bot {status} by Admin {message.from_user.id} via command/button.")
    bot.reply_to(message, f"🔒 Bot has been {status}.")

def _logic_admin_panel(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, ui_card("Admin Panel", ["Manage users, plans, channels and scripts."]),
                 reply_markup=create_admin_panel(), parse_mode='Markdown')

def _logic_user_management(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    _um_show_search(message.chat.id)

def _logic_admin_settings(message):
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "⚙️ Admin Settings\nSystem information and management.", 
                 reply_markup=create_admin_settings_menu())

def _logic_run_all_scripts(message_or_call):
    if isinstance(message_or_call, telebot.types.Message):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.chat.id
        reply_func = lambda text, **kwargs: bot.reply_to(message_or_call, text, **kwargs)
        admin_message_obj_for_script_runner = message_or_call
    elif isinstance(message_or_call, telebot.types.CallbackQuery):
        admin_user_id = message_or_call.from_user.id
        admin_chat_id = message_or_call.message.chat.id
        bot.answer_callback_query(message_or_call.id)
        reply_func = lambda text, **kwargs: bot.send_message(admin_chat_id, text, **kwargs)
        admin_message_obj_for_script_runner = message_or_call.message 
    else:
        logger.error("Invalid argument for _logic_run_all_scripts")
        return

    if admin_user_id not in admin_ids:
        reply_func("⚠️ Admin permissions required.")
        return

    reply_func("⏳ Starting process to run all user scripts. This may take a while...")
    logger.info(f"Admin {admin_user_id} initiated 'run all scripts' from chat {admin_chat_id}.")

    started_count = 0; attempted_users = 0; skipped_files = 0; error_files_details = []

    # Use a copy of user_files keys and values to avoid modification issues during iteration
    all_user_files_snapshot = dict(user_files)

    for target_user_id, files_for_user in all_user_files_snapshot.items():
        if not files_for_user: continue
        attempted_users += 1
        logger.info(f"Processing scripts for user {target_user_id}...")
        user_folder = get_user_folder(target_user_id)

        for file_name, file_type in files_for_user:
            # script_owner_id for key context is target_user_id
            if not is_bot_running(target_user_id, file_name):
                file_path = os.path.join(user_folder, file_name)
                if os.path.exists(file_path):
                    logger.info(f"Admin {admin_user_id} attempting to start '{file_name}' ({file_type}) for user {target_user_id}.")
                    try:
                        if file_type == 'py':
                            threading.Thread(target=run_script, args=(file_path, target_user_id, user_folder, file_name, admin_message_obj_for_script_runner)).start()
                            started_count += 1
                        elif file_type == 'js':
                            threading.Thread(target=run_js_script, args=(file_path, target_user_id, user_folder, file_name, admin_message_obj_for_script_runner)).start()
                            started_count += 1
                        else:
                            logger.warning(f"Unknown file type '{file_type}' for {file_name} (user {target_user_id}). Skipping.")
                            error_files_details.append(f"`{file_name}` (User {target_user_id}) - Unknown type")
                            skipped_files += 1
                        time.sleep(0.7) # Increased delay slightly
                    except Exception as e:
                        logger.error(f"Error queueing start for '{file_name}' (user {target_user_id}): {e}")
                        error_files_details.append(f"`{file_name}` (User {target_user_id}) - Start error")
                        skipped_files += 1
                else:
                    logger.warning(f"File '{file_name}' for user {target_user_id} not found at '{file_path}'. Skipping.")
                    error_files_details.append(f"`{file_name}` (User {target_user_id}) - File not found")
                    skipped_files += 1
            # else: logger.info(f"Script '{file_name}' for user {target_user_id} already running.")

    summary_msg = (f"✅ All Users' Scripts - Processing Complete:\n\n"
                   f"▶️ Attempted to start: {started_count} scripts.\n"
                   f"👥 Users processed: {attempted_users}.\n")
    if skipped_files > 0:
        summary_msg += f"⚠️ Skipped/Error files: {skipped_files}\n"
        if error_files_details:
             summary_msg += "Details (first 5):\n" + "\n".join([f"  - {err}" for err in error_files_details[:5]])
             if len(error_files_details) > 5: summary_msg += "\n  ... and more (check logs)."

    reply_func(summary_msg, parse_mode='Markdown')
    logger.info(f"Run all scripts finished. Admin: {admin_user_id}. Started: {started_count}. Skipped/Errors: {skipped_files}")

# --- New Admin Functions for Channel Management ---
def _logic_manage_mandatory_channels(message):
    """Manage mandatory channels - for admin only"""
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    bot.reply_to(message, "📢 Manage Mandatory Channels\nUse the buttons below:", reply_markup=create_mandatory_channels_menu())

def _logic_admin_install(message):
    """Admin manual installation for users"""
    if message.from_user.id not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required.")
        return
    msg = bot.reply_to(message, "🛠️ Admin Module Installation\nSend user ID and module name (e.g., `12345678 requests`)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_admin_install)

def process_admin_install(message):
    """Process admin installation request"""
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized.")
        return
        
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Installation cancelled.")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Format: `user_id module_name`\nExample: `12345678 requests`")
            return
            
        user_id = int(parts[0])
        module_name = ' '.join(parts[1:])
        
        # Check if it's a Node.js module
        if module_name.lower().startswith('npm:'):
            module_name = module_name[4:].strip()
            user_folder = get_user_folder(user_id)
            success, log = attempt_install_npm(module_name, user_folder, message, manual_request=True)
        else:
            # Python module
            success, log = attempt_install_pip(module_name, message, manual_request=True)
        
        if success:
            logger.info(f"Admin {admin_id} installed module {module_name} for user {user_id}")
            # Notify user
            try:
                bot.send_message(user_id, f"📦 Admin installed module `{module_name}` for you.")
            except Exception as e:
                logger.error(f"Failed to notify user {user_id}: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error in admin install: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def _build_plans_view(uid):
    status, expiry_info = get_user_status(uid)
    limit = get_user_file_limit(uid)
    limit_str = str(limit) if limit != float('inf') else "∞"
    plans = get_plans_db()
    lines = [
        f"🔰 Your Plan: {status}{expiry_info}",
        f"📁 Your Slots: *{get_user_file_count(uid)} / {limit_str}*",
        "",
        f"👤 *Free* — {free_limit()} files (+{ref_bonus()} per referral)",
        "♾️ *Unlimited* — ∞ files • top-tier plan",
    ]
    if plans:
        lines += ["", "💎 *All Plans*"]
        for p in plans:
            lines.append(f"• *{_md(p['name'])}* — {fmt_file_limit(p['file_limit'])} files • {p['days']} days • {_md(p['price'])}")
        lines += ["", "👇 Select a plan to see details & buy."]
    else:
        lines += ["", "No paid plans available yet. Contact the owner."]
    m = types.InlineKeyboardMarkup(row_width=1)
    m.row(ColorButton('♾️ Unlimited Plan — ∞ files', 'success', callback_data='plan_unl_view'))
    for i, p in enumerate(plans):
        label = f"💎 {_pname(p['name'])} — {fmt_file_limit(p['file_limit'])} files • {p['days']}d • {p['price']}"
        m.row(ColorButton(label[:60], ('primary', 'danger', 'success')[i % 3], callback_data=f"plan_view_{p['id']}"))
    return ui_card("Upgrade Plan", lines), m

def _logic_upgrade_plan(message):
    text, m = _build_plans_view(message.from_user.id)
    bot.reply_to(message, text, reply_markup=m, parse_mode='Markdown')

def plan_user_list_callback(call):
    bot.answer_callback_query(call.id)
    text, m = _build_plans_view(call.from_user.id)
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): logger.error(f"Plan list edit error: {e}")

def plan_view_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid)
    if not p:
        bot.answer_callback_query(call.id, "❌ This plan is no longer available.", show_alert=True); return
    bot.answer_callback_query(call.id)
    from urllib.parse import quote
    text = ui_card(f"💎 {_md(_pname(p['name']))}", [
        f"📁 Files: *{fmt_file_limit(p['file_limit'])}*",
        f"⏳ Duration: *{p['days']} days*",
        f"💰 Price: *{_md(p['price'])}*",
        "", "Tap *Buy Now* and send the message to the owner to activate this plan.",
    ])
    msg = f"Hi, I want to buy the {p['name']} plan ({p['file_limit']} files / {p['days']} days / {p['price']}). My ID: {call.from_user.id}"
    m = types.InlineKeyboardMarkup(row_width=1)
    m.row(ColorButton('🛒 Buy Now', 'success', url=owner_url(msg)))
    m.row(ColorButton('🔙 All Plans', 'primary', callback_data='plan_user_list'))
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): logger.error(f"Plan view edit error: {e}")

def plan_view_unl_callback(call):
    """User view of the built-in ♾️ Unlimited Plan (from 💎 Upgrade Plan)."""
    bot.answer_callback_query(call.id)
    from urllib.parse import quote
    text = ui_card("♾️ Unlimited Plan", [
        "📁 Files: *∞ (unlimited)*",
        "⏳ Duration: *set by owner* (optionally never-expiring)",
        "💰 Price: *Contact owner*",
        "", "The top-tier plan — no file-slot caps at all.",
        "Tap *Buy Now* and send the message to the owner to get it activated.",
    ])
    msg = f"Hi, I want the ♾️ UNLIMITED plan (∞ files). My ID: {call.from_user.id}"
    m = types.InlineKeyboardMarkup(row_width=1)
    m.row(ColorButton('🛒 Buy Now', 'success', url=owner_url(msg)))
    m.row(ColorButton('🔙 All Plans', 'primary', callback_data='plan_user_list'))
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): logger.error(f"Unlimited plan view edit error: {e}")

# --- Admin: create / manage plans (unlimited) ---
# ---- Add / Edit plan: interactive form ----
plan_drafts = {}   # admin_id -> draft dict

def _new_plan_draft(call, p=None):
    d = {'edit_id': None, 'name': None, 'price': None, 'days': None, 'limit': None,
         'discount': 0, 'desc': '', 'active': True,
         'chat': call.message.chat.id, 'msg': call.message.message_id}
    if p:
        amt = plan_amount(p)
        d.update(edit_id=p['id'], name=p['name'], price=amt, days=p['days'], limit=p['file_limit'],
                 discount=p.get('discount') or 0, desc=p.get('description') or '', active=p.get('active', True))
    return d

def _build_plan_form(d):
    nv = lambda v: f"*{v}*" if v not in (None, '') else "_not set_"
    title = f"Edit Membership Plan #{d['edit_id']}" if d['edit_id'] else "Add Membership Plan"
    desc = _md(d['desc'][:80] + ('…' if len(d['desc']) > 80 else '')) if d['desc'] else ''
    lines = [f"💎 *{title}*", UI_LINE,
             f"🏷️ Name: {nv(_md(d['name']) if d['name'] else None)}",
             f"💰 Price: {nv(money(d['price']) if d['price'] is not None else None)}",
             f"⏳ Duration: {nv(str(d['days']) + ' days' if d['days'] else None)}",
             f"🤖 Bot Limit: {nv(fmt_file_limit(d['limit']) if d['limit'] is not None else None)}",
             f"🎁 Member Discount: {('*' + str(d['discount']) + '% off*') if d['discount'] else '_No discount_'}",
             f"📝 Description: {nv(desc)}",
             f"👁️ Status: {'🟢 Visible (can be bought)' if d['active'] else '🔴 Hidden (can’t be bought)'}",
             UI_LINE,
             f"📊 Required fields: *{sum(1 for k in ('name', 'price', 'days', 'limit') if d[k] not in (None, ''))}/4* filled",
             f"Tap a field to fill it, then press *{'Save Changes' if d['edit_id'] else 'Create Plan'}*."]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🏷️ Name', 'primary', callback_data='pf_name'), ColorButton('💰 Price', 'success', callback_data='pf_price'))
    m.row(ColorButton('⏳ Duration', 'success', callback_data='pf_days'), ColorButton('🤖 Bot Limit', 'primary', callback_data='pf_limit'))
    m.row(ColorButton('🎁 Discount', 'primary', callback_data='pf_disc'), ColorButton('📝 Description', 'primary', callback_data='pf_desc'))
    m.row(ColorButton(f"👁️ Visible: {'ON' if d['active'] else 'OFF'}", 'success' if d['active'] else 'danger', callback_data='pf_vis'))
    m.row(ColorButton('💾 Save Changes' if d['edit_id'] else '✅ Create Plan', 'success', callback_data='pf_create'))
    m.row(ColorButton('❌ Cancel', 'danger', callback_data='pf_cancel'))
    return "\n".join(lines), m

def _refresh_plan_form(d):
    text, m = _build_plan_form(d)
    try:
        bot.edit_message_text(text, d['chat'], d['msg'], reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" in str(e): return
        try: d['msg'] = bot.send_message(d['chat'], text, reply_markup=m, parse_mode='Markdown').message_id
        except Exception as e2: logger.error(f"Plan form refresh error: {e2}")

def plan_create_init_callback(call):
    bot.answer_callback_query(call.id)
    d = plan_drafts[call.from_user.id] = _new_plan_draft(call)
    _refresh_plan_form(d)

def plan_edit_init_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid, include_off=True)
    if not p:
        bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    bot.answer_callback_query(call.id)
    d = plan_drafts[call.from_user.id] = _new_plan_draft(call, p)
    _refresh_plan_form(d)

_PF_PROMPTS = {
    'name': "🏷️ Send the *plan name* (max 30 characters).",
    'price': "💰 Send the *price* in BDT — numbers only (e.g. `100`).",
    'days': "⏳ Send the *duration in days* (e.g. `30`).",
    'limit': "🤖 Send the *bot limit* as a number (e.g. `5`) or `unlimited`.",
    'disc': "🎁 Send the *member discount* in % (0–100). `0` = no discount.\\nMembers = users who already have an active plan.",
    'desc': "📝 Send the *description* (max 150 characters), or `-` to clear it.",
}

def plan_form_callback(call):
    uid = call.from_user.id
    field = call.data[3:]
    d = plan_drafts.get(uid)
    if not d:
        bot.answer_callback_query(call.id, "⌛ Session expired. Open the plan form again.", show_alert=True)
        plan_manage_callback(call); return
    d['chat'], d['msg'] = call.message.chat.id, call.message.message_id
    if field == 'cancel':
        plan_drafts.pop(uid, None)
        bot.answer_callback_query(call.id, "❌ Cancelled.")
        plan_manage_callback(call); return
    if field == 'vis':
        d['active'] = not d['active']
        bot.answer_callback_query(call.id, "🟢 Visible" if d['active'] else "🔴 Hidden")
        _refresh_plan_form(d); return
    if field == 'create':
        missing = [n for n, k in (('Name', 'name'), ('Price', 'price'), ('Duration', 'days'), ('Bot Limit', 'limit')) if d[k] in (None, '')]
        if missing:
            bot.answer_callback_query(call.id, "⚠️ Please set: " + ", ".join(missing), show_alert=True); return
        price = str(int(d['price'])) if float(d['price']).is_integer() else str(d['price'])
        if d['edit_id']:
            ok = update_plan_db(d['edit_id'], d['name'], d['limit'], d['days'], price, d['discount'], d['desc'], d['active'])
            msg = "✅ Plan updated!" if ok else "❌ Plan not found."
        else:
            ok = add_plan_db(d['name'], d['limit'], d['days'], price, uid, d['discount'], d['desc'], d['active'])
            msg = "✅ Plan created!" if ok else "❌ Failed to save plan."
        if ok: plan_drafts.pop(uid, None)
        bot.answer_callback_query(call.id, msg, show_alert=not ok)
        if ok: plan_manage_callback(call)
        return
    if field not in _PF_PROMPTS:
        bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id, _PF_PROMPTS[field].replace('\\n', '\n') + "\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_plan_field, field, pm.message_id)

def process_plan_field(message, field, prompt_id):
    uid = message.from_user.id
    if uid not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if _step_abort(message): return
    d = plan_drafts.get(uid)
    if not d: bot.reply_to(message, "⌛ Session expired. Open the plan form again."); return
    text = (message.text or '').strip()
    try:
        if field == 'name':
            if not text or len(text) > 30: raise ValueError("Name must be 1-30 characters.")
            d['name'] = text
        elif field == 'price':
            v = float(text.replace(',', '').replace('৳', '').strip())
            if v <= 0 or v > 10000000: raise ValueError("Price must be a positive number.")
            d['price'] = round(v, 2)
        elif field == 'days':
            v = int(text)
            if v <= 0 or v > 36500: raise ValueError("Duration must be 1-36500 days.")
            d['days'] = v
        elif field == 'limit':
            if text.lower() in ('unlimited', 'unl', 'inf', '∞', '0', '-1'): d['limit'] = UNLIMITED_FLAG
            else:
                v = int(text)
                if v <= 0: raise ValueError("Bot limit must be a positive number or 'unlimited'.")
                d['limit'] = v
        elif field == 'disc':
            v = int(text.replace('%', '').strip())
            if v < 0 or v > 100: raise ValueError("Discount must be between 0 and 100.")
            d['discount'] = v
        elif field == 'desc':
            if text == '-': d['desc'] = ''
            else:
                if not text or len(text) > 150: raise ValueError("Description must be 1-150 characters (or `-` to clear).")
                d['desc'] = text
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {e}\nTry again or /cancel.", parse_mode='Markdown')
        pm = bot.send_message(message.chat.id, _PF_PROMPTS[field].replace('\\n', '\n') + "\n\n/cancel to go back.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_plan_field, field, pm.message_id)
        return
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    _refresh_plan_form(d)

def _active_members():
    now = datetime.now()
    return sorted([(uid, sub) for uid, sub in user_subscriptions.items() if sub.get('expiry') and sub['expiry'] > now],
                  key=lambda x: x[1]['expiry'])

def _short_price(p):
    amt = plan_amount(p)
    if amt is None: return _md(p.get('price') or '-')
    return f"{CURRENCY}{int(amt):,}" if float(amt).is_integer() else f"{CURRENCY}{amt:,.2f}"

def _plan_subscribers(p):
    return sum(1 for _u, s in _active_members() if (s.get('plan_name') or '') == p['name'])

def _build_plan_manage_view():
    plans = get_plans_db(include_off=True)
    on = sum(1 for p in plans if p['active'])
    lines = ["💎 *Membership Plans*", UI_LINE,
             f"👥 Active members: *{len(_active_members())}*",
             f"📦 Total plans: *{len(plans)}*  (🟢 {on} visible • 🔴 {len(plans) - on} hidden)",
             UI_LINE]
    m = types.InlineKeyboardMarkup(row_width=2)
    if plans:
        lines.append("👇 Tap a plan to manage it:")
        for i, p in enumerate(plans):
            st = '🟢' if p['active'] else '🔴'
            label = f"{st} {p['name']} — {_short_price(p)} • {p['days']}d"
            m.row(ColorButton(label[:60], ('primary', 'success', 'danger')[i % 3], callback_data=f"plan_open_{p['id']}"))
    else:
        lines.append("No plans yet. Tap ➕ Add Plan to create one.")
    lines += ["", "ℹ️ Hidden plans can’t be bought. Deleting a plan keeps existing members until their plan expires."]
    m.row(ColorButton('➕ Add Plan', 'success', callback_data='plan_create'),
          ColorButton('👥 Members', 'primary', callback_data='plan_members'))
    m.row(ColorButton('♾️ Assign Unlimited', 'danger', callback_data='plan_unl_assign'))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _build_plan_detail_view(p):
    amt = plan_amount(p)
    price = money(amt) if amt is not None else _md(p['price'])
    disc = f"*{p['discount']}% off*" if p.get('discount') else "_No discount_"
    desc = _md(p['description']) if p.get('description') else "_not set_"
    lines = [f"💎 *Plan #{p['id']}*", UI_LINE,
             f"📦 Name: *{_md(p['name'])}*",
             f"💰 Price: *{price}*",
             f"🎁 Member discount: {disc}",
             f"⏳ Duration: *{p['days']} days*",
             f"🤖 Bot limit: *{fmt_file_limit(p['file_limit'])}*",
             f"👁️ Status: {'🟢 Visible (can be bought)' if p['active'] else '🔴 Hidden (can’t be bought)'}",
             f"👥 Active subscribers: *{_plan_subscribers(p)}*",
             f"📝 Description: {desc}",
             UI_LINE, "👇 Choose what you want to do:"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🙈 Hide' if p['active'] else '👁️ Show', 'danger' if p['active'] else 'success', callback_data=f"plan_tg_{p['id']}"),
          ColorButton('✏️ Edit', 'success', callback_data=f"plan_edit_{p['id']}"))
    m.row(ColorButton('🎯 Assign to User', 'primary', callback_data=f"plan_assign_{p['id']}"),
          ColorButton('🗑️ Delete', 'danger', callback_data=f"plan_delask_{p['id']}"))
    m.row(ColorButton('⬅️ Back to Plans', 'primary', callback_data='plan_manage'))
    return "\n".join(lines), m

def _edit_or_send(call, text, m):
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown')

def plan_open_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid, include_off=True)
    if not p:
        bot.answer_callback_query(call.id, "❌ Plan not found.", show_alert=True)
        plan_manage_callback(call); return
    bot.answer_callback_query(call.id)
    text, m = _build_plan_detail_view(p)
    _edit_or_send(call, text, m)

def plan_delete_ask_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid, include_off=True)
    if not p:
        bot.answer_callback_query(call.id, "❌ Plan not found.", show_alert=True)
        plan_manage_callback(call); return
    bot.answer_callback_query(call.id)
    text = "\n".join([f"🗑️ *Delete Plan #{p['id']}?*", UI_LINE,
                      f"📦 *{_md(p['name'])}* — {_short_price(p)} • {p['days']}d", "",
                      "Existing members keep this plan until it expires.", "This can’t be undone."])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✅ Yes, Delete', 'danger', callback_data=f"plan_del_{p['id']}"),
          ColorButton('❌ No, Keep', 'success', callback_data=f"plan_open_{p['id']}"))
    _edit_or_send(call, text, m)

MEM_PAGE = 6

def _all_members_sorted():
    """Every user that has/had a plan: active first (soonest expiry), then paused, then expired."""
    now = datetime.now()
    def key(item):
        _u, s = item
        if s.get('paused_left') is not None: return (1, s['expiry'])
        if s['expiry'] > now: return (0, s['expiry'])
        return (2, now - s['expiry'])
    return sorted([(u, s) for u, s in user_subscriptions.items() if s.get('expiry')], key=key)

def _fmt_delta(td):
    secs = int(abs(td.total_seconds()))
    d, rem = divmod(secs, 86400); h, rem = divmod(rem, 3600); mi = rem // 60
    return f"{d}d {h}h" if d else (f"{h}h {mi}m" if h else f"{mi}m")

def _member_status(s):
    now = datetime.now()
    if s.get('paused_left') is not None:
        return '⏸️', f"Off — {_fmt_delta(timedelta(seconds=s['paused_left']))} saved"
    if s['expiry'] > now:
        return '🟢', f"{_fmt_delta(s['expiry'] - now)} left • until {s['expiry']:%Y-%m-%d %H:%M}"
    return '🔴', f"Expired {_fmt_delta(now - s['expiry'])} ago • {s['expiry']:%Y-%m-%d %H:%M}"

def _mem_label(uid, s):
    name, uname = _um_chat_info(uid)
    now = datetime.now()
    ico = '⏸️' if s.get('paused_left') is not None else ('🟢' if s['expiry'] > now else '🔴')
    return f"{ico} {('@' + uname) if uname else name}"[:40]

def _member_state(s):
    now = datetime.now()
    if s.get('paused_left') is not None:
        return '⏸️', 'Off', f"⏳ {_fmt_delta(timedelta(seconds=s['paused_left']))} saved", None
    if s['expiry'] > now:
        if (s['expiry'] - now).days > 3650: return '🟢', 'Active', "♾️ Never expires", None
        return '🟢', 'Active', f"⏳ {_fmt_delta(s['expiry'] - now)} left", s['expiry']
    return '🔴', 'Expired', f"⌛ Expired {_fmt_delta(now - s['expiry'])} ago", s['expiry']

def _build_members_view(page=0):
    mem = _all_members_sorted()
    now = datetime.now()
    pages = max(1, (len(mem) + MEM_PAGE - 1) // MEM_PAGE)
    page = max(0, min(page, pages - 1))
    n_off = sum(1 for _u, s in mem if s.get('paused_left') is not None)
    n_act = sum(1 for _u, s in mem if s.get('paused_left') is None and s['expiry'] > now)
    lines = ["👥 *PLAN MEMBERS*", UI_LINE,
             f"📋 Total › *{len(mem)}*",
             f"🟢 Active *{n_act}*   ⏸️ Off *{n_off}*   🔴 Expired *{len(mem) - n_act - n_off}*"]
    if pages > 1: lines.append(f"📄 Page › *{page + 1}/{pages}*")
    lines.append(UI_LINE)
    m = types.InlineKeyboardMarkup(row_width=1)
    if not mem: lines += ["📭 No members yet.", "", "Use *Assign to User* on a plan to add one."]
    start = page * MEM_PAGE
    for i, (uid, s) in enumerate(mem[start:start + MEM_PAGE], start=start + 1):
        name, _u = _um_chat_info(uid)
        ico, state, when, end = _member_state(s)
        lines += [f"*{i}.* {ico} *{_md(name)}*",
                  f"     {_md(s.get('plan_name') or 'Premium')}  •  {state}",
                  f"      {when}" + (f"  •  📅 {end:%Y-%m-%d}" if end else ""), ""]
        m.row(ColorButton(_mem_label(uid, s), 'primary' if (i % 2) else 'success', callback_data=f"plan_mv_{uid}_{page}"))
    if lines[-1] == "": lines.pop()
    if mem: lines += ["", "👇 _Tap a member to manage them._"]
    if pages > 1:
        nav = []
        if page > 0: nav.append(ColorButton('⬅️ Prev', 'primary', callback_data=f"plan_mem_{page - 1}"))
        nav.append(ColorButton(f"{page + 1}/{pages}", 'primary', callback_data='noop'))
        if page < pages - 1: nav.append(ColorButton('Next ➡️', 'primary', callback_data=f"plan_mem_{page + 1}"))
        m.row(*nav)
    m.row(ColorButton('⬅️ Back to Plans', 'success', callback_data='plan_manage'),
          ColorButton('👑 Admin Panel', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _build_member_detail(uid, page):
    s = user_subscriptions.get(uid)
    if not s: return None
    name, uname = _um_chat_info(uid)
    ico, state, when, end = _member_state(s)
    lim = s.get('limit')
    lines = ["👤 *MEMBER*", UI_LINE, f"✨ *{_md(name)}*", "",
             f"🆔 ID › `{uid}`",
             f"🔗 Username › {('@' + _md(uname)) if uname else '_not set_'}", UI_LINE,
             f"💎 Plan › *{_md(_pname(s.get('plan_name')) or 'Premium')}*",
             f"🤖 Bot limit › *{fmt_file_limit(lim) if lim is not None else '—'}*",
             f"🚦 State › {ico} *{state}*",
             f"{when}"]
    if end: lines.append(f"📅 Ends › `{end:%Y-%m-%d %H:%M}`")
    paused = s.get('paused_left') is not None
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('▶️ On' if paused else '⏸️ Off', 'success' if paused else 'primary', callback_data=f"plan_mtg_{uid}_{page}"),
          ColorButton('✏️ Edit', 'success', callback_data=f"plan_medit_{uid}_{page}"))
    m.row(ColorButton('🗑️ Delete', 'danger', callback_data=f"plan_mdel_{uid}_{page}"),
          ColorButton('👤 Profile', 'primary', callback_data=f"usr_open_{uid}"))
    m.row(ColorButton('⬅️ Members', 'primary', callback_data=f"plan_mem_{page}"))
    return "\n".join(lines), m

def plan_member_view_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception: bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    v = _build_member_detail(uid, page)
    if not v:
        bot.answer_callback_query(call.id, "❌ Member not found.", show_alert=True); plan_members_callback(call); return
    bot.answer_callback_query(call.id)
    _edit_or_send(call, *v)

def _build_member_edit(uid, page):
    s = user_subscriptions.get(uid)
    if not s: return None
    name, _u = _um_chat_info(uid)
    ico, state, when, end = _member_state(s)
    lines = ["✏️ *EDIT MEMBER*", UI_LINE, f"👤 *{_md(name)}*  `{uid}`",
             f"💎 {_md(_pname(s.get('plan_name')) or 'Premium')}  •  {ico} {state}", f"{when}", UI_LINE,
             "💡 _Add or remove days, or move them to another plan (their time stays the same)._"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('➕ Add Days', 'success', callback_data=f"plan_mdays_{uid}_{page}_a"),
          ColorButton('➖ Remove Days', 'danger', callback_data=f"plan_mdays_{uid}_{page}_r"))
    m.row(ColorButton('🔁 Change Plan', 'primary', callback_data=f"plan_mchg_{uid}_{page}"))
    m.row(ColorButton('⬅️ Back', 'primary', callback_data=f"plan_mv_{uid}_{page}"))
    return "\n".join(lines), m

def plan_member_edit_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception: bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    v = _build_member_edit(uid, page)
    if not v:
        bot.answer_callback_query(call.id, "❌ Member not found.", show_alert=True); plan_members_callback(call); return
    bot.answer_callback_query(call.id)
    _edit_or_send(call, *v)

def plan_member_days_callback(call):
    try:
        p = call.data.split('_'); uid, page, sign = int(p[2]), int(p[3]), p[4]
    except Exception: bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    if uid not in user_subscriptions:
        bot.answer_callback_query(call.id, "❌ Member not found.", show_alert=True); return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
        f"{'➕ Add' if sign == 'a' else '➖ Remove'} how many *days* {'to' if sign == 'a' else 'from'} `{uid}`? Send a number (1-3650).\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_member_days, uid, page, sign)

def process_member_days(message, uid, page, sign):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    try:
        days = int((message.text or '').strip())
        if days < 1 or days > 3650: raise ValueError
    except ValueError:
        msg = bot.reply_to(message, "⚠️ Send a whole number from 1 to 3650, or /cancel.")
        bot.register_next_step_handler(msg, process_member_days, uid, page, sign); return
    s = user_subscriptions.get(uid)
    if not s: bot.reply_to(message, "❌ Member not found."); return
    now = datetime.now(); delta = days if sign == 'a' else -days
    if s.get('paused_left') is not None:
        left = max(0, s['paused_left'] + delta * 86400)
        _db('UPDATE subscriptions SET paused_left=? WHERE user_id=?', (left, uid), commit=True)
        s['paused_left'] = left
    else:
        base = s['expiry'] if (s['expiry'] > now or sign == 'r') else now
        new = base + timedelta(days=delta)
        if new <= now: new = now - timedelta(seconds=1)
        _db('UPDATE subscriptions SET expiry=? WHERE user_id=?', (new.isoformat(), uid), commit=True)
        s['expiry'] = new
    v = _build_member_edit(uid, page)
    bot.send_message(message.chat.id, f"✅ {'Added' if sign == 'a' else 'Removed'} *{days}* day(s).", parse_mode='Markdown')
    bot.send_message(message.chat.id, v[0], reply_markup=v[1], parse_mode='Markdown')

def plan_member_change_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception: bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    plans = get_plans_db(include_off=True)
    if not plans: bot.answer_callback_query(call.id, "No plans exist yet.", show_alert=True); return
    bot.answer_callback_query(call.id)
    cur = (user_subscriptions.get(uid) or {}).get('plan_name')
    m = types.InlineKeyboardMarkup(row_width=1)
    for i, p in enumerate(plans):
        m.row(ColorButton(f"{'✅ ' if p['name'] == cur else ''}{p['name']} • {fmt_file_limit(p['file_limit'])} bots"[:40],
                          'success' if p['name'] == cur else ('primary' if i % 2 == 0 else 'success'),
                          callback_data=f"plan_mset_{uid}_{page}_{p['id']}"))
    m.row(ColorButton('⬅️ Back', 'primary', callback_data=f"plan_medit_{uid}_{page}"))
    _edit_or_send(call, f"🔁 *Change Plan*\n{UI_LINE}\n👤 `{uid}`\nPick the new plan. Their remaining time stays the same.", m)

def plan_member_set_callback(call):
    try:
        p = call.data.split('_'); uid, page, pid = int(p[2]), int(p[3]), int(p[4])
    except Exception: bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    s, plan = user_subscriptions.get(uid), get_plan_db(pid, include_off=True)
    if not s or not plan: bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    _db('UPDATE subscriptions SET plan_name=?, plan_limit=? WHERE user_id=?', (plan['name'], plan['file_limit'], uid), commit=True)
    s['plan_name'], s['limit'] = plan['name'], plan['file_limit']
    bot.answer_callback_query(call.id, f"✅ Plan changed to {plan['name']}")
    try: bot.send_message(uid, f"💎 Your plan was changed to *{_md(_pname(plan['name']))}*.\n📁 {fmt_file_limit(plan['file_limit'])} files", parse_mode='Markdown')
    except Exception: pass
    _edit_or_send(call, *_build_member_edit(uid, page))

def plan_members_callback(call):
    try: page = int(call.data.split('_')[2]) if call.data.startswith('plan_mem_') else 0
    except Exception: page = 0
    bot.answer_callback_query(call.id)
    text, m = _build_members_view(page)
    _edit_or_send(call, text, m)

def _parse_member_cb(call):
    parts = call.data.split('_')   # plan_mtg_<uid>_<page>
    return int(parts[2]), int(parts[3])

def plan_member_toggle_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    s = user_subscriptions.get(uid)
    if not s:
        bot.answer_callback_query(call.id, "❌ Member not found.", show_alert=True)
        plan_members_callback(call); return
    now = datetime.now()
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False); c = conn.cursor()
        try:
            if s.get('paused_left') is not None:      # OFF -> ON : restore saved time
                new_exp = now + timedelta(seconds=s['paused_left'])
                c.execute('UPDATE subscriptions SET expiry = ?, paused_left = NULL WHERE user_id = ?', (new_exp.isoformat(), uid))
                s['expiry'], s['paused_left'] = new_exp, None
                note, on = "🟢 Plan turned ON.", True
            elif s['expiry'] > now:                  # ON -> OFF : save remaining time
                left = int((s['expiry'] - now).total_seconds())
                past = now - timedelta(seconds=1)
                c.execute('UPDATE subscriptions SET expiry = ?, paused_left = ? WHERE user_id = ?', (past.isoformat(), left, uid))
                s['expiry'], s['paused_left'] = past, left
                note, on = "⏸️ Plan turned OFF (time saved).", False
            else:
                conn.close(); bot.answer_callback_query(call.id, "🔴 Already expired — use Assign to renew.", show_alert=True); return
            conn.commit()
        except Exception as e:
            logger.error(f"Member toggle error {uid}: {e}", exc_info=True)
            conn.close(); bot.answer_callback_query(call.id, "❌ Error.", show_alert=True); return
        conn.close()
    bot.answer_callback_query(call.id, note)
    try:
        bot.send_message(uid, "✅ Your premium plan is active again." if on else "⏸️ Your premium plan has been paused by the admin.")
    except Exception: pass
    _edit_or_send(call, *_build_member_detail(uid, page))

def plan_member_delete_ask_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    s = user_subscriptions.get(uid)
    if not s:
        bot.answer_callback_query(call.id, "❌ Member not found.", show_alert=True); plan_members_callback(call); return
    bot.answer_callback_query(call.id)
    ico, info = _member_status(s)
    text = "\n".join([f"🗑️ *Remove member plan?*", UI_LINE, f"👤 `{uid}`", f"📦 *{_md(s.get('plan_name') or 'Premium')}*", f"{ico} {info}", "",
                      "The user loses this plan immediately. This can’t be undone."])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✅ Yes, Delete', 'danger', callback_data=f"plan_mdok_{uid}_{page}"),
          ColorButton('❌ No, Keep', 'success', callback_data=f"plan_mv_{uid}_{page}"))
    _edit_or_send(call, text, m)

def plan_member_delete_ok_callback(call):
    try: uid, page = _parse_member_cb(call)
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    remove_subscription_db(uid)
    bot.answer_callback_query(call.id, "🗑️ Member plan removed.")
    text, m = _build_members_view(page); _edit_or_send(call, text, m)

def plan_manage_callback(call):
    bot.answer_callback_query(call.id)
    text, m = _build_plan_manage_view()
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown')

def plan_toggle_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    new = toggle_plan_db(pid)
    if new is None:
        bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "🟢 Plan is now ON (visible to users)." if new else "🔴 Plan is now OFF (hidden from users).")
    p = get_plan_db(pid, include_off=True)
    if p:
        text, m = _build_plan_detail_view(p); _edit_or_send(call, text, m)
    else:
        plan_manage_callback(call)

def plan_delete_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    ok = delete_plan_db(pid)
    bot.answer_callback_query(call.id, "🗑️ Plan deleted (active subscribers keep it)." if ok else "❌ Not found.", show_alert=not ok)
    plan_manage_callback(call)

def plan_assign_init_callback(call):
    try: pid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid, include_off=True)
    if not p:
        bot.answer_callback_query(call.id, "❌ Plan not found.", show_alert=True); return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
        f"🎯 Enter the User ID to activate *{_md(p['name'])}* ({p['days']} days).\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_plan_assign, pid)

def process_plan_assign(message, pid):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    text = (message.text or '').strip()
    if text.lower() == '/cancel': bot.reply_to(message, "❌ Cancelled."); return
    try:
        uid = int(text)
        if uid <= 0: raise ValueError
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send a numeric User ID or /cancel.")
        msg = bot.send_message(message.chat.id, "🎯 Enter User ID, or /cancel.")
        bot.register_next_step_handler(msg, process_plan_assign, pid); return
    p = get_plan_db(pid, include_off=True)
    if not p: bot.reply_to(message, "❌ Plan no longer exists."); return
    start = datetime.now()
    cur = user_subscriptions.get(uid, {}).get('expiry')
    if cur and cur > start: start = cur
    new_expiry = start + timedelta(days=p['days'])
    save_subscription(uid, new_expiry, p['name'], p['file_limit'])
    bot.reply_to(message, f"✅ *{_md(p['name'])}* activated for `{uid}`.\n📁 {fmt_file_limit(p['file_limit'])} files\nExpires: {new_expiry:%Y-%m-%d}", parse_mode='Markdown')
    try: bot.send_message(uid, f"🎉 Your *{_md(p['name'])}* plan is active!\n📁 {fmt_file_limit(p['file_limit'])} files\n⏳ Expires: {new_expiry:%Y-%m-%d}", parse_mode='Markdown')
    except Exception as e: logger.error(f"Failed to notify {uid} of plan: {e}")

# --- Admin: grant the built-in ♾️ Unlimited Plan ---
def plan_unl_assign_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
        "♾️ *Unlimited Plan*\n\nGrant unlimited file slots (∞).\n\nSend:\n`User ID | Days`\n"
        "• Days = `0` → never expires\n• Example: `12345678 | 30`\n\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_unl_assign)

def process_unl_assign(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    text = (message.text or '').strip()
    if text.lower() == '/cancel': bot.reply_to(message, "❌ Cancelled."); return
    try:
        parts = [x.strip() for x in re.split(r'[|\s]+', text) if x.strip()]
        if len(parts) == 1: parts.append('30')  # default: 30 days
        if len(parts) != 2: raise ValueError("Use: User ID | Days")
        uid, days = int(parts[0]), int(parts[1])
        if uid <= 0: raise ValueError("User ID must be positive")
        if days < 0: raise ValueError("Days must be 0 (never) or greater")
        if days == 0:
            new_expiry = datetime.now() + timedelta(days=36500)  # ~100 years = never expires
            expiry_note = "♾ Never expires"
            user_note = "Never expires"
        else:
            start = datetime.now()
            cur = user_subscriptions.get(uid, {}).get('expiry')
            if cur and cur > start: start = cur
            new_expiry = start + timedelta(days=days)
            expiry_note = f"Expires: {new_expiry:%Y-%m-%d}"
            user_note = f"Expires: {new_expiry:%Y-%m-%d}"
        save_subscription(uid, new_expiry, 'Unlimited', UNLIMITED_FLAG)
        bot.reply_to(message, f"✅ ♾️ *Unlimited Plan* activated for `{uid}`.\n📁 ∞ files\n⏳ {expiry_note}", parse_mode='Markdown')
        logger.info(f"Unlimited plan granted to {uid} by {message.from_user.id} ({'never' if days == 0 else f'{days}d'})")
        try: bot.send_message(uid, f"🎉 Your ♾️ *Unlimited* plan is active!\n📁 ∞ files\n⏳ {user_note}", parse_mode='Markdown')
        except Exception as e: logger.error(f"Failed to notify {uid} of unlimited plan: {e}")
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {e}\nFormat: `User ID | Days` (0 = never expires) or /cancel.", parse_mode='Markdown')
        msg = bot.send_message(message.chat.id, "♾️ Send User ID & days again, or /cancel.")
        bot.register_next_step_handler(msg, process_unl_assign)
    except Exception as e:
        logger.error(f"Error assigning unlimited plan: {e}", exc_info=True); bot.reply_to(message, "❌ Error.")

# ===================== Wallet • Orders • Payment Gateway =====================
CURRENCY, CURRENCY_CODE = '৳', 'BDT'
GATEWAYS = {'bkash': ('bKash', '🟣'), 'nagad': ('Nagad', '🟠')}
MAX_DEPOSIT = 50000.0

def init_wallet_db():
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('CREATE TABLE IF NOT EXISTS balances (user_id INTEGER PRIMARY KEY, balance REAL DEFAULT 0)')
            c.execute('''CREATE TABLE IF NOT EXISTS orders
                         (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, plan_id INTEGER, plan_name TEXT,
                          price REAL, days INTEGER, file_limit INTEGER, created TEXT)''')
            c.execute('''CREATE TABLE IF NOT EXISTS deposits
                         (id TEXT PRIMARY KEY, user_id INTEGER, amount REAL, method TEXT, trx_id TEXT,
                          status TEXT, created TEXT, handled_by INTEGER, handled_at TEXT)''')
            c.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)')
            conn.commit()
        finally: conn.close()
init_wallet_db()

def _db(query, args=(), fetch=None, commit=False):
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor(); c.execute(query, args)
            if fetch == 'all': res = c.fetchall()
            elif fetch == 'one': res = c.fetchone()
            elif fetch == 'lastid': res = c.lastrowid
            else: res = c.rowcount
            if commit: conn.commit()
            return res
        finally: conn.close()

def money(x): return f"{CURRENCY}{float(x or 0):.2f} {CURRENCY_CODE}"

def get_setting(key, default=''):
    r = _db('SELECT value FROM settings WHERE key=?', (key,), fetch='one')
    return r[0] if r and r[0] is not None else default

def set_setting(key, value):
    _db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)), commit=True)

# ---------- Admin-controlled links (Support / Updates Channel / Contact Owner) ----------
LINK_KEYS = {
    'owner':   ('link_owner',   '📞 Contact Owner',   "Send the owner's *@username* or a t.me link."),
    'updates': ('link_updates', '📢 Updates Channel', "Send the channel *@username*, a t.me link or an invite link."),
    'support': ('link_support', '🆘 Support Link',    "Send the support group/bot *@username* or a t.me / https link."),
}

_LINK_SHORT = {'owner': '📞 Owner', 'updates': '📢 Updates', 'support': '🆘 Support'}

def _norm_link(t):
    t = (t or '').strip()
    if re.fullmatch(r'-?\d{6,}', t):
        raise ValueError("A numeric chat ID can't be opened as a link. Send an @username or an invite link.")
    if re.match(r'^https?://\S+$', t, re.I): return t
    if re.match(r'^(t|telegram)\.me/\S+$', t, re.I): return 'https://' + t
    u = t[1:] if t.startswith('@') else t
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{3,31}', u): return f'https://t.me/{u}'
    raise ValueError("Invalid link. Use @username, t.me/... or https://...")

def get_link(kind):
    v = get_setting(LINK_KEYS[kind][0], '')
    if v: return v
    if kind == 'owner': return f"https://t.me/{YOUR_USERNAME.replace('@', '')}"
    if kind == 'updates':
        u = str(UPDATE_CHANNEL or '').strip()
        return '' if (not u or re.fullmatch(r'-?\d+', u)) else f"https://t.me/{u.replace('@', '')}"
    return ''

def owner_url(text=None):
    url = get_link('owner')
    if text and 't.me/' in url and '+' not in url and 'joinchat' not in url and '?' not in url:
        return f"{url}?text={quote(text)}"
    return url

def _build_links_view():
    lines = ["🔗 *Support Links*", UI_LINE]
    for kind, (key, title, _hint) in LINK_KEYS.items():
        custom = get_setting(key, '')
        cur = get_link(kind)
        lines.append(f"{title}: " + (f"`{cur}`" + ("" if custom else " _(default)_") if cur else "_not set_"))
    lines += [UI_LINE, "Tap ✏️ to change a link, or 🗑️ to reset it to default."]
    m = types.InlineKeyboardMarkup(row_width=2)
    for kind, (key, title, _hint) in LINK_KEYS.items():
        m.row(ColorButton(f"✏️ {_LINK_SHORT.get(kind, title)}", 'primary', callback_data=f"links_set_{kind}"),
              ColorButton('🗑️ Reset', 'danger', callback_data=f"links_clr_{kind}"))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'success', callback_data='admin_panel'))
    return "\n".join(lines), m

def links_menu_callback(call):
    bot.answer_callback_query(call.id)
    text, m = _build_links_view()
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def links_set_callback(call):
    kind = call.data.split('_')[2]
    if kind not in LINK_KEYS:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id, f"{LINK_KEYS[kind][1]}\n{LINK_KEYS[kind][2]}\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_link_input, kind)

def process_link_input(message, kind):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if _step_abort(message): return
    try:
        url = _norm_link(message.text)
    except ValueError as e:
        bot.reply_to(message, f"⚠️ {e}\nTry again or /cancel.")
        pm = bot.send_message(message.chat.id, f"{LINK_KEYS[kind][1]}\n{LINK_KEYS[kind][2]}\n\n/cancel to go back.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_link_input, kind); return
    set_setting(LINK_KEYS[kind][0], url)
    text, m = _build_links_view()
    bot.reply_to(message, f"✅ {LINK_KEYS[kind][1]} updated.\n\n" + text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def links_clear_callback(call):
    kind = call.data.split('_')[2]
    if kind not in LINK_KEYS:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    _db('DELETE FROM settings WHERE key=?', (LINK_KEYS[kind][0],), commit=True)
    bot.answer_callback_query(call.id, "🗑️ Reset to default.")
    links_menu_callback(call)

# ---------- 🔗 JOIN BUTTONS (admin) ----------
def _jb_status(cid):
    return jb_is_verified(cid)

def _build_jb_view():
    items = jb_sorted()
    labels = jb_labels()
    fs_on = get_setting('force_sub', '1') == '1'
    ver = sum(1 for cid, _ in items if _jb_status(cid)); bad = len(items) - ver
    lines = ["🔗 *JOIN BUTTONS*", UI_LINE,
             f"🛡️ Force Subscribe  *{'ON ✅' if fs_on else 'OFF ⛔'}*",
             f"🔘 Buttons  *{len(items)}*   ✅ {ver}   ⚠️ {bad}",
             f"✏️ Gate message › *{'Custom' if get_setting('gate_msg', '') else 'Default'}*", UI_LINE]
    m = types.InlineKeyboardMarkup(row_width=3)
    m.row(ColorButton('➕ Add Join Button', 'success', callback_data='jb_add'))
    if not items: lines.append("No join buttons yet. Tap ➕ Add Join Button.")
    for cid, inf in items:
        ico, lab, _k = labels[cid]
        who = inf.get('username') or inf.get('name') or cid
        ok = _jb_status(cid)
        lines.append(f"*{inf['btn_id']}* · {ico} {_md(lab)}")
        lines.append(f"{'✅' if ok else '⚠️'} {_md(who)} · {'verified' if ok else 'not verified (shown, not enforced)'}")
        lines.append("")
    if items: m.add(*[ColorButton(f"🗑️ {inf['btn_id']}", 'danger', callback_data=f"jb_del_{inf['btn_id']}") for _c, inf in items])
    lines.append("💡 Use a public @channel and make the bot an admin there to enable verification.")
    m.row(ColorButton('✏️ Edit Gate Message', 'primary', callback_data='jb_msg'), ColorButton('👁️ Preview', 'primary', callback_data='jb_preview'))
    m.row(ColorButton(f"Force Subscribe: {'ON ✅' if fs_on else 'OFF ⛔'}", 'success' if fs_on else 'danger', callback_data='jb_toggle'))
    m.row(ColorButton('⬅️ Back to Admin Panel', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _jb_show(chat_id, msg_id=None, prefix=''):
    text, m = _build_jb_view()
    text = prefix + text
    if msg_id:
        try:
            bot.edit_message_text(text, chat_id, msg_id, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True); return
        except Exception as e:
            if "message is not modified" in str(e): return
    bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def jb_menu_callback(call):
    bot.answer_callback_query(call.id)
    _jb_show(call.message.chat.id, call.message.message_id)

def jb_toggle_callback(call):
    new = '0' if get_setting('force_sub', '1') == '1' else '1'
    set_setting('force_sub', new)
    bot.answer_callback_query(call.id, "🛡️ Force Subscribe ON ✅" if new == '1' else "⛔ Force Subscribe OFF")
    _jb_show(call.message.chat.id, call.message.message_id)

def jb_add_callback(call):
    bot.answer_callback_query(call.id)
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('💬 Support Group', 'danger', callback_data='jb_addk_group'), ColorButton('📢 Main Channel', 'primary', callback_data='jb_addk_channel'))
    m.row(ColorButton('❌ Cancel', 'primary', callback_data='jb_menu'))
    try: bot.edit_message_text("➕ *Add Join Button*\n" + UI_LINE + "\nWhat kind of button is it?", call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception: bot.send_message(call.message.chat.id, "➕ *Add Join Button*\nWhat kind of button is it?", reply_markup=m, parse_mode='Markdown')

def jb_addkind_callback(call):
    kind = call.data.split('_')[2]
    if kind not in JB_KINDS:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id,
        f"{JB_KINDS[kind][0]} Send the *{JB_KINDS[kind][1]}* — `@username`, a `t.me/...` link or a numeric ID (`-100...`).\n"
        "Make the bot an *admin* there so it can verify members.\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_jb_add, kind, call.message.chat.id, call.message.message_id)

def process_jb_add(message, kind, chat_id, menu_id):
    uid = message.from_user.id
    if uid not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if _step_abort(message): return
    t = (message.text or '').strip()
    m_ = re.match(r'^(?:https?://)?(?:t|telegram)\.me/([A-Za-z][A-Za-z0-9_]{3,31})/?$', t)
    ident = f"@{m_.group(1)}" if m_ else t
    try:
        chat = bot.get_chat(ident)
    except Exception as e:
        bot.reply_to(message, f"❌ Can't find that chat: {e}\nSend a public @username / numeric ID, or /cancel.")
        pm = bot.send_message(message.chat.id, "Send the @username, link or ID again, or /cancel.")
        bot.register_next_step_handler(pm, process_jb_add, kind, chat_id, menu_id); return
    cid = str(chat.id)
    link = ''
    if not chat.username:
        try: link = bot.export_chat_invite_link(chat.id)
        except Exception: link = getattr(chat, 'invite_link', '') or ''
    if not chat.username and not link:
        bot.reply_to(message, "❌ Private chat: make the bot an admin (with invite permission) first, then try again."); return
    save_mandatory_channel(cid, f"@{chat.username}" if chat.username else "", chat.title or str(chat.id), uid, kind, link)
    _JB_VERIFY_CACHE.pop(cid, None)
    for mid in (message.message_id,):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    _jb_show(message.chat.id, None, prefix="✅ Join button added.\n\n")

def jb_delete_callback(call):
    try: bid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    cid = next((c for c, i in mandatory_channels.items() if i.get('btn_id') == bid), None)
    if cid and remove_mandatory_channel_db(cid):
        bot.answer_callback_query(call.id, f"🗑️ Button {bid} deleted.")
    else:
        bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True)
    _jb_show(call.message.chat.id, call.message.message_id)

def jb_msg_callback(call):
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id,
        "✏️ *Edit Gate Message*\n" + UI_LINE + "\nSend the text users see when access is locked.\n"
        "Placeholders: `{name}` = user's first name, `{channels}` = required channel list.\n"
        "Send `-` to go back to the default message.\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_jb_msg)

def process_jb_msg(message):
    if message.from_user.id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if _step_abort(message): return
    t = (message.text or '').strip()
    if not t or len(t) > 1500:
        pm = bot.reply_to(message, "⚠️ Send text up to 1500 characters, or /cancel.")
        bot.register_next_step_handler(pm, process_jb_msg); return
    if t == '-':
        _db('DELETE FROM settings WHERE key=?', ('gate_msg',), commit=True); note = "✅ Gate message reset to default.\n\n"
    else:
        old = get_setting('gate_msg', '')
        set_setting('gate_msg', t)
        try:
            _items = jb_sorted() or [('0', {'kind': 'channel', 'btn_id': 0})]
            _txt, _mk = build_gate_message(_items, message.from_user.first_name or 'there', message.from_user.id)
            bot.send_message(message.chat.id, "👁️ Test render:\n\n" + _txt, parse_mode='Markdown').message_id
        except Exception as e:
            if old: set_setting('gate_msg', old)
            else: _db('DELETE FROM settings WHERE key=?', ('gate_msg',), commit=True)
            pm = bot.reply_to(message, f"⚠️ Telegram can't render that text (check `*`, `_`, backticks): {e}\nTry again or /cancel.", parse_mode='Markdown')
            bot.register_next_step_handler(pm, process_jb_msg); return
        note = "✅ Gate message saved.\n\n"
    _jb_show(message.chat.id, None, prefix=note)

def jb_preview_callback(call):
    if not mandatory_channels:
        bot.answer_callback_query(call.id, "Add a join button first.", show_alert=True); return
    bot.answer_callback_query(call.id)
    text, m = build_gate_message(jb_sorted(), call.from_user.first_name or 'there', call.from_user.id)
    try: bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        bot.send_message(call.message.chat.id, f"⚠️ Preview failed — check your Markdown in the gate message.\n{e}")

# ---------- 👮 MANAGE ADMINS ----------
_ADMIN_NAME_CACHE = {}

def _admin_name(uid):
    if uid in _ADMIN_NAME_CACHE: return _ADMIN_NAME_CACHE[uid]
    try:
        ch = bot.get_chat(uid)
        nm = (ch.first_name or '') + ((' ' + ch.last_name) if getattr(ch, 'last_name', None) else '')
        nm = nm.strip() or (f"@{ch.username}" if ch.username else '')
    except Exception: nm = ''
    _ADMIN_NAME_CACHE[uid] = nm
    return nm

def _admin_added_dates():
    rows = _db('SELECT user_id, added_date FROM admins', fetch='all') or []
    return {r[0]: (r[1] or '')[:10] for r in rows}

def _build_manage_admins_view(viewer_id):
    extras = sorted(a for a in admin_ids if a != OWNER_ID)
    dates = _admin_added_dates()
    lines = ["👮 *MANAGE ADMINS*", UI_LINE,
             f"👑 Owner › `{OWNER_ID}`",
             f"👥 Extra Admins › *{len(extras)}* _(no limit)_", ""]
    m = types.InlineKeyboardMarkup(row_width=2)
    if not extras:
        lines.append("_No extra admins yet. Tap ➕ Add Admin to add one._")
    for i, aid in enumerate(extras, 1):
        nm = _admin_name(aid)
        d = dates.get(aid)
        lines.append(f"*{i}.* `{aid}`" + (f" — {_md(nm)}" if nm else "") + (f" · added {d}" if d else ""))
    lines += ["", "ℹ️ Admins get the full control panel and receive every deposit, order and support alert. Only you (the owner) can add or remove admins."]
    if viewer_id == OWNER_ID:
        m.row(ColorButton('➕ Add Admin', 'success', callback_data='ma_add'))
        if extras:
            m.add(*[ColorButton(f"🗑️ {aid}", 'danger', callback_data=f"ma_del_{aid}") for aid in extras])
    m.row(ColorButton('⬅️ Return to Admin Panel', 'success', callback_data='admin_panel'))
    return "\n".join(lines), m

def _ma_show(chat_id, viewer_id, msg_id=None, prefix=''):
    text, m = _build_manage_admins_view(viewer_id)
    text = prefix + text
    if msg_id:
        try:
            bot.edit_message_text(text, chat_id, msg_id, reply_markup=m, parse_mode='Markdown'); return
        except Exception as e:
            if "message is not modified" in str(e): return
    bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown')

def ma_menu_callback(call):
    bot.answer_callback_query(call.id)
    _ma_show(call.message.chat.id, call.from_user.id, call.message.message_id)

def ma_add_callback(call):
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id, "➕ Send the *User ID* to promote to Admin.\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_ma_add)

def process_ma_add(message):
    if message.from_user.id != OWNER_ID: bot.reply_to(message, "⚠️ Owner only."); return
    if _step_abort(message): return
    try:
        new_id = int((message.text or '').strip())
        if new_id <= 0: raise ValueError
    except ValueError:
        pm = bot.reply_to(message, "⚠️ Invalid ID. Send a numeric User ID or /cancel.")
        bot.register_next_step_handler(pm, process_ma_add); return
    if new_id == OWNER_ID: bot.reply_to(message, "⚠️ That's the Owner already."); return
    if new_id in admin_ids: bot.reply_to(message, f"⚠️ `{new_id}` is already an Admin.", parse_mode='Markdown'); return
    add_admin_db(new_id, message.from_user.id)
    _ADMIN_NAME_CACHE.pop(new_id, None)
    logger.warning(f"Admin {new_id} added by Owner {message.from_user.id}.")
    try: bot.send_message(new_id, "🎉 Congrats! You are now an Admin.")
    except Exception as e: logger.error(f"Failed to notify new admin {new_id}: {e}")
    _ma_show(message.chat.id, message.from_user.id, None, prefix=f"✅ `{new_id}` promoted to Admin.\n\n")

def ma_del_callback(call):
    try: aid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    if aid == OWNER_ID or aid not in admin_ids:
        bot.answer_callback_query(call.id, "❌ Not an extra admin.", show_alert=True)
        _ma_show(call.message.chat.id, call.from_user.id, call.message.message_id); return
    bot.answer_callback_query(call.id)
    nm = _admin_name(aid)
    text = "\n".join(["🗑️ *Remove this admin?*", UI_LINE, f"👤 `{aid}`" + (f" — {_md(nm)}" if nm else ""), "",
                      "They lose the control panel immediately."])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✅ Yes, Remove', 'danger', callback_data=f"ma_ok_{aid}"), ColorButton('❌ No, Keep', 'success', callback_data='ma_menu'))
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception: bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown')

def ma_ok_callback(call):
    try: aid = int(call.data.split('_')[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
    if aid != OWNER_ID and remove_admin_db(aid):
        logger.warning(f"Admin {aid} removed by Owner {call.from_user.id}.")
        bot.answer_callback_query(call.id, f"🗑️ Admin {aid} removed.")
        try: bot.send_message(aid, "ℹ️ You are no longer an Admin.")
        except Exception as e: logger.error(f"Failed to notify removed admin {aid}: {e}")
    else:
        bot.answer_callback_query(call.id, "❌ Could not remove.", show_alert=True)
    _ma_show(call.message.chat.id, call.from_user.id, call.message.message_id)

# ---------- 🎛️ USER MENU BUTTONS ----------
# (key, default label, colour, full-width row, what it opens)
UM_DEFAULTS = [
    ('upd',    '📢 Updates Channel', 'primary', True,  'Opens the Updates Channel link'),
    ('upload', '📤 Upload File',     'success', False, 'Starts a script / file upload'),
    ('files',  '📂 Check Files',     'primary', False, "Lists the user's hosted files"),
    ('github', '🐙 Github Host',     'success', False, 'Hosts a bot straight from a GitHub repo link'),
    ('speed',  '⚡ Bot Speed',        'primary', False, 'Speed test'),
    ('gift',   '🎁 Redeem Gift Code','success', False, 'Redeem a gift code (balance or plan)'),
    ('plans',  '💎 Plans',           'success', False, 'Premium plans store'),
    ('dep',    '💳 Deposit',         'primary', False, 'Wallet deposit'),
    ('prof',   '👤 My Profile',      'primary', False, "User's profile & balance"),
    ('stats',  '📊 Statistics',      'success', False, 'Bot statistics'),
    ('owner',  '📞 Contact Owner',   'success', False, 'Contact Owner link'),
]
UM_ACTIONS = {
    'upd':    lambda m: _logic_updates_channel(m),
    'upload': lambda m: _logic_upload_hub(m),
    'files':  lambda m: _logic_check_files(m),
    'github': lambda m: _logic_github_host(m),
    'gift':   lambda m: _logic_redeem(m),
    'plans':  lambda m: _logic_plans_store(m),
    'dep':    lambda m: _logic_deposit(m),
    'prof':   lambda m: _logic_profile(m),
    'owner':  lambda m: _logic_contact_owner(m),
    'stats':  lambda m: _logic_statistics(m),
    'speed':  lambda m: _logic_bot_speed(m),
}
UM_STYLES = ['primary', 'success', 'danger']
UM_STYLE_NAME = {'primary': '🔵 Blue', 'success': '🟢 Green', 'danger': '🔴 Red'}
UM_RESERVED = {'👑 Admin Panel'}

def um_cfg():
    try: cfg = json.loads(get_setting('menu_cfg', '') or '{}')
    except Exception: cfg = {}
    cfg.setdefault('items', {}); cfg.setdefault('order', []); cfg.setdefault('next', 1)
    for k, label, style, wide, _d in UM_DEFAULTS:
        it = cfg['items'].setdefault(k, {})
        it.setdefault('label', label); it.setdefault('style', style); it.setdefault('wide', wide); it.setdefault('on', k != 'github')
        if k not in cfg['order']:
            if k == 'github' and 'files' in cfg['order']: cfg['order'].insert(cfg['order'].index('files') + 1, k)
            elif k == 'gift' and 'plans' in cfg['order']: cfg['order'].insert(cfg['order'].index('plans'), k)
            else: cfg['order'].append(k)
    cfg['order'] = [k for k in cfg['order'] if k in cfg['items']]
    return cfg

def um_save(cfg): set_setting('menu_cfg', json.dumps(cfg, ensure_ascii=False))

def _um_is_builtin(k): return any(d[0] == k for d in UM_DEFAULTS)

def _um_custom_action(k):
    def run(message):
        it = um_cfg()['items'].get(k) or {}
        mk = types.InlineKeyboardMarkup().add(ColorButton('🔗 Open', 'primary', url=it['url'])) if it.get('url') else None
        bot.send_message(message.chat.id, it.get('text') or '…', reply_markup=mk, disable_web_page_preview=True)
    return run

def um_resolve(text):
    """-> callable for a live button, 'off' for a disabled/deleted one, None if not a menu button."""
    if not text: return None
    if text in UM_RESERVED: return BOTTOM_MENU_ACTIONS.get(text)
    cfg = um_cfg()
    for k, it in cfg['items'].items():
        names = {it['label']}
        if _um_is_builtin(k): names.add(next(d[1] for d in UM_DEFAULTS if d[0] == k))
        if text in names:
            if it.get('deleted') or not it.get('on', True): return 'off'
            return UM_ACTIONS[k] if _um_is_builtin(k) else _um_custom_action(k)
    return BOTTOM_MENU_ACTIONS.get(text)

def _um_edit(chat_id, msg_id, text, m, prefix=''):
    text = prefix + text
    if msg_id:
        try:
            bot.edit_message_text(text, chat_id, msg_id, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True); return
        except Exception as e:
            if "message is not modified" in str(e): return
    bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def _build_um_list():
    cfg = um_cfg()
    live = [(k, cfg['items'][k]) for k in cfg['order'] if not cfg['items'][k].get('deleted')]
    n_on = sum(1 for _k, it in live if it.get('on', True))
    n_del = sum(1 for it in cfg['items'].values() if it.get('deleted'))
    lines = ["🎛️ *USER MENU BUTTONS*", UI_LINE,
             f"🔘 Buttons  *{len(live)}*   🟢 {n_on} on   🔴 {len(live) - n_on} off   🗑️ {n_del} deleted", UI_LINE,
             "👇 Tap a button to manage it:"]
    m = types.InlineKeyboardMarkup(row_width=2)
    for k, it in live:
        m.add(ColorButton(f"{'🟢' if it.get('on', True) else '🔴'} {it['label']}"[:60], it.get('style', 'primary'), callback_data=f"um_open_{k}"))
    row = [ColorButton('➕ Add Button', 'success', callback_data='um_add')]
    if n_del: row.append(ColorButton(f'♻️ Restore ({n_del})', 'primary', callback_data='um_restore'))
    m.row(*row)
    m.row(ColorButton('🎨 Colour Pages', 'primary', callback_data='umc_menu'),
          ColorButton('👁️ Preview', 'primary', callback_data='um_prev'))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'success', callback_data='admin_panel'))
    lines += ["", "ℹ️ Users get changes the next time they open the bot (/start) or tap a switched-off button."]
    return "\n".join(lines), m

def um_menu_callback(call):
    bot.answer_callback_query(call.id)
    t, m = _build_um_list(); _um_edit(call.message.chat.id, call.message.message_id, t, m)

def _build_um_detail(k):
    cfg = um_cfg(); it = cfg['items'].get(k)
    if not it or it.get('deleted'): return None, None
    builtin = _um_is_builtin(k)
    pos = [x for x in cfg['order'] if not cfg['items'][x].get('deleted')].index(k) + 1
    if builtin: action = next(d[4] for d in UM_DEFAULTS if d[0] == k)
    else:
        action = "Replies with your custom message" + (" + link button" if it.get('url') else "")
    lines = [f"🎛️ *{_md(it['label'])}*", UI_LINE,
             f"🏷️ Label: *{_md(it['label'])}*",
             f"🎨 Colour: {UM_STYLE_NAME.get(it.get('style'), '🔵 Blue')}",
             f"👁️ Status: {'🟢 ON (visible to users)' if it.get('on', True) else '🔴 OFF (hidden from users)'}",
             f"📍 Position: *{pos}*",
             f"⚙️ Action: {action}"]
    if not builtin:
        lines.append(f"💬 Reply: {_md((it.get('text') or '')[:80])}")
        if it.get('url'): lines.append(f"🔗 Link: `{it['url']}`")
    lines += [UI_LINE, "👇 Choose what you want to do:"]
    m = types.InlineKeyboardMarkup(row_width=2)
    on = it.get('on', True)
    m.row(ColorButton('🔴 Turn OFF' if on else '🟢 Turn ON', 'danger' if on else 'success', callback_data=f"um_tg_{k}"),
          ColorButton('✏️ Edit Label', 'primary', callback_data=f"um_lbl_{k}"))
    m.row(ColorButton('🎨 Colour', 'primary', callback_data=f"um_col_{k}"),
          ColorButton('⬆️', 'primary', callback_data=f"um_up_{k}"), ColorButton('⬇️', 'primary', callback_data=f"um_dn_{k}"))
    if not builtin:
        m.row(ColorButton('💬 Edit Reply', 'primary', callback_data=f"um_txt_{k}"), ColorButton('🔗 Edit Link', 'primary', callback_data=f"um_lnk_{k}"))
    m.row(ColorButton('🗑️ Delete', 'danger', callback_data=f"um_delask_{k}"), ColorButton('⬅️ Back', 'success', callback_data='um_menu'))
    return "\n".join(lines), m

def _um_show(chat_id, k, msg_id=None, prefix=''):
    t, m = _build_um_detail(k)
    if t is None: t, m = _build_um_list()
    _um_edit(chat_id, msg_id, t, m, prefix)

def _um_key(call):
    return call.data.split('_', 2)[2]

def um_open_callback(call):
    bot.answer_callback_query(call.id); _um_show(call.message.chat.id, _um_key(call), call.message.message_id)

def um_toggle_callback(call):
    k = _um_key(call); cfg = um_cfg()
    if k not in cfg['items']: bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    it = cfg['items'][k]; it['on'] = not it.get('on', True); um_save(cfg)
    bot.answer_callback_query(call.id, "🟢 Button is now ON" if it['on'] else "🔴 Button is now OFF")
    _um_show(call.message.chat.id, k, call.message.message_id)

def um_color_callback(call):
    k = _um_key(call); cfg = um_cfg()
    if k not in cfg['items']: bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    it = cfg['items'][k]; cur = it.get('style', 'primary')
    it['style'] = UM_STYLES[(UM_STYLES.index(cur) + 1) % 3 if cur in UM_STYLES else 0]; um_save(cfg)
    bot.answer_callback_query(call.id, f"🎨 {UM_STYLE_NAME[it['style']]}")
    _um_show(call.message.chat.id, k, call.message.message_id)

def um_move_callback(call):
    k = call.data.split('_')[2]; up = call.data.startswith('um_up_'); cfg = um_cfg()
    vis = [x for x in cfg['order'] if not cfg['items'][x].get('deleted')]
    if k not in vis: bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    i = vis.index(k); j = i - 1 if up else i + 1
    if j < 0 or j >= len(vis):
        bot.answer_callback_query(call.id, "Already at the " + ("top." if up else "bottom.")); return
    a, b = cfg['order'].index(vis[i]), cfg['order'].index(vis[j])
    cfg['order'][a], cfg['order'][b] = cfg['order'][b], cfg['order'][a]; um_save(cfg)
    bot.answer_callback_query(call.id, "⬆️ Moved up" if up else "⬇️ Moved down")
    _um_show(call.message.chat.id, k, call.message.message_id)

def _um_prompt(call, what, handler, extra=''):
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id, what + "\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, handler, _um_key(call), call.message.chat.id, call.message.message_id)

def um_label_callback(call):
    _um_prompt(call, "✏️ Send the *new label* (max 24 characters, start with an emoji if you like).", process_um_label)

def _label_ok(cfg, text, k=None):
    if not text or len(text) > 24: return "Label must be 1–24 characters."
    if text in UM_RESERVED: return "That label is reserved."
    for kk, it in cfg['items'].items():
        if kk != k and not it.get('deleted') and text == it['label']: return "Another button already uses that label."
    return None

def process_um_label(message, k, chat_id, msg_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    cfg = um_cfg(); t = (message.text or '').strip(); err = _label_ok(cfg, t, k)
    if k not in cfg['items']: bot.reply_to(message, "❌ Button no longer exists."); return
    if err:
        pm = bot.reply_to(message, f"⚠️ {err}\nTry again or /cancel.")
        bot.register_next_step_handler(pm, process_um_label, k, chat_id, msg_id); return
    cfg['items'][k]['label'] = t; um_save(cfg)
    _um_show(message.chat.id, k, None, prefix="✅ Label updated.\n\n")

def um_text_callback(call):
    _um_prompt(call, "💬 Send the *reply text* users get when they tap this button (max 1000 characters).", process_um_text)

def process_um_text(message, k, chat_id, msg_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    cfg = um_cfg(); t = (message.text or '').strip()
    if not t or len(t) > 1000 or k not in cfg['items']:
        pm = bot.reply_to(message, "⚠️ Send text up to 1000 characters, or /cancel.")
        bot.register_next_step_handler(pm, process_um_text, k, chat_id, msg_id); return
    cfg['items'][k]['text'] = t; um_save(cfg)
    _um_show(message.chat.id, k, None, prefix="✅ Reply updated.\n\n")

def um_link_callback(call):
    _um_prompt(call, "🔗 Send a *link* (`@username`, `t.me/...` or `https://...`) to show as a button under the reply, or `-` to remove it.", process_um_link)

def process_um_link(message, k, chat_id, msg_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    cfg = um_cfg(); t = (message.text or '').strip()
    if k not in cfg['items']: bot.reply_to(message, "❌ Button no longer exists."); return
    try: url = '' if t == '-' else _norm_link(t)
    except ValueError as e:
        pm = bot.reply_to(message, f"⚠️ {e}\nTry again or /cancel.")
        bot.register_next_step_handler(pm, process_um_link, k, chat_id, msg_id); return
    cfg['items'][k]['url'] = url; um_save(cfg)
    _um_show(message.chat.id, k, None, prefix="✅ Link updated.\n\n")

def um_delask_callback(call):
    k = _um_key(call); cfg = um_cfg(); it = cfg['items'].get(k)
    if not it or it.get('deleted'): bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    bot.answer_callback_query(call.id)
    note = "You can bring it back with ♻️ Restore." if _um_is_builtin(k) else "This custom button is removed for good."
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✅ Yes, Delete', 'danger', callback_data=f"um_delok_{k}"), ColorButton('❌ No, Keep', 'success', callback_data=f"um_open_{k}"))
    _um_edit(call.message.chat.id, call.message.message_id, f"🗑️ *Delete {_md(it['label'])}?*\n{UI_LINE}\nIt disappears from every user's menu.\n{note}", m)

def um_delok_callback(call):
    k = _um_key(call); cfg = um_cfg()
    if k not in cfg['items']: bot.answer_callback_query(call.id, "❌ Not found.", show_alert=True); return
    if _um_is_builtin(k): cfg['items'][k]['deleted'] = True
    else: cfg['items'].pop(k, None)
    um_save(cfg); bot.answer_callback_query(call.id, "🗑️ Button deleted.")
    t, m = _build_um_list(); _um_edit(call.message.chat.id, call.message.message_id, t, m)

def um_restore_callback(call):
    cfg = um_cfg(); gone = [(k, it) for k, it in cfg['items'].items() if it.get('deleted')]
    if not gone: bot.answer_callback_query(call.id, "Nothing to restore."); um_menu_callback(call); return
    bot.answer_callback_query(call.id)
    m = types.InlineKeyboardMarkup(row_width=1)
    for k, it in gone: m.add(ColorButton(f"♻️ {it['label']}", 'success', callback_data=f"um_rst_{k}"))
    m.row(ColorButton('⬅️ Back', 'primary', callback_data='um_menu'))
    _um_edit(call.message.chat.id, call.message.message_id, "♻️ *Restore a deleted button*\n" + UI_LINE + "\nTap one to bring it back:", m)

def um_rst_callback(call):
    k = _um_key(call); cfg = um_cfg()
    if k in cfg['items']: cfg['items'][k]['deleted'] = False; um_save(cfg)
    bot.answer_callback_query(call.id, "♻️ Restored.")
    t, m = _build_um_list(); _um_edit(call.message.chat.id, call.message.message_id, t, m)

def _build_umc():
    cfg = um_cfg()
    live = [it for it in cfg['items'].values() if not it.get('deleted')]
    cnt = {st: sum(1 for it in live if it.get('style', 'primary') == st) for st in UM_STYLES}
    lines = ["🎨 *COLOUR PAGES*", UI_LINE, "🎛️ User menu buttons",
             f"Now: 🔵 {cnt['primary']}   🟢 {cnt['success']}   🔴 {cnt['danger']}", UI_LINE,
             "👇 Pick one colour for *all* user menu buttons:"]
    ov = _all_color()
    if ov:
        lines += ["", f"⚠️ _Global override is ON ({_ABC_NAME[ov]}) — it wins until you choose Default Mix in Admin Panel → All Button Colour._"]
    m = types.InlineKeyboardMarkup(row_width=3)
    m.row(ColorButton('🔵 Blue', 'primary', callback_data='umc_set_primary'),
          ColorButton('🟢 Green', 'success', callback_data='umc_set_success'),
          ColorButton('🔴 Red', 'danger', callback_data='umc_set_danger'))
    m.row(ColorButton('🔀 Default Mix', 'primary', callback_data='umc_set_mix'))
    m.row(ColorButton('⬅️ Back', 'success', callback_data='um_menu'))
    return "\n".join(lines), m

def umc_menu_callback(call):
    bot.answer_callback_query(call.id)
    t, m = _build_umc(); _um_edit(call.message.chat.id, call.message.message_id, t, m)

def umc_set_callback(call):
    mode = call.data.split('_', 2)[2]
    cfg = um_cfg()
    if mode == 'mix':
        defaults = {d[0]: d[2] for d in UM_DEFAULTS}
        for k, it in cfg['items'].items(): it['style'] = defaults.get(k, 'primary')
        note = "🔀 Default colours restored"
    elif mode in UM_STYLES:
        for it in cfg['items'].values(): it['style'] = mode
        note = f"🎨 All user menu buttons → {UM_STYLE_NAME[mode]}"
    else:
        bot.answer_callback_query(call.id, "❌ Invalid colour.", show_alert=True); return
    um_save(cfg)
    bot.answer_callback_query(call.id, note)
    t, m = _build_umc(); _um_edit(call.message.chat.id, call.message.message_id, t, m)
    try: bot.send_message(call.message.chat.id, "👁️ Preview — new user menu:", reply_markup=create_reply_keyboard(call.from_user.id))
    except Exception as e: logger.error(f"umc_set preview failed: {e}")

def um_prev_callback(call):
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, "👁️ Preview — this is the menu users see:", reply_markup=create_reply_keyboard(call.from_user.id))

def um_add_callback(call):
    bot.answer_callback_query(call.id)
    pm = bot.send_message(call.message.chat.id, "➕ *Add Button*\nStep 1/2 — send the *label* (max 24 characters).\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_um_add_label)

def process_um_add_label(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    cfg = um_cfg(); t = (message.text or '').strip(); err = _label_ok(cfg, t)
    if err:
        pm = bot.reply_to(message, f"⚠️ {err}\nTry again or /cancel.")
        bot.register_next_step_handler(pm, process_um_add_label); return
    pm = bot.send_message(message.chat.id, "Step 2/2 — send the *reply text* users get when they tap it.\n\n/cancel to go back.", parse_mode='Markdown')
    bot.register_next_step_handler(pm, process_um_add_text, t)

def process_um_add_text(message, label):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    t = (message.text or '').strip()
    if not t or len(t) > 1000:
        pm = bot.reply_to(message, "⚠️ Send text up to 1000 characters, or /cancel.")
        bot.register_next_step_handler(pm, process_um_add_text, label); return
    cfg = um_cfg(); k = f"c{cfg['next']}"; cfg['next'] += 1
    cfg['items'][k] = {'label': label, 'style': 'primary', 'wide': False, 'on': True, 'text': t, 'url': ''}
    cfg['order'].append(k); um_save(cfg)
    _um_show(message.chat.id, k, None, prefix="✅ Button added. Use 🔗 Edit Link to attach a link.\n\n")

# ---------- 📢 BROADCAST WIZARD ----------
bc_drafts = {}   # admin_id -> draft
_BC_COLORS = {'blue': 'primary', 'green': 'success', 'red': 'danger', 'plain': None, 'auto': 'auto'}
_BC_COLOR_LABEL = {'blue': '🔵 Blue', 'green': '🟢 Green', 'red': '🔴 Red', 'auto': '🔄 Auto', 'plain': '⚪ Plain'}
_BC_KIND_LABEL = {'text': '📝 Text', 'photo': '🖼️ Image', 'video': '🎬 Video'}

def _bc_put(chat_id, msg_id, text, m):
    if msg_id:
        try:
            bot.edit_message_text(text, chat_id, msg_id, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True); return msg_id
        except Exception as e:
            if "message is not modified" in str(e): return msg_id
    return bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True).message_id

def _bc_start(chat_id, admin_id, msg_id=None):
    if admin_id not in admin_ids: return
    bc_drafts[admin_id] = {'target': None, 'kind': None, 'text': None, 'file_id': None, 'caption': None, 'color': 'auto', 'rows': []}
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('👥 All Users', 'primary', callback_data='bc_all'), ColorButton('👤 Single User', 'success', callback_data='bc_single'))
    m.row(ColorButton('❌ Cancel', 'danger', callback_data='bc_cancel'))
    _bc_put(chat_id, msg_id, "📢 *Broadcast Message*\n\nWho do you want to send this message to?", m)

def _bc_step2(chat_id, admin_id, msg_id=None, prefix=''):
    d = bc_drafts[admin_id]
    who = "*all active users*" if d['target'] == 'all' else f"user `{d['target']}`"
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('📝 Text', 'primary', callback_data='bc_kind_text'), ColorButton('🖼️ Image', 'success', callback_data='bc_kind_photo'))
    m.row(ColorButton('🎬 Video', 'success', callback_data='bc_kind_video'))
    m.row(ColorButton('❌ Cancel', 'danger', callback_data='bc_cancel'))
    _bc_put(chat_id, msg_id, prefix + f"📢 *Broadcast Message*\n\nWhat do you want to send to {who}?", m)

def _bc_step3_markup(d):
    m = types.InlineKeyboardMarkup(row_width=3)
    def cb(name, style):
        return ColorButton(("✅ " if d['color'] == name else "") + _BC_COLOR_LABEL[name], style, callback_data=f"bc_col_{name}")
    m.row(cb('blue', 'primary'), cb('green', 'success'), cb('red', 'danger'))
    m.row(cb('auto', None), cb('plain', None))
    m.row(ColorButton('⏭️ Skip', 'primary', callback_data='bc_skip'), ColorButton('❌ Cancel', 'danger', callback_data='bc_cancel'))
    return m

def _bc_step3_text(d):
    return ("🔗 *Add Buttons* _(optional)_\n\n"
            "1️⃣ *One button per line*\n`Visit Store | https://t.me/yourbot`\n\n"
            "2️⃣ *Two buttons in a row* (join with &&)\n`Channel | https://t.me/chan && Support | https://t.me/sup`\n\n"
            "3️⃣ *Custom colour* (add at the end)\n`Visit Store | https://t.me/yourbot | green`\n_blue · green · red · auto · plain_\n\n"
            f"🎯 *Default colour:* {_BC_COLOR_LABEL[d['color']]}\n_Pick a colour below, then send your buttons (max 10) or tap Skip._")

def parse_bc_buttons(text, default):
    rows, n = [], 0
    lines = [l for l in (text or '').splitlines() if l.strip()]
    for no, line in enumerate(lines, 1):
        row = []
        for part in line.split('&&'):
            bits = [b.strip() for b in part.split('|')]
            if len(bits) < 2 or not bits[0]: raise ValueError(f"Line {no}: use `Label | link`.")
            if len(bits[0]) > 40: raise ValueError(f"Line {no}: label is too long (max 40).")
            try: url = _norm_link(bits[1])
            except ValueError as e: raise ValueError(f"Line {no}: {e}")
            col = default
            if len(bits) >= 3 and bits[2]:
                col = bits[2].lower()
                if col not in _BC_COLORS: raise ValueError(f"Line {no}: colour must be blue, green, red, auto or plain.")
            row.append({'label': bits[0], 'url': url, 'color': col}); n += 1
        if len(row) > 2: raise ValueError(f"Line {no}: max 2 buttons per row.")
        rows.append(row)
    if n == 0: raise ValueError("No buttons found.")
    if n > 10: raise ValueError("Max 10 buttons.")
    return rows

def _bc_markup(d):
    if not d.get('rows'): return None
    m = types.InlineKeyboardMarkup(); i = 0
    for row in d['rows']:
        btns = []
        for b in row:
            st = _BC_COLORS.get(b['color'])
            if st == 'auto': st = ('primary', 'success')[i % 2]
            btns.append(ColorButton(b['label'], st, url=b['url'])); i += 1
        m.row(*btns)
    return m

def _bc_send_one(uid, d, markup):
    cap = d.get('caption')
    if d['kind'] == 'text':
        bot.send_message(uid, d['text'], parse_mode='Markdown', reply_markup=markup, disable_web_page_preview=True)
    elif d['kind'] == 'photo':
        bot.send_photo(uid, d['file_id'], caption=cap, parse_mode='Markdown' if cap else None, reply_markup=markup)
    elif d['kind'] == 'video':
        bot.send_video(uid, d['file_id'], caption=cap, parse_mode='Markdown' if cap else None, reply_markup=markup)

def _bc_abort(message):
    if _step_abort(message):
        bc_drafts.pop(message.from_user.id, None); return True
    return False

def _bc_step3(chat_id, admin_id):
    d = bc_drafts[admin_id]
    sent = bot.send_message(chat_id, _bc_step3_text(d), reply_markup=_bc_step3_markup(d), parse_mode='Markdown')
    bot.register_next_step_handler(sent, process_bc_buttons)

def _bc_confirm(chat_id, admin_id):
    d = bc_drafts.get(admin_id)
    if not d: return
    try:
        _bc_send_one(chat_id, d, _bc_markup(d))      # exact preview (also proves Telegram accepts the formatting)
    except Exception as e:
        _bc_step2(chat_id, admin_id, None, prefix=f"⚠️ Telegram rejected that message ({e}).\nCheck your formatting (`*`, `_`, backticks) and send it again.\n\n"); return
    n = len(active_users) if d['target'] == 'all' else 1
    nb = sum(len(r) for r in d['rows'])
    who = f"All active users (*{n}*)" if d['target'] == 'all' else f"User `{d['target']}`"
    text = "\n".join(["📢 *Ready to broadcast*", UI_LINE, f"🎯 Target: {who}", f"📦 Type: {_BC_KIND_LABEL[d['kind']]}",
                      f"🔘 Buttons: *{nb}*", UI_LINE, "The message above is exactly what they will receive."])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🚀 Send Now', 'success', callback_data='bc_send'), ColorButton('❌ Cancel', 'danger', callback_data='bc_cancel'))
    bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown')

def process_bc_user(message):
    uid = message.from_user.id
    if uid not in admin_ids or uid not in bc_drafts: return
    if _bc_abort(message): return
    try:
        t = int((message.text or '').strip())
        if t <= 0: raise ValueError
    except ValueError:
        pm = bot.reply_to(message, "⚠️ Send a numeric User ID, or /cancel.")
        bot.register_next_step_handler(pm, process_bc_user); return
    bc_drafts[uid]['target'] = t
    _bc_step2(message.chat.id, uid)

def process_bc_content(message, kind):
    uid = message.from_user.id
    d = bc_drafts.get(uid)
    if uid not in admin_ids or not d: return
    if _bc_abort(message): return
    ok = False
    if kind == 'text' and message.text and len(message.text) <= 3800:
        d.update(kind='text', text=message.text, file_id=None, caption=None); ok = True
    elif kind == 'photo' and message.photo and len(message.caption or '') <= 1000:
        d.update(kind='photo', text=None, file_id=message.photo[-1].file_id, caption=message.caption); ok = True
    elif kind == 'video' and message.video and len(message.caption or '') <= 1000:
        d.update(kind='video', text=None, file_id=message.video.file_id, caption=message.caption); ok = True
    if not ok:
        hint = {'text': "text (max 3800 characters)", 'photo': "an image (caption max 1000)", 'video': "a video (caption max 1000)"}[kind]
        pm = bot.reply_to(message, f"⚠️ Please send {hint}, or /cancel.")
        bot.register_next_step_handler(pm, process_bc_content, kind); return
    _bc_step3(message.chat.id, uid)

def process_bc_buttons(message):
    uid = message.from_user.id
    d = bc_drafts.get(uid)
    if uid not in admin_ids or not d: return
    if _bc_abort(message): return
    try: d['rows'] = parse_bc_buttons(message.text, d['color'])
    except ValueError as e:
        pm = bot.reply_to(message, f"⚠️ {e}\nSend your buttons again, tap Skip, or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_bc_buttons); return
    _bc_confirm(message.chat.id, uid)

def execute_broadcast_v2(d, admin_chat_id):
    targets = list(active_users) if d['target'] == 'all' else [d['target']]
    markup = _bc_markup(d)
    sent = failed = blocked = 0; t0 = time.time()
    for i, u in enumerate(targets):
        try:
            _bc_send_one(u, d, markup); sent += 1
        except telebot.apihelper.ApiTelegramException as e:
            err = str(e).lower()
            if any(s in err for s in ["bot was blocked", "user is deactivated", "chat not found", "kicked from", "restricted"]): blocked += 1
            elif "flood control" in err or "too many requests" in err:
                wait = 5; mt = re.search(r"retry after (\d+)", err)
                if mt: wait = int(mt.group(1)) + 1
                time.sleep(wait)
                try: _bc_send_one(u, d, markup); sent += 1
                except Exception: failed += 1
            else: logger.error(f"Broadcast failed to {u}: {e}"); failed += 1
        except Exception as e: logger.error(f"Broadcast error to {u}: {e}"); failed += 1
        if (i + 1) % 25 == 0 and i < len(targets) - 1: time.sleep(1.5)
        elif i % 5 == 0: time.sleep(0.2)
    res = (f"📢 *Broadcast Complete!*\n{UI_LINE}\n✅ Sent: *{sent}*\n❌ Failed: *{failed}*\n🚫 Blocked/Inactive: *{blocked}*\n"
           f"👥 Targets: *{len(targets)}*\n⏱️ Duration: *{round(time.time() - t0, 1)}s*")
    try: bot.send_message(admin_chat_id, res, parse_mode='Markdown')
    except Exception as e: logger.error(f"Failed to send broadcast result: {e}")

def bc_callback(call):
    uid, chat_id, mid, data = call.from_user.id, call.message.chat.id, call.message.message_id, call.data
    if data == 'bc_cancel':
        bc_drafts.pop(uid, None); bot.clear_step_handler_by_chat_id(chat_id)
        bot.answer_callback_query(call.id, "❌ Cancelled.")
        _bc_put(chat_id, mid, "❌ Broadcast cancelled.", None); return
    d = bc_drafts.get(uid)
    if not d:
        bot.answer_callback_query(call.id, "⌛ Session expired. Start the broadcast again.", show_alert=True); return
    if data == 'bc_all':
        d['target'] = 'all'; bot.answer_callback_query(call.id); _bc_step2(chat_id, uid, mid)
    elif data == 'bc_single':
        bot.answer_callback_query(call.id)
        pm = bot.send_message(chat_id, "👤 Send the *User ID* to message.\n\n/cancel to abort.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_bc_user)
    elif data.startswith('bc_kind_'):
        kind = data.split('_')[2]
        if kind not in _BC_KIND_LABEL or not d['target']: bot.answer_callback_query(call.id); return
        bot.answer_callback_query(call.id)
        what = {'text': "📝 Send the *text* (Markdown supported).", 'photo': "🖼️ Send the *image* (add a caption if you want).", 'video': "🎬 Send the *video* (add a caption if you want)."}[kind]
        pm = bot.send_message(chat_id, what + "\n\n/cancel to abort.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_bc_content, kind)
    elif data.startswith('bc_col_'):
        c = data.split('_')[2]
        if c in _BC_COLORS: d['color'] = c
        bot.answer_callback_query(call.id)
        try: bot.edit_message_text(_bc_step3_text(d), chat_id, mid, reply_markup=_bc_step3_markup(d), parse_mode='Markdown')
        except Exception as e:
            if "message is not modified" not in str(e): logger.error(f"bc colour edit: {e}")
    elif data == 'bc_skip':
        bot.answer_callback_query(call.id); bot.clear_step_handler_by_chat_id(chat_id)
        d['rows'] = []; _bc_confirm(chat_id, uid)
    elif data == 'bc_send':
        if not d.get('kind'): bot.answer_callback_query(call.id, "Nothing to send.", show_alert=True); return
        bc_drafts.pop(uid, None)
        bot.answer_callback_query(call.id, "🚀 Starting broadcast...")
        n = len(active_users) if d['target'] == 'all' else 1
        _bc_put(chat_id, mid, f"📢 Broadcasting to *{n}* user(s)…", None)
        threading.Thread(target=execute_broadcast_v2, args=(d, chat_id), daemon=True).start()
    else:
        bot.answer_callback_query(call.id)

def get_balance(uid):
    r = _db('SELECT balance FROM balances WHERE user_id=?', (uid,), fetch='one')
    return round(r[0], 2) if r else 0.0

def change_balance(uid, delta):
    """Atomic add/deduct. Returns the new balance, or None if a deduction exceeds the balance."""
    delta = round(float(delta), 2)
    with DB_LOCK:
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('INSERT OR IGNORE INTO balances (user_id, balance) VALUES (?, 0)', (uid,))
            if delta < 0:
                c.execute('UPDATE balances SET balance=ROUND(balance+?,2) WHERE user_id=? AND balance>=?', (delta, uid, -delta - 1e-6))
            else:
                c.execute('UPDATE balances SET balance=ROUND(balance+?,2) WHERE user_id=?', (delta, uid))
            ok = c.rowcount > 0
            conn.commit()
            c.execute('SELECT balance FROM balances WHERE user_id=?', (uid,))
            bal = round(c.fetchone()[0], 2)
            return bal if ok else None
        finally: conn.close()

def parse_amount(text):
    t = re.sub(r'[,\s]|bdt|taka|tk|৳', '', (text or '').lower())
    try: v = round(float(t), 2)
    except ValueError: return None
    return v if v > 0 else None

def is_member(uid):
    sub = user_subscriptions.get(uid)
    return bool(sub and sub.get('expiry') and sub['expiry'] > datetime.now())

def member_price(uid, p):
    """Plan price for this user, with the plan's member discount applied if they have an active plan."""
    amt = plan_amount(p) if p else None
    if amt is None: return None
    d = (p.get('discount') or 0)
    if d > 0 and is_member(uid): amt = round(amt * (100 - d) / 100.0, 2)
    return amt

def plan_amount(p):
    m = re.search(r'\d+(?:\.\d+)?', str(p.get('price') or ''))
    return float(m.group()) if m else None

def _step_abort(message):
    """True if the user cancelled / tapped another menu button while we waited for input."""
    t = (message.text or '').strip()
    if t.lower() == '/cancel':
        bot.reply_to(message, "❌ Cancelled."); return True
    _act = um_resolve(t)
    if _act is not None:
        if _act == 'off': bot.reply_to(message, "⛔ This button is currently unavailable.")
        else: _act(message)
        return True
    return False

# ---------- 🎁 Gift Codes ----------
import secrets as _secrets
GIFT_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # no 0/O/1/I -> easy to read & type
GIFT_MAX_USES = 100000
_gift_fail = {}   # user_id -> timestamps of recent wrong codes (brute-force guard)

def init_gift_db():
    _db('''CREATE TABLE IF NOT EXISTS gift_codes
           (code TEXT PRIMARY KEY, kind TEXT, amount REAL DEFAULT 0, plan_id INTEGER,
            max_uses INTEGER DEFAULT 1, used INTEGER DEFAULT 0, created_by INTEGER,
            created TEXT, active INTEGER DEFAULT 1)''', commit=True)
    _db('CREATE TABLE IF NOT EXISTS gift_redeems (code TEXT, user_id INTEGER, at TEXT, PRIMARY KEY (code, user_id))', commit=True)
init_gift_db()

def _gift_make(kind, amount, plan_id, uses, admin_id):
    """Create a unique code. Returns the code string or None."""
    for _ in range(10):
        code = 'GIFT-' + ''.join(_secrets.choice(GIFT_ALPHABET) for _ in range(4)) + '-' + ''.join(_secrets.choice(GIFT_ALPHABET) for _ in range(4))
        try:
            _db('INSERT INTO gift_codes (code, kind, amount, plan_id, max_uses, used, created_by, created, active) VALUES (?,?,?,?,?,0,?,?,1)',
                (code, kind, amount, plan_id, uses, admin_id, datetime.now().isoformat()), commit=True)
            return code
        except sqlite3.IntegrityError: continue
    return None

def _gift_reward_text(kind, amount, plan_id):
    if kind == 'balance': return f"💰 {_hx(money(amount))} balance"
    p = get_plan_db(plan_id, include_off=True)
    if not p: return "💎 Plan (deleted)"
    return f"💎 {_hx(_pname(p['name']))} · {p['days']}d · {_hx(fmt_file_limit(p['file_limit']))} files"

def _gift_edit(call, text, m):
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e): bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='HTML')

def _gift_menu_view():
    tot, act, red = _db("SELECT COUNT(*), COALESCE(SUM(CASE WHEN active=1 AND used<max_uses THEN 1 ELSE 0 END),0), COALESCE(SUM(used),0) FROM gift_codes", fetch='one')
    text = "\n".join(["🎁 <b>GIFT CODES</b>", UI_LINE,
                      f"🎟️ Total › <b>{tot}</b>", f"🟢 Active › <b>{act}</b>", f"✅ Redeemed › <b>{red}</b>",
                      UI_LINE, "👇 <i>Choose a code type</i>"])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('💰 Balance Code', 'success', callback_data='gift_new_bal'),
          ColorButton('💎 Plan Code', 'primary', callback_data='gift_new_plan'))
    m.row(ColorButton('📋 Recent Codes', 'primary', callback_data='gift_list'))
    m.row(ColorButton('🔙 Back to Admin', 'success', callback_data='admin_panel'))
    return text, m

def _gift_done_card(code, kind, amount, plan_id, uses):
    return "\n".join(["🎉 <b>GIFT CODE CREATED</b>", UI_LINE,
                      f"🎟️ Code › <code>{code}</code>",
                      f"🎁 Reward › {_gift_reward_text(kind, amount, plan_id)}",
                      f"👥 Uses › <b>{uses}</b>", UI_LINE, "📋 <i>Tap the code to copy it</i>"])

def _gift_back_markup():
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('➕ Another', 'success', callback_data='gift_menu'), ColorButton('📋 Recent', 'primary', callback_data='gift_list'))
    return m

def _gift_list_view():
    rows = _db('SELECT code, kind, amount, plan_id, max_uses, used, active FROM gift_codes ORDER BY created DESC LIMIT 10', fetch='all')
    lines = ["📋 <b>RECENT GIFT CODES</b>", UI_LINE]
    m = types.InlineKeyboardMarkup(row_width=1)
    if not rows: lines.append("📭 No codes yet.")
    for code, kind, amount, pid, mx, used, active in rows:
        live = bool(active) and used < mx
        icon = '🟢' if live else ('⛔' if not active else '✅')
        lines.append(f"{icon} <code>{code}</code>\n   {_gift_reward_text(kind, amount, pid)} · {used}/{mx}")
        if live: m.row(ColorButton(f'🗑️ Disable {code}', 'danger', callback_data=f'gift_del_{code}'))
    lines += [UI_LINE, "🟢 active  ✅ fully used  ⛔ disabled"]
    m.row(ColorButton('🔄 Refresh', 'primary', callback_data='gift_list'), ColorButton('🔙 Back', 'success', callback_data='gift_menu'))
    return "\n".join(lines), m

def gift_dispatch(call):
    data = call.data
    if data == 'gift_redeem': _inline_open(call, _logic_redeem); return          # users
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin permissions required.", show_alert=True); return
    if data == 'gift_menu':
        bot.answer_callback_query(call.id); t, m = _gift_menu_view(); _gift_edit(call, t, m)
    elif data == 'gift_list':
        bot.answer_callback_query(call.id); t, m = _gift_list_view(); _gift_edit(call, t, m)
    elif data == 'gift_new_bal':
        bot.answer_callback_query(call.id)
        pm = bot.send_message(call.message.chat.id, "💰 <b>Balance Gift Code</b>\n\nSend: <code>Amount | Uses</code>\nUses is optional (default 1).\nExample: <code>50 | 10</code>\n\n/cancel to abort.", parse_mode='HTML')
        bot.register_next_step_handler(pm, process_gift_balance)
    elif data == 'gift_new_plan':
        plans = get_plans_db()[:20]
        if not plans:
            bot.answer_callback_query(call.id, "📭 Create a plan first.", show_alert=True); return
        bot.answer_callback_query(call.id)
        m = types.InlineKeyboardMarkup(row_width=1)
        for p in plans:
            m.row(ColorButton(f"💎 {_pname(p['name'])} · {p['days']}d · {fmt_file_limit(p['file_limit'])} files"[:60], 'primary', callback_data=f"gift_pl_{p['id']}"))
        m.row(ColorButton('🔙 Back', 'success', callback_data='gift_menu'))
        _gift_edit(call, "💎 <b>Plan Gift Code</b>\n" + UI_LINE + "\n👇 <i>Pick the plan this code activates</i>", m)
    elif data.startswith('gift_pl_'):
        try: pid = int(data.split('_', 2)[2])
        except (ValueError, IndexError): bot.answer_callback_query(call.id, "Invalid.", show_alert=True); return
        if not get_plan_db(pid, include_off=True): bot.answer_callback_query(call.id, "❌ Plan not found.", show_alert=True); return
        bot.answer_callback_query(call.id)
        pm = bot.send_message(call.message.chat.id, "👥 <b>How many users can redeem it?</b>\n\nSend a number (1 – 100000).\n\n/cancel to abort.", parse_mode='HTML')
        bot.register_next_step_handler(pm, process_gift_plan_uses, pid)
    elif data.startswith('gift_del_'):
        _db('UPDATE gift_codes SET active=0 WHERE code=?', (data[len('gift_del_'):],), commit=True)
        bot.answer_callback_query(call.id, "⛔ Code disabled.")
        t, m = _gift_list_view(); _gift_edit(call, t, m)
    else: bot.answer_callback_query(call.id)

def process_gift_balance(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    try:
        parts = [x for x in re.split(r'[|\s]+', (message.text or '').strip()) if x]
        amt = parse_amount(parts[0]); uses = int(parts[1]) if len(parts) > 1 else 1
        if amt is None or amt > MAX_DEPOSIT or not (1 <= uses <= GIFT_MAX_USES): raise ValueError
    except (ValueError, IndexError):
        msg = bot.reply_to(message, "⚠️ Format: <code>Amount | Uses</code> (e.g. <code>50 | 10</code>) or /cancel.", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_gift_balance); return
    code = _gift_make('balance', amt, None, uses, message.from_user.id)
    if not code: bot.reply_to(message, "❌ Could not create the code. Try again."); return
    bot.reply_to(message, _gift_done_card(code, 'balance', amt, None, uses), reply_markup=_gift_back_markup(), parse_mode='HTML')

def process_gift_plan_uses(message, pid):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    try:
        uses = int((message.text or '').strip())
        if not (1 <= uses <= GIFT_MAX_USES): raise ValueError
    except ValueError:
        msg = bot.reply_to(message, "⚠️ Send a number between 1 and 100000, or /cancel.")
        bot.register_next_step_handler(msg, process_gift_plan_uses, pid); return
    if not get_plan_db(pid, include_off=True): bot.reply_to(message, "❌ That plan no longer exists."); return
    code = _gift_make('plan', 0, pid, uses, message.from_user.id)
    if not code: bot.reply_to(message, "❌ Could not create the code. Try again."); return
    bot.reply_to(message, _gift_done_card(code, 'plan', 0, pid, uses), reply_markup=_gift_back_markup(), parse_mode='HTML')

def _gift_redeem(uid, code):
    """-> (ok, html_text, allow_retry)"""
    now = time.time()
    fails = [t for t in _gift_fail.get(uid, []) if now - t < 600]; _gift_fail[uid] = fails
    if len(fails) >= 5: return False, "⏳ Too many wrong attempts.\nPlease try again in a few minutes.", False
    code = re.sub(r'\s+', '', code or '').upper()
    row = _db('SELECT kind, amount, plan_id, max_uses, used, active FROM gift_codes WHERE code=?', (code,), fetch='one') if code else None
    if not row:
        _gift_fail[uid].append(now); return False, "❌ <b>Invalid gift code.</b>\nCheck it and send again.", True
    kind, amount, pid, mx, used, active = row
    if not active: return False, "⛔ This gift code has been disabled.", False
    if used >= mx: return False, "😕 This gift code has already been fully redeemed.", False
    if _db('SELECT 1 FROM gift_redeems WHERE code=? AND user_id=?', (code, uid), fetch='one'):
        return False, "⚠️ You have already redeemed this code.", False
    plan = None
    if kind == 'plan':
        plan = get_plan_db(pid, include_off=True)
        if not plan: return False, "❌ The plan for this code no longer exists.", False
    with DB_LOCK:   # atomic claim: one use, once per user
        conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        try:
            c = conn.cursor()
            c.execute('UPDATE gift_codes SET used=used+1 WHERE code=? AND active=1 AND used<max_uses', (code,))
            if c.rowcount == 0:
                conn.rollback(); return False, "😕 This gift code has already been fully redeemed.", False
            c.execute('INSERT INTO gift_redeems (code, user_id, at) VALUES (?,?,?)', (code, uid, datetime.now().isoformat()))
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback(); return False, "⚠️ You have already redeemed this code.", False
        finally: conn.close()
    _gift_fail.pop(uid, None)
    if kind == 'balance':
        nb = change_balance(uid, amount)
        return True, "\n".join(["🎉 <b>GIFT REDEEMED</b>", UI_LINE, f"💰 Added › <b>{_hx(money(amount))}</b>",
                                f"💳 Balance › <b>{_hx(money(nb))}</b>", UI_LINE, "✨ Enjoy your gift!"]), False
    exp = activate_plan_for(uid, plan)
    return True, "\n".join(["🎉 <b>GIFT REDEEMED</b>", UI_LINE, f"💎 Plan › <b>{_hx(_pname(plan['name']))}</b>",
                            f"⏳ Valid until › <b>{exp:%Y-%m-%d}</b>", f"🤖 Bot limit › <b>{_hx(fmt_file_limit(plan['file_limit']))}</b>",
                            UI_LINE, "✨ Enjoy your gift!"]), False

def _gift_after_markup():
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('💎 Plans', 'primary', callback_data='plans_open'), ColorButton('👤 My Profile', 'success', callback_data='prof_open'))
    return m

def _gift_reply_redeem(message, code):
    ok, text, retry = _gift_redeem(message.from_user.id, code)
    msg = bot.reply_to(message, text, reply_markup=_gift_after_markup(), parse_mode='HTML')
    if retry: bot.register_next_step_handler(msg, process_redeem)

def _logic_redeem(message):
    pm = bot.send_message(message.chat.id, "\n".join(["🎁 <b>REDEEM GIFT CODE</b>", UI_LINE,
                          "✍️ Send your gift code now", "Example › <code>GIFT-AB12-CD34</code>", UI_LINE, "❌ <i>/cancel to abort</i>"]),
                          reply_markup=_gift_after_markup(), parse_mode='HTML')
    bot.register_next_step_handler(pm, process_redeem)

def process_redeem(message):
    if _step_abort(message): return
    _gift_reply_redeem(message, message.text or '')

# ---------- User: 💎 Plans ----------
def _logic_plans_store(message):
    uid, chat_id = message.from_user.id, message.chat.id
    plans = get_plans_db()[:30]
    bot.send_message(chat_id, (f"💎 *PREMIUM HOSTING PLANS*\n{UI_LINE}\n"
                               f"💰 Current Balance: *{money(get_balance(uid))}*\n"
                               f"🛡️ Secure • Fast • Reliable Hosting\n{UI_LINE}"), parse_mode='Markdown')
    if not plans:
        bot.send_message(chat_id, "📭 No plans available yet. Please check back soon."); return
    for i, p in enumerate(plans, 1):
        amt = member_price(uid, p); base = plan_amount(p)
        price_line = f"💰 Price: *{money(amt) if amt is not None else _md(p['price'])}*"
        if amt is not None and base is not None and amt < base: price_line += f" (was {money(base)})"
        extra = []
        if p.get('description'): extra.append(f"📝 {_md(p['description'])}")
        if p.get('discount'):
            extra.append(f"🎁 Member Discount: *{p['discount']}% off*" + (" ✅ applied" if is_member(uid) else " (for active members)"))
        card = "\n".join([f"💎 *PLAN {i}*", UI_LINE, f"*{_md(p['name'])}*", price_line,
                          f"⏳ Duration: *{p['days']} days*", f"🤖 Bot Limit: *{fmt_file_limit(p['file_limit'])}*"] + extra +
                         ["⚡ Status: Available", UI_LINE, "🛒 Ready to activate this plan?"])
        m = types.InlineKeyboardMarkup()
        if amt is not None: m.row(ColorButton(f"🛒 BUY PLAN • {money(amt)}", ('success', 'primary', 'danger')[(i - 1) % 3], callback_data=f"pbuy_{p['id']}"))
        bot.send_message(chat_id, card, reply_markup=m, parse_mode='Markdown')
        time.sleep(0.05)
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🎁 Redeem Gift Code', 'success', callback_data='gift_redeem'))
    m.row(ColorButton('💳 Deposit', 'success', callback_data='dep_open'), ColorButton('👤 My Profile', 'primary', callback_data='prof_open'))
    bot.send_message(chat_id, "\n".join(["💎 <b>CHOOSE YOUR PLAN</b>", UI_LINE,
                                         "✨ Pick a plan above to activate",
                                         "💳 Paid from your bot balance", UI_LINE,
                                         "👇 <i>Quick actions</i>"]), reply_markup=m, parse_mode='HTML')

_buy_inflight = set()

def activate_plan_for(uid, p):
    start = datetime.now()
    cur = user_subscriptions.get(uid, {}).get('expiry')
    if cur and cur > start: start = cur
    new_expiry = start + timedelta(days=p['days'])
    save_subscription(uid, new_expiry, p['name'], p['file_limit'])
    return new_expiry

def plan_buy_callback(call):
    uid = call.from_user.id
    try: pid = int(call.data.split('_', 1)[1])
    except (ValueError, IndexError): bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    p = get_plan_db(pid)
    amt = member_price(uid, p) if p else None
    if not p or amt is None:
        bot.answer_callback_query(call.id, "❌ This plan is no longer available.", show_alert=True); return
    bal = get_balance(uid)
    if bal + 1e-6 < amt:
        bot.answer_callback_query(call.id, f"⚠️ Insufficient balance. You need {money(amt - bal)} more.", show_alert=True)
        m = types.InlineKeyboardMarkup().add(ColorButton('💳 Deposit Now', 'success', callback_data='dep_open'))
        bot.send_message(call.message.chat.id, f"💰 Balance: *{money(bal)}*\n🛒 Plan price: *{money(amt)}*\n\nPlease deposit first.", reply_markup=m, parse_mode='Markdown')
        return
    bot.answer_callback_query(call.id)
    m = types.InlineKeyboardMarkup(row_width=2)
    # Equal-length labels -> both buttons render at the same fixed width
    m.row(ColorButton('✅ Confirm', 'success', callback_data=f'pbuyok_{pid}'),
          ColorButton('❌ Cancel', 'danger', callback_data='pbuyno'))
    bot.send_message(call.message.chat.id, ui_card("Confirm Purchase", [
        f"💎 *{_md(_pname(p['name']))}*", "",
        f"⏳ Duration  ›  *{p['days']} days*",
        f"🤖 Bot Limit  ›  *{fmt_file_limit(p['file_limit'])}*", "",
        f"💰 Price  ›  *{money(amt)}*",
        f"💳 Balance  ›  *{money(bal)}*",
        f"✅ After purchase  ›  *{money(bal - amt)}*"],
        footer="🛒 Tap *Confirm* to pay from your balance."), reply_markup=m, parse_mode='Markdown')

def plan_buy_cancel_callback(call):
    bot.answer_callback_query(call.id, "Cancelled.")
    try: bot.edit_message_text("❌ Purchase cancelled.", call.message.chat.id, call.message.message_id)
    except Exception: pass

def plan_buy_confirm_callback(call):
    uid = call.from_user.id
    key = (uid, call.message.message_id)
    try: pid = int(call.data.split('_', 1)[1])
    except (ValueError, IndexError): bot.answer_callback_query(call.id, "Invalid plan.", show_alert=True); return
    if key in _buy_inflight: bot.answer_callback_query(call.id, "⏳ Processing..."); return
    _buy_inflight.add(key)
    try:
        p = get_plan_db(pid)
        amt = member_price(uid, p) if p else None
        if not p or amt is None:
            bot.answer_callback_query(call.id, "❌ This plan is no longer available.", show_alert=True); return
        new_bal = change_balance(uid, -amt)
        if new_bal is None:
            bot.answer_callback_query(call.id, "⚠️ Insufficient balance.", show_alert=True); return
        try:
            new_expiry = activate_plan_for(uid, p)
            oid = _db('INSERT INTO orders (user_id, plan_id, plan_name, price, days, file_limit, created) VALUES (?,?,?,?,?,?,?)',
                      (uid, p['id'], p['name'], amt, p['days'], p['file_limit'], datetime.now().isoformat()), fetch='lastid', commit=True)
        except Exception as e:
            logger.error(f"Plan activation failed for {uid}, refunding: {e}", exc_info=True)
            change_balance(uid, amt)
            bot.answer_callback_query(call.id, "❌ Error. You were not charged.", show_alert=True); return
        bot.answer_callback_query(call.id, "✅ Plan activated!")
        receipt = ui_card("Plan Activated", [f"🧾 Order: *ORD-{oid}*", f"📦 Plan: *{_md(p['name'])}*",
            f"🤖 Bot Limit: *{fmt_file_limit(p['file_limit'])}*", f"⏳ Expires: *{new_expiry:%Y-%m-%d}*",
            f"💰 Paid: *{money(amt)}*", f"💳 New Balance: *{money(new_bal)}*"], footer="🎉 Enjoy your hosting!")
        try: bot.edit_message_text(receipt, call.message.chat.id, call.message.message_id, parse_mode='Markdown')
        except Exception: bot.send_message(call.message.chat.id, receipt, parse_mode='Markdown')
        u = call.from_user
        for aid in admin_ids:
            try: bot.send_message(aid, f"🛒 New order ORD-{oid}\n👤 {u.first_name or ''} ({u.id})\n📦 {p['name']} • {money(amt)}")
            except Exception: pass
    finally:
        _buy_inflight.discard(key)

# ---------- User: 👤 My Profile ----------
def _logic_profile(message):
    u = message.from_user; uid = u.id
    status, expiry_info = get_user_status(uid)
    plain = lambda t: _html.escape(re.sub(r'\\([_*`\[])', r'\1', str(t or '')))   # undo Markdown escaping for HTML
    lim = get_user_file_limit(uid)
    cur = get_user_file_count(uid)
    running = sum(1 for f in user_files.get(uid, []) if is_bot_running(uid, f[0]))
    stopped = max(0, cur - running)
    n_orders = _db('SELECT COUNT(*) FROM orders WHERE user_id=?', (uid,), fetch='one')[0]
    dep = _db("SELECT COALESCE(SUM(amount),0) FROM deposits WHERE user_id=? AND status='approved'", (uid,), fetch='one')[0]

    # Usage bar with percentage
    if lim != float('inf') and lim > 0:
        pct = min(100, round(100 * cur / lim)); f = min(10, round(10 * cur / lim))
        usage = f"\n{'▰' * f}{'▱' * (10 - f)} {pct}%"
    else:
        usage = "\n▰▰▰▰▰▰▰▰▰▰ ∞"

    exp_line = plain(expiry_info.strip()) if expiry_info.strip() else ""
    name = _html.escape(u.first_name or 'User')
    uname = f"@{_html.escape(u.username)}" if u.username else "—"
    if uid == OWNER_ID: level = "👑 Owner"
    elif uid in admin_ids: level = "🛡️ Admin"
    elif is_member(uid): level = "⭐ Premium"
    else: level = "🆓 Free User"

    lines = [
        "👤 <b>MY PROFILE</b>",
        UI_LINE,
        f"✨ <b>{name}</b>  ·  {level}",
        f"🆔 <code>{uid}</code>",
        f"🔗 <b>Username</b> › {uname}",
        UI_LINE,
        "",
        "💰 <b>WALLET</b>",
        "<blockquote>"
        f"💵 Balance  ›  <b>{_html.escape(money(get_balance(uid)))}</b>\n"
        f"📥 Deposited  ›  {_html.escape(money(dep))}\n"
        f"🛒 Orders  ›  {n_orders}</blockquote>",
        "",
        "💎 <b>PLAN</b>",
        "<blockquote>"
        f"🔰 Status  ›  <b>{plain(status)}</b>"
        + (f"\n⏳ {exp_line}" if exp_line else "") +
        "</blockquote>",
        "",
        "🤖 <b>HOSTING</b>",
        "<blockquote>"
        f"📁 Files  ›  <b>{cur}</b> / {fmt_file_limit(lim)}{usage}\n"
        f"🟢 Running  ›  {running}    🔴 Stopped  ›  {stopped}\n"
        f"🎁 Referrals  ›  {get_referral_count(uid)}</blockquote>",
        "",
        UI_LINE,
        "👇 <i>Quick actions</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('💳 Deposit', 'success', callback_data='dep_open'), ColorButton('💎 Plans', 'primary', callback_data='plans_open'))
    m.row(ColorButton('📂 My Files', 'primary', callback_data='check_files'), ColorButton('🎁 Refer & Earn', 'success', callback_data='ref_open'))
    m.row(ColorButton('🎁 Redeem Gift Code', 'success', callback_data='gift_redeem'))
    bot.reply_to(message, "\n".join(lines), reply_markup=m, parse_mode='HTML')

# ---------- User: 💳 Deposit ----------
def gateway_enabled(key):
    return get_setting(f'pg_{key}_on', '0') == '1' and bool(get_setting(f'pg_{key}_num'))

def _dep_copy_btn(label, text):
    """One-tap copy button (needs a recent pyTelegramBotAPI); falls back to nothing if unsupported."""
    try: return types.InlineKeyboardButton(label, copy_text=types.CopyTextButton(text=text))
    except Exception: return None

def _dep_steps(n):
    return "▰" * n + "▱" * (3 - n) + f"  <i>Step {n}/3</i>"

def _dep_menu_content(uid):
    min_dep = parse_amount(get_setting('pg_min', '10')) or 10.0
    avail = [k for k in GATEWAYS if gateway_enabled(k)]
    try: _tot = _db("SELECT COALESCE(SUM(amount),0) FROM deposits WHERE user_id=? AND status='approved'", (uid,), fetch='one')[0]
    except Exception: _tot = 0
    try: _pend = _db("SELECT COUNT(*) FROM deposits WHERE user_id=? AND status='pending'", (uid,), fetch='one')[0]
    except Exception: _pend = 0
    lines = ["💳 <b>DEPOSIT</b>", UI_LINE,
             "<i>Add balance in 3 quick steps.</i>", "",
             "<blockquote>"
             f"💰 <b>Balance</b> › {_html.escape(money(get_balance(uid)))}\n"
             f"💳 <b>Total deposited</b> › {_html.escape(money(_tot))}\n"
             f"📉 <b>Minimum</b> › {_html.escape(money(min_dep))}</blockquote>"]
    if _pend: lines.append(f"⏳ <b>Pending</b> › {_pend} deposit(s) awaiting approval")
    m = types.InlineKeyboardMarkup(row_width=2)
    if avail or stars_enabled() or xr_enabled():
        lines += ["", "<blockquote expandable>1️⃣ Pick a method &amp; amount\n2️⃣ Send Money to the number shown\n3️⃣ Paste your TrxID — admin approves it</blockquote>",
                  UI_LINE, "👇 <i>Choose how you want to pay</i>"]
        _gc = {'bkash': 'danger', 'nagad': 'success'}     # 🔴 bKash | 🟢 Nagad
        if avail: m.row(*[ColorButton(f"{GATEWAYS[k][1]} {GATEWAYS[k][0]}", _gc.get(k, 'primary'), callback_data=f'dep_m_{k}') for k in avail])
        _ex = []
        if stars_enabled(): _ex.append(ColorButton('⭐ Pay Stars', 'primary', callback_data='dep_stars'))
        if xr_enabled(): _ex.append(ColorButton('🚀 xRocket Pay', 'danger', callback_data='dep_xr'))
        if _ex: m.row(*_ex)   # Stars | xRocket side by side
    else:
        lines += ["", "<blockquote>⚠️ No payment method is available right now.\n💬 Please check back soon.</blockquote>"]
    return "\n".join(lines), m

def _send_deposit_menu(chat_id, uid, reply_to=None):
    text, m = _dep_menu_content(uid)
    bot.send_message(chat_id, text, reply_markup=m, parse_mode='HTML')   # no reply-quote header on top

def _logic_deposit(message): _send_deposit_menu(message.chat.id, message.from_user.id, reply_to=message)

def deposit_back_callback(call):
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    bot.answer_callback_query(call.id)
    text, m = _dep_menu_content(call.from_user.id)
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception: pass

def deposit_cancel_callback(call):
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    bot.answer_callback_query(call.id, "Cancelled")
    try: bot.edit_message_text(f"❎ <b>DEPOSIT CANCELLED</b>\n{UI_LINE}\n<blockquote>Nothing was charged.</blockquote>\n💳 <i>Tap Deposit anytime to start again.</i>",
                               call.message.chat.id, call.message.message_id, parse_mode='HTML')
    except Exception: pass

def deposit_method_callback(call):
    key = call.data.split('_', 2)[2]
    if key not in GATEWAYS or not gateway_enabled(key):
        bot.answer_callback_query(call.id, "⚠️ This method is unavailable.", show_alert=True); return
    bot.answer_callback_query(call.id)
    chat_id, mid = call.message.chat.id, call.message.message_id
    min_dep = parse_amount(get_setting('pg_min', '10')) or 10.0
    name, icon = GATEWAYS[key]
    text = "\n".join([
        f"{icon} <b>{_html.escape(name).upper()} DEPOSIT</b>", UI_LINE, _dep_steps(1), "",
        "💰 <b>How much do you want to add?</b>",
        f"<blockquote>📉 Min <b>{min_dep:g}</b> {CURRENCY_CODE}   📈 Max <b>{MAX_DEPOSIT:g}</b> {CURRENCY_CODE}</blockquote>",
        "👇 <i>Pick an amount or type your own</i>"])
    m = types.InlineKeyboardMarkup(row_width=4)
    quick = [a for a in (50, 100, 200, 500, 1000, 2000) if min_dep <= a <= MAX_DEPOSIT][:6]
    if quick:
        m.add(*[ColorButton(f"{CURRENCY}{a}", 'primary', callback_data=f'dep_a_{key}_{a}') for a in quick])
    m.row(types.InlineKeyboardButton("⬅️ Back", callback_data="dep_back"),
          ColorButton("❌ Cancel", 'danger', callback_data="dep_x"))
    try: bot.edit_message_text(text, chat_id, mid, reply_markup=m, parse_mode='HTML')
    except Exception: pass
    bot.clear_step_handler_by_chat_id(chat_id)
    bot.register_next_step_handler_by_chat_id(chat_id, process_deposit_amount, key, mid)

def deposit_quick_amount_callback(call):
    _, _, key, a = call.data.split('_', 3)
    if key not in GATEWAYS or not gateway_enabled(key):
        bot.answer_callback_query(call.id, "⚠️ This method is unavailable.", show_alert=True); return
    bot.answer_callback_query(call.id)
    _show_deposit_payment(call.message.chat.id, call.message.message_id, key, float(a))

def _show_deposit_payment(chat_id, mid, key, amt):
    name, icon = GATEWAYS[key]
    number = get_setting(f'pg_{key}_num')
    text = "\n".join([
        f"{icon} <b>{_html.escape(name).upper()} PAYMENT</b>", UI_LINE, _dep_steps(2), "",
        "<blockquote>"
        f"💰 <b>Amount</b> › {_html.escape(money(amt))}\n"
        f"📱 <b>{_html.escape(name)} Number</b> › <code>{_html.escape(number)}</code> <i>(Send Money)</i></blockquote>",
        "",
        f"<blockquote>1️⃣ Open {_html.escape(name)} → <b>Send Money</b>\n"
        f"2️⃣ Send exactly <b>{amt:g} {CURRENCY_CODE}</b>\n"
        "3️⃣ Paste your <b>Transaction ID (TrxID)</b> here 👇</blockquote>",
        "⚠️ <i>Wrong amount = rejected deposit.</i>"])
    m = types.InlineKeyboardMarkup()
    cb = _dep_copy_btn("📋 Copy Number", number); cb2 = _dep_copy_btn("📋 Copy Amount", f"{amt:g}")
    _cbs = [x for x in (cb, cb2) if x]
    if _cbs: m.row(*_cbs)
    m.row(types.InlineKeyboardButton("⬅️ Back", callback_data=f"dep_m_{key}"),
          ColorButton("❌ Cancel", 'danger', callback_data="dep_x"))
    try: bot.edit_message_text(text, chat_id, mid, reply_markup=m, parse_mode='HTML')
    except Exception: pass
    bot.clear_step_handler_by_chat_id(chat_id)
    bot.register_next_step_handler_by_chat_id(chat_id, process_deposit_trx, key, amt, mid)

def process_deposit_amount(message, key, mid):
    if _step_abort(message): return
    min_dep = parse_amount(get_setting('pg_min', '10')) or 10.0
    amt = parse_amount(message.text)
    if amt is None or amt < min_dep or amt > MAX_DEPOSIT:
        msg = bot.reply_to(message, f"⚠️ <b>INVALID AMOUNT</b>\n{UI_LINE}\n<blockquote>📉 Min <b>{min_dep:g}</b> {CURRENCY_CODE}   📈 Max <b>{MAX_DEPOSIT:g}</b> {CURRENCY_CODE}</blockquote>\n🔁 <i>Enter a valid amount.</i>", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_deposit_amount, key, mid); return
    if not gateway_enabled(key): bot.reply_to(message, f"⚠️ <b>METHOD UNAVAILABLE</b>\n{UI_LINE}\n<blockquote>This payment method was turned off.\nPlease pick another one.</blockquote>", parse_mode='HTML'); return
    try: bot.delete_message(message.chat.id, message.message_id)
    except Exception: pass
    _show_deposit_payment(message.chat.id, mid, key, amt)

def process_deposit_trx(message, key, amt, mid=None):
    if _step_abort(message): return
    trx = (message.text or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{6,20}', trx):
        msg = bot.reply_to(message, f"⚠️ <b>INVALID TRXID</b>\n{UI_LINE}\n<blockquote>Use 6-20 letters / numbers only.</blockquote>\n🔁 <i>Send it again.</i>", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_deposit_trx, key, amt, mid); return
    if _db("SELECT 1 FROM deposits WHERE trx_id=? AND status!='rejected'", (trx,), fetch='one'):
        bot.reply_to(message, f"❌ <b>TRXID ALREADY USED</b>\n{UI_LINE}\n<blockquote>This TrxID was already submitted.\nContact the owner if this is a mistake.</blockquote>", parse_mode='HTML'); return
    did = uuid.uuid4().hex[:8].upper()
    u = message.from_user
    _db('INSERT INTO deposits (id, user_id, amount, method, trx_id, status, created) VALUES (?,?,?,?,?,?,?)',
        (did, u.id, amt, key, trx, 'pending', datetime.now().isoformat()), commit=True)
    if mid:
        try: bot.edit_message_reply_markup(message.chat.id, mid, reply_markup=None)
        except Exception: pass
    bot.reply_to(message, "\n".join([
        "✅ <b>DEPOSIT REQUEST RECEIVED</b>", UI_LINE, _dep_steps(3), "",
        "<blockquote>"
        f"💳 <b>Method</b> › {_html.escape(str(GATEWAYS[key][0]))}\n"
        f"💰 <b>Amount</b> › {_html.escape(money(amt))}\n"
        f"🔖 <b>TrxID</b> › <code>{_html.escape(trx)}</code></blockquote>",
        "⏳ <b>Status</b> › Waiting for admin approval",
        f"📌 <b>Deposit ID</b> › <code>{did}</code>", UI_LINE,
        "🔔 <i>You'll be notified as soon as it's reviewed.</i>"]), parse_mode='HTML')
    _notify_admins_deposit(did)

def _deposit_card(did):
    r = _db('SELECT id, user_id, amount, method, trx_id, status, created FROM deposits WHERE id=?', (did,), fetch='one')
    if not r: return None, None
    _, uid, amt, method, trx, status, created = r
    uname = None
    try:
        ch = bot.get_chat(uid); uname = ch.username
        who = f"{_html.escape(ch.first_name or '')} ({'@' + _html.escape(uname) if uname else 'no username'})"
    except Exception: who = "—"
    head, st = {'approved': ('✅ <b>DEPOSIT APPROVED</b>', '✅ Approved'),
                'rejected': ('❌ <b>DEPOSIT REJECTED</b>', '❌ Rejected')}.get(status, ('💰 <b>DEPOSIT REQUEST</b>', '⏳ Pending'))
    gname = GATEWAYS.get(method, {'stars': ('Telegram Stars', '⭐'), 'xrocket': ('xRocket Pay', '🚀')}.get(method, (method, '💳')))
    text = "\n".join([
        head, UI_LINE,
        "<blockquote>"
        f"💳 <b>Method</b> › {_html.escape(str(gname[0]))}\n"
        f"💰 <b>Amount</b> › {_html.escape(money(amt))}\n"
        f"🔖 <b>TrxID</b> › <code>{_html.escape(str(trx))}</code></blockquote>",
        f"👤 <b>User</b> › {who}",
        f"🆔 <b>User ID</b> › <code>{uid}</code>",
        f"🕒 <b>Time</b> › {created[:16].replace('T', ' ')}",
        f"📌 <b>Deposit ID</b> › <code>{did}</code>",
        f"📍 <b>Status</b> › {st}"])
    m = None
    if status == 'pending':
        m = types.InlineKeyboardMarkup(row_width=2)
        m.row(ColorButton('✅ Approve', 'success', callback_data=f'dpa_{did}'), ColorButton('❌ Reject', 'danger', callback_data=f'dpr_{did}'))
        m.row(ColorButton('👤 Open User', 'primary', url=(f"https://t.me/{uname}" if uname else f"tg://user?id={uid}")))
    return text, m

def _notify_admins_deposit(did):
    text, m = _deposit_card(did)
    for aid in admin_ids:
        try: send_admin_card(aid, text, m)
        except Exception as e: logger.error(f"Deposit notify to admin {aid} failed: {e}")

def deposit_decide_callback(call):
    approve = call.data.startswith('dpa_')
    did = call.data.split('_', 1)[1]
    r = _db('SELECT user_id, amount FROM deposits WHERE id=?', (did,), fetch='one')
    if not r: bot.answer_callback_query(call.id, "⚠️ Not found.", show_alert=True); return
    uid, amt = r
    n = _db("UPDATE deposits SET status=?, handled_by=?, handled_at=? WHERE id=? AND status='pending'",
            ('approved' if approve else 'rejected', call.from_user.id, datetime.now().isoformat(), did), commit=True)
    if n == 0:
        bot.answer_callback_query(call.id, "⚠️ Already handled.", show_alert=True)
        try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        except Exception: pass
        return
    new_bal = change_balance(uid, amt) if approve else None
    bot.answer_callback_query(call.id, "✅ Approved" if approve else "❌ Rejected")
    text, _ = _deposit_card(did)
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode='HTML')
    except Exception: pass
    try:
        if approve: bot.send_message(uid, f"✅ <b>DEPOSIT APPROVED</b>\n{UI_LINE}\n<blockquote>💰 <b>Added</b> › {_html.escape(money(amt))}\n💳 <b>New balance</b> › {_html.escape(money(new_bal))}</blockquote>\n📌 <b>Deposit ID</b> › <code>{did}</code>\n\n🎉 <i>Thank you!</i>", parse_mode='HTML')
        else: bot.send_message(uid, f"❌ <b>DEPOSIT REJECTED</b>\n{UI_LINE}\n📌 <b>Deposit ID</b> › <code>{did}</code>\n\n💬 <i>Contact the owner if you think this is a mistake.</i>", parse_mode='HTML')
    except Exception as e: logger.error(f"Failed to notify {uid} about deposit: {e}")

# ===================== ⭐ Telegram Stars Gateway =====================
# Pay with Telegram Stars (currency XTR): instant, automatic, no TrxID, no admin approval.
# Admin: 💳 Payment Gateway -> ⭐ Stars (ON/OFF, rate, min, max).
STARS_PAYLOAD = 'stars_dep'
STARS_MAX_PER_INVOICE = 10000   # Telegram's cap for one Stars invoice (raise if Telegram changes it)

def stars_enabled(): return get_setting('pg_st_on', '0') == '1'

def stars_rate():
    """Taka credited per 1 Star (admin editable, default 2)."""
    v = parse_amount(get_setting('pg_st_rate', '2'))
    return v if v else 2.0

def stars_min(): return parse_amount(get_setting('pg_st_min', '50')) or 50.0

def stars_max():
    v = parse_amount(get_setting('pg_st_max', '25000')) or 25000.0
    return min(v, MAX_DEPOSIT, STARS_MAX_PER_INVOICE * stars_rate())

def stars_for(amt):
    """Stars the user must pay for `amt` Taka (rounded UP so the wallet is never short-paid)."""
    import math
    return max(1, int(math.ceil(round(float(amt) / stars_rate(), 6))))

def _tk(x):
    s = f"{float(x):,.2f}".rstrip('0').rstrip('.')
    return f"{CURRENCY}{s}"

def _stars_quick():
    lo, hi = stars_min(), stars_max()
    return [a for a in (50, 100, 200, 500, 1000, 2000, 5000) if lo <= a <= hi][:6]

_STARS_STEP_LABELS = {1: "Enter amount", 2: "Review & pay", 3: "Done"}

def _stars_steps(n):
    return "▰" * n + "▱" * (3 - n) + f"  <i>Step {n} of 3 · {_STARS_STEP_LABELS[n]}</i>"

def _tk2(x):
    return f"{CURRENCY}{float(x):,.2f}"

def _stars_tables(*blocks):
    """Monospace tables that share ONE label width and ONE value width, so every container
    has the same size and the │ divider lines up across all of them."""
    lw = max(len(l) for blk in blocks for l, _ in blk)
    vw = max(len(v) for blk in blocks for _, v in blk)
    return ["<blockquote><code>" + _html.escape("\n".join(f"{l:<{lw}} │ {v:>{vw}}" for l, v in blk)) + "</code></blockquote>"
            for blk in blocks]

def _stars_intro_text(uid=None):
    lo, hi, r = stars_min(), stars_max(), stars_rate()
    ex = [a for a in (100, 500, 1000) if lo <= a <= hi] or [lo]
    ex_lines = "\n".join(f"{_tk(a)}  ➜  <b>{stars_for(a):,}</b> ⭐" for a in ex)
    out = ["⭐ <b>PAY WITH TELEGRAM STARS</b>", UI_LINE,
           "⚡ <b>Instant</b>  ·  🔒 <b>Secure</b>  ·  🧾 <b>No TrxID</b>",
           _stars_steps(1), "",
           "💎 <b>RATE CARD</b>",
           "<blockquote>"
           f"⭐ <b>1 Star</b>  ›  {_html.escape(_tk(r))}\n"
           f"📉 <b>Minimum</b>  ›  {_html.escape(_tk(lo))}\n"
           f"📈 <b>Maximum</b>  ›  {_html.escape(_tk(hi))}</blockquote>",
           "",
           "🧮 <b>EXAMPLES</b>",
           "<blockquote expandable>" + ex_lines + "</blockquote>"]
    if uid is not None:
        out += ["", f"💳 <b>Your balance</b>  ›  {_html.escape(money(get_balance(uid)))}"]
    out += [UI_LINE, "👉 <b>Type the amount in Taka</b> <i>(e.g. 500)</i>"]
    return "\n".join(out)

def stars_open_callback(call):
    if not stars_enabled():
        bot.answer_callback_query(call.id, "⚠️ Stars payment is unavailable right now.", show_alert=True); return
    bot.answer_callback_query(call.id)
    chat_id, mid = call.message.chat.id, call.message.message_id
    m = types.InlineKeyboardMarkup(row_width=3)
    q = _stars_quick()
    if q: m.add(*[ColorButton(_tk(a), 'primary', callback_data=f'dep_sa_{int(a)}') for a in q])
    m.row(types.InlineKeyboardButton("⬅️ Back", callback_data="dep_back"),
          ColorButton("❌ Cancel", 'danger', callback_data="dep_x"))
    try: bot.edit_message_text(_stars_intro_text(call.from_user.id), chat_id, mid, reply_markup=m, parse_mode='HTML')
    except Exception as e: logger.warning(f"Stars intro edit failed: {e}")
    bot.clear_step_handler_by_chat_id(chat_id)
    bot.register_next_step_handler_by_chat_id(chat_id, process_stars_amount, mid)

def stars_quick_callback(call):
    try: amt = float(call.data.split('_', 2)[2])
    except Exception: bot.answer_callback_query(call.id); return
    if not stars_enabled():
        bot.answer_callback_query(call.id, "⚠️ Stars payment is unavailable right now.", show_alert=True); return
    if not (stars_min() <= amt <= stars_max()):
        bot.answer_callback_query(call.id, "⚠️ Amount is out of range.", show_alert=True); return
    bot.answer_callback_query(call.id)
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    _stars_checkout(call.message.chat.id, call.message.message_id, call.from_user.id, amt)

def process_stars_amount(message, mid):
    if _step_abort(message): return
    lo, hi = stars_min(), stars_max()
    amt = parse_amount(message.text)
    if amt is None or amt < lo or amt > hi:
        msg = bot.reply_to(message, f"⚠️ <b>INVALID AMOUNT</b>\n{UI_LINE}\n<blockquote>📉 Min <b>{_html.escape(_tk(lo))}</b>   📈 Max <b>{_html.escape(_tk(hi))}</b></blockquote>\n🔁 <i>Type a valid amount in Taka.</i>", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_stars_amount, mid); return
    if not stars_enabled():
        bot.reply_to(message, f"⚠️ <b>METHOD UNAVAILABLE</b>\n{UI_LINE}\n<blockquote>Stars payment was turned off.\nPlease pick another method.</blockquote>", parse_mode='HTML'); return
    try: bot.delete_message(message.chat.id, message.message_id)
    except Exception: pass
    _stars_checkout(message.chat.id, mid, message.from_user.id, amt)

def _stars_checkout(chat_id, mid, uid, amt):
    stars = stars_for(amt)
    cur_bal = get_balance(uid)
    order_t, wallet_t = _stars_tables(
        [("You get", _tk2(amt)), ("You pay", f"{stars:,} Stars"), ("Rate", f"1 Star = {_tk(stars_rate())}")],
        [("Current", _tk2(cur_bal)), ("After top-up", _tk2(cur_bal + amt))])
    summary = "\n".join([
        "⭐ <b>STARS PAYMENT SUMMARY</b>", UI_LINE,
        _stars_steps(2), "",
        "🧾 <b>ORDER</b>", order_t, "",
        "💳 <b>WALLET</b>", wallet_t,
        UI_LINE,
        "👇 Tap <b>Pay</b> on the invoice below to finish.",
        "🔒 <i>Secured by Telegram · Instant credit</i>"])
    try: bot.edit_message_text(summary, chat_id, mid, parse_mode='HTML')
    except Exception: bot.send_message(chat_id, summary, parse_mode='HTML')
    def _kb(colored):
        pay = types.InlineKeyboardButton(f"⭐ Pay {stars:,} Stars", pay=True)
        other = types.InlineKeyboardButton("🔙 Other Methods", callback_data="dep_sx")
        pay.color_style = 'success' if colored else None     # green
        other.color_style = 'primary' if colored else None   # blue
        kb = types.InlineKeyboardMarkup(); kb.row(pay); kb.row(other)
        return kb
    _desc = f"Get {_tk(amt)} in your wallet instantly.\nPay {stars:,} ⭐ securely inside Telegram.\nNo TrxID, no waiting."
    _payload = f"{STARS_PAYLOAD}:{uid}:{amt:.2f}:{stars}"
    _prices = [types.LabeledPrice("Wallet Top-up", stars)]
    try:
        try:
            bot.send_invoice(chat_id, f"Wallet Top-up · {_tk(amt)}", _desc, _payload, "", "XTR", _prices, reply_markup=_kb(True))
        except Exception as e1:
            logger.warning(f"Coloured Stars invoice rejected ({e1}); retrying plain")
            bot.send_invoice(chat_id, f"Wallet Top-up · {_tk(amt)}", _desc, _payload, "", "XTR", _prices, reply_markup=_kb(False))
    except Exception as e:
        logger.error(f"Stars invoice failed for {uid}: {e}", exc_info=True)
        bot.send_message(chat_id, f"❌ <b>INVOICE FAILED</b>\n{UI_LINE}\n<blockquote>Could not create the Stars invoice.\nTry a smaller amount or another method.</blockquote>", parse_mode='HTML')

def stars_back_callback(call):
    bot.answer_callback_query(call.id)
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass
    _send_deposit_menu(call.message.chat.id, call.from_user.id)

def _stars_parse_payload(payload):
    """'stars_dep:<uid>:<amount>:<stars>' -> (uid, amount, stars) or None."""
    try:
        tag, uid, amt, stars = (payload or '').split(':')
        if tag != STARS_PAYLOAD: return None
        return int(uid), float(amt), int(stars)
    except Exception: return None

@bot.pre_checkout_query_handler(func=lambda q: True)
def stars_pre_checkout(q):
    """Telegram waits max 10 s for this answer — keep it light."""
    try:
        p = _stars_parse_payload(q.invoice_payload)
        if p is None:
            bot.answer_pre_checkout_query(q.id, ok=False, error_message="Unknown payment request."); return
        uid, amt, stars = p
        if q.from_user.id != uid or q.currency != 'XTR' or q.total_amount != stars:
            bot.answer_pre_checkout_query(q.id, ok=False, error_message="This invoice doesn't match your account. Please start again."); return
        if is_user_banned(uid):
            bot.answer_pre_checkout_query(q.id, ok=False, error_message="You are banned from using this bot."); return
        if not stars_enabled():
            bot.answer_pre_checkout_query(q.id, ok=False, error_message="Stars payment is currently turned off."); return
        if not (stars_min() <= amt <= stars_max()):
            bot.answer_pre_checkout_query(q.id, ok=False, error_message="Amount is outside the allowed range."); return
        bot.answer_pre_checkout_query(q.id, ok=True)
    except Exception as e:
        logger.error(f"pre_checkout error: {e}", exc_info=True)
        try: bot.answer_pre_checkout_query(q.id, ok=False, error_message="Something went wrong. Please try again.")
        except Exception: pass

@bot.message_handler(content_types=['successful_payment'])
def stars_successful_payment(message):
    sp = message.successful_payment
    p = _stars_parse_payload(sp.invoice_payload)
    if p is None: return
    uid, amt, stars = p
    charge = sp.telegram_payment_charge_id
    if _db('SELECT 1 FROM deposits WHERE trx_id=?', (charge,), fetch='one'):
        return   # duplicate delivery — already credited
    did = uuid.uuid4().hex[:8].upper()
    now = datetime.now().isoformat()
    try:
        _db('INSERT INTO deposits (id, user_id, amount, method, trx_id, status, created, handled_by, handled_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (did, uid, amt, 'stars', charge, 'approved', now, 0, now), commit=True)
        new_bal = change_balance(uid, amt)
    except Exception as e:
        logger.critical(f"STARS PAID BUT NOT CREDITED user={uid} amt={amt} stars={stars} charge={charge}: {e}", exc_info=True)
        for aid in admin_ids:
            try: bot.send_message(aid, f"🚨 <b>STARS PAID — CREDIT FAILED</b>\n<blockquote>User <code>{uid}</code> paid {stars} Stars for {_html.escape(_tk(amt))}.\nCharge ID: <code>{_html.escape(str(charge))}</code></blockquote>Add the balance manually.", parse_mode='HTML')
            except Exception: pass
        return
    try:
        bot.send_message(uid, "\n".join([
            "✅ <b>STARS PAYMENT SUCCESSFUL</b>", UI_LINE, _stars_steps(3), "",
            "<blockquote>"
            f"⭐ <b>Paid</b> › {stars:,} Stars\n"
            f"💰 <b>Added</b> › {_html.escape(money(amt))}\n"
            f"💳 <b>New balance</b> › {_html.escape(money(new_bal))}</blockquote>",
            f"📌 <b>Deposit ID</b> › <code>{did}</code>", "", "🎉 <i>Thank you!</i>"]), parse_mode='HTML')
    except Exception as e: logger.error(f"Stars receipt to {uid} failed: {e}")
    u = message.from_user
    card = "\n".join([
        "⭐ <b>STARS DEPOSIT (AUTO)</b>", UI_LINE,
        "<blockquote>"
        f"⭐ <b>Stars</b> › {stars:,}\n"
        f"💰 <b>Credited</b> › {_html.escape(money(amt))}\n"
        f"🔖 <b>Charge ID</b> › <code>{_html.escape(str(charge))}</code></blockquote>",
        f"👤 <b>User</b> › {_html.escape(u.first_name or '')} ({'@' + _html.escape(u.username) if u.username else 'no username'})",
        f"🆔 <b>User ID</b> › <code>{uid}</code>", f"📌 <b>Deposit ID</b> › <code>{did}</code>", "📍 <b>Status</b> › ✅ Approved automatically"])
    for aid in admin_ids:
        try: bot.send_message(aid, card, parse_mode='HTML')
        except Exception as e: logger.error(f"Stars notify to admin {aid} failed: {e}")

# --- Admin controls for Stars ---
def pg_stars_toggle_callback(call):
    set_setting('pg_st_on', '0' if stars_enabled() else '1')
    pg_menu_callback(call)

_PG_ST_PROMPTS = {
    'rate': f"💱 Send the *Taka value of 1 Star* (e.g. `2`).\nUsers pay Stars = amount ÷ rate.",
    'min':  f"📉 Send the *minimum* Stars deposit in {CURRENCY_CODE} (e.g. `50`).",
    'max':  f"📈 Send the *maximum* Stars deposit in {CURRENCY_CODE} (e.g. `25000`).",
}

def pg_stars_edit_callback(call):
    field = call.data.split('_', 2)[2]
    if field not in _PG_ST_PROMPTS: bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, _PG_ST_PROMPTS[field] + "\n\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_pg_stars_value, field)

def process_pg_stars_value(message, field):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    v = parse_amount(message.text)
    cur_min = parse_amount(get_setting('pg_st_min', '50')) or 50.0
    cur_max = parse_amount(get_setting('pg_st_max', '25000')) or 25000.0
    ok = v is not None and (
        (field == 'rate' and 0.01 <= v <= 1000) or
        (field == 'min' and v < cur_max) or
        (field == 'max' and cur_min < v <= MAX_DEPOSIT))
    if not ok:
        msg = bot.reply_to(message, "⚠️ Invalid value. Send a valid number, or /cancel.")
        bot.register_next_step_handler(msg, process_pg_stars_value, field); return
    set_setting(f'pg_st_{field}', v)
    shown = f"1 ⭐ = {_tk(v)}" if field == 'rate' else _tk(v)
    bot.reply_to(message, f"✅ Stars {field} set: *{shown}*", parse_mode='Markdown',
                 reply_markup=types.InlineKeyboardMarkup().add(ColorButton('💳 Payment Gateway', 'primary', callback_data='pg_menu')))

# ===================== 🚀 xRocket Pay Gateway (crypto) =====================
# Users pay in USDT through xRocket; the wallet is credited in Taka automatically.
# Admin: 💳 Payment Gateway -> 🚀 xRocket (ON/OFF, API token, rate, min, max, test).
# Works with BOTH xRocket APIs: the current Pay API (Bearer token) and the Legacy API (Rocket-Pay-Key).
XR_PAY_BASE = 'https://pay.api.xrocket.exchange'
XR_LEGACY_BASE = 'https://pay.xrocket.tg'
XR_ASSET = 'USDT'
XR_STALE_DAYS = 3          # stop auto-polling unpaid invoices after this many days

class XRError(Exception): pass

def xr_token(): return (get_setting('pg_xr_token', '') or '').strip()
def xr_mode(): return get_setting('pg_xr_mode', 'pay')
def xr_rate(): return parse_amount(get_setting('pg_xr_rate', '')) or 0.0      # Taka per 1 USDT
def xr_min(): return parse_amount(get_setting('pg_xr_min', '100')) or 100.0
def xr_max(): return min(parse_amount(get_setting('pg_xr_max', '50000')) or 50000.0, MAX_DEPOSIT)
def xr_on_flag(): return get_setting('pg_xr_on', '0') == '1'
def xr_enabled(): return xr_on_flag() and bool(xr_token()) and xr_rate() > 0

def xr_usdt_for(amt):
    """USDT the user pays for `amt` Taka (rounded UP to 2 decimals)."""
    import math
    return max(0.01, math.ceil(round(float(amt) / xr_rate() * 100, 6)) / 100.0)

def _xr_masked(tok):
    return (tok[:4] + '••••' + tok[-4:]) if len(tok) >= 12 else ('••••' if tok else 'not set')

def _xr_err_text(resp):
    try:
        j = resp.json()
        t = j.get('title') or j.get('message') or j.get('detail') or j.get('type') or resp.text
        return str(t)[:160]
    except Exception:
        return f"HTTP {resp.status_code}"

def _xr_call(mode, token, method, path, **kw):
    """One HTTP call. Returns the parsed object (Legacy's {success, data} envelope is unwrapped)."""
    if mode == 'pay':
        url = XR_PAY_BASE + '/api/v1' + path
        headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
    else:
        url = XR_LEGACY_BASE + path
        headers = {'Rocket-Pay-Key': token, 'Accept': 'application/json'}
    try:
        r = requests.request(method, url, headers=headers, timeout=15, **kw)
    except requests.RequestException as e:
        raise XRError(f"Network error ({e.__class__.__name__})")
    if r.status_code >= 300:
        raise XRError(f"{r.status_code}: {_xr_err_text(r)}")
    try: j = r.json()
    except ValueError: raise XRError("Invalid response from xRocket")
    if mode == 'legacy' and isinstance(j, dict):
        if j.get('success') is False: raise XRError(str(j.get('message') or 'Request failed')[:160])
        return j.get('data', j)
    return j

def _xr_detect(token):
    """Figure out which API a token belongs to. Returns (mode, app_info)."""
    errs = []
    for mode, path in (('pay', '/app-info'), ('legacy', '/app/info')):
        try: return mode, _xr_call(mode, token, 'GET', path)
        except XRError as e: errs.append(f"{mode}: {e}")
    raise XRError(' | '.join(errs))

def _xr_create_invoice(did, amt, usdt):
    mode, tok = xr_mode(), xr_token()
    desc = f"Wallet top-up {_tk(amt)}"
    if mode == 'pay':
        d = _xr_call('pay', tok, 'POST', '/invoices',
                     json={'priceAmount': f"{usdt:.2f}", 'priceCurrency': XR_ASSET, 'clientInvoiceId': did, 'description': desc})
        inv_id = d.get('id') if isinstance(d, dict) else None
        if not inv_id: raise XRError("xRocket returned no invoice id")
        inv_id = str(inv_id)
        link = ((d.get('links') or {}).get('telegramBotLink')) or f"https://t.me/xRocket?start={inv_id}"
    else:
        d = _xr_call('legacy', tok, 'POST', '/tg-invoices',
                     json={'amount': round(usdt, 2), 'currency': XR_ASSET, 'description': desc, 'numPayments': 1, 'payload': did})
        inv_id = d.get('id') if isinstance(d, dict) else None
        if not inv_id: raise XRError("xRocket returned no invoice id")
        inv_id = str(inv_id)
        link = d.get('link') or f"https://t.me/xRocket?start={inv_id}"
    if not str(link).startswith('http'): raise XRError("xRocket returned no payment link")
    return inv_id, link

def _xr_invoice_status(inv_id):
    mode, tok = xr_mode(), xr_token()
    if mode == 'pay':
        d = _xr_call('pay', tok, 'GET', '/invoice', params={'invoiceId': inv_id})
        st = d.get('status') if isinstance(d, dict) else None
    else:
        d = _xr_call('legacy', tok, 'GET', f'/tg-invoices/{inv_id}')
        st = (d.get('status') if isinstance(d, dict) else None) or ('paid' if isinstance(d, dict) and d.get('paid') else None)
    return str(st or '').lower()

# ---------- User flow ----------
def _xr_quick():
    lo, hi = xr_min(), xr_max()
    return [a for a in (100, 200, 500, 1000, 2000, 5000) if lo <= a <= hi][:6]

def _xr_intro_text(uid=None):
    lo, hi, r = xr_min(), xr_max(), xr_rate()
    ex = [a for a in (500, 1000, 2000) if lo <= a <= hi] or [lo]
    rate_t, ex_t = _stars_tables(
        [("Rate", f"{_tk(r)} = 1 {XR_ASSET}"), ("Minimum", _tk(lo)), ("Maximum", _tk(hi))],
        [(_tk(a), f"{xr_usdt_for(a):.2f} {XR_ASSET}") for a in ex])
    out = ["🚀 <b>PAY WITH xROCKET</b>", UI_LINE,
           "💎 <b>Crypto</b>  ·  ⚡ <b>Auto-credit</b>  ·  🧾 <b>No TrxID</b>",
           _stars_steps(1), "",
           "💎 <b>RATE CARD</b>", rate_t, "",
           "🧮 <b>EXAMPLES</b>", ex_t, "",
           "<blockquote expandable>📖 <b>How it works</b>\n"
           "1️⃣ Enter the amount in Taka\n"
           f"2️⃣ Pay the {XR_ASSET} amount inside xRocket\n"
           "3️⃣ Your wallet is credited automatically</blockquote>"]
    if uid is not None:
        out += ["", f"💳 <b>Your balance</b>  ›  {_html.escape(money(get_balance(uid)))}"]
    out += [UI_LINE, "👉 <b>Type the amount in Taka</b> <i>(e.g. 500)</i>"]
    return "\n".join(out)

def xr_open_callback(call):
    if not xr_enabled():
        bot.answer_callback_query(call.id, "⚠️ xRocket payment is unavailable right now.", show_alert=True); return
    bot.answer_callback_query(call.id)
    chat_id, mid = call.message.chat.id, call.message.message_id
    m = types.InlineKeyboardMarkup(row_width=3)
    q = _xr_quick()
    if q: m.add(*[ColorButton(_tk(a), 'primary', callback_data=f'dep_xa_{int(a)}') for a in q])
    m.row(types.InlineKeyboardButton("⬅️ Back", callback_data="dep_back"),
          ColorButton("❌ Cancel", 'danger', callback_data="dep_x"))
    try: bot.edit_message_text(_xr_intro_text(call.from_user.id), chat_id, mid, reply_markup=m, parse_mode='HTML')
    except Exception as e: logger.warning(f"xRocket intro edit failed: {e}")
    bot.clear_step_handler_by_chat_id(chat_id)
    bot.register_next_step_handler_by_chat_id(chat_id, process_xr_amount, mid)

def xr_quick_callback(call):
    try: amt = float(call.data.split('_', 2)[2])
    except Exception: bot.answer_callback_query(call.id); return
    if not xr_enabled():
        bot.answer_callback_query(call.id, "⚠️ xRocket payment is unavailable right now.", show_alert=True); return
    if not (xr_min() <= amt <= xr_max()):
        bot.answer_callback_query(call.id, "⚠️ Amount is out of range.", show_alert=True); return
    bot.answer_callback_query(call.id)
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    _xr_checkout(call.message.chat.id, call.message.message_id, call.from_user.id, amt)

def process_xr_amount(message, mid):
    if _step_abort(message): return
    lo, hi = xr_min(), xr_max()
    amt = parse_amount(message.text)
    if amt is None or amt < lo or amt > hi:
        msg = bot.reply_to(message, f"⚠️ <b>INVALID AMOUNT</b>\n{UI_LINE}\n<blockquote>📉 Min <b>{_html.escape(_tk(lo))}</b>   📈 Max <b>{_html.escape(_tk(hi))}</b></blockquote>\n🔁 <i>Type a valid amount in Taka.</i>", parse_mode='HTML')
        bot.register_next_step_handler(msg, process_xr_amount, mid); return
    if not xr_enabled():
        bot.reply_to(message, f"⚠️ <b>METHOD UNAVAILABLE</b>\n{UI_LINE}\n<blockquote>xRocket payment was turned off.\nPlease pick another method.</blockquote>", parse_mode='HTML'); return
    try: bot.delete_message(message.chat.id, message.message_id)
    except Exception: pass
    _xr_checkout(message.chat.id, mid, message.from_user.id, amt)

def _xr_checkout(chat_id, mid, uid, amt):
    usdt = xr_usdt_for(amt)
    did = uuid.uuid4().hex[:8].upper()
    try:
        inv_id, link = _xr_create_invoice(did, amt, usdt)
    except XRError as e:
        logger.error(f"xRocket invoice failed for {uid}: {e}")
        for aid in admin_ids:
            try: bot.send_message(aid, f"🚨 <b>xROCKET INVOICE FAILED</b>\n<blockquote>User <code>{uid}</code> tried {_html.escape(_tk(amt))}.\n{_html.escape(str(e))[:200]}</blockquote>Check the API token in 💳 Payment Gateway → 🧪 Test API.", parse_mode='HTML')
            except Exception: pass
        m = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("⬅️ Back", callback_data="dep_back"))
        txt = f"❌ <b>INVOICE FAILED</b>\n{UI_LINE}\n<blockquote>Could not create the xRocket invoice.\nPlease try again or use another method.</blockquote>"
        try: bot.edit_message_text(txt, chat_id, mid, reply_markup=m, parse_mode='HTML')
        except Exception: bot.send_message(chat_id, txt, reply_markup=m, parse_mode='HTML')
        return
    now = datetime.now().isoformat()
    _db('INSERT INTO deposits (id, user_id, amount, method, trx_id, status, created) VALUES (?,?,?,?,?,?,?)',
        (did, uid, amt, 'xrocket', inv_id, 'xr_pending', now), commit=True)
    cur_bal = get_balance(uid)
    order_t, wallet_t = _stars_tables(
        [("You get", _tk2(amt)), ("You pay", f"{usdt:.2f} {XR_ASSET}"), ("Rate", f"{_tk(xr_rate())} = 1 {XR_ASSET}")],
        [("Current", _tk2(cur_bal)), ("After top-up", _tk2(cur_bal + amt))])
    text = "\n".join([
        "🚀 <b>xROCKET PAYMENT SUMMARY</b>", UI_LINE,
        _stars_steps(2), "",
        "🧾 <b>ORDER</b>", order_t, "",
        "💳 <b>WALLET</b>", wallet_t, "",
        f"💎 <b>Send exactly</b>  ›  <b>{usdt:.2f} {XR_ASSET}</b>",
        "🟡 <b>Status</b>  ›  Awaiting payment",
        f"📌 <b>Invoice</b>  ›  <code>{did}</code>",
        UI_LINE,
        "👇 Tap <b>Pay with xRocket</b> to complete the payment.",
        "🔒 <i>Secured by xRocket · Auto-credit, no TrxID</i>"])
    m = types.InlineKeyboardMarkup()
    m.row(ColorButton("🚀 Pay with xRocket", 'success', url=link))
    m.row(ColorButton("🔄 Check Payment", 'primary', callback_data=f"xr_chk_{did}"))
    m.row(types.InlineKeyboardButton("⬅️ Back", callback_data="dep_back"))
    try: bot.edit_message_text(text, chat_id, mid, reply_markup=m, parse_mode='HTML', disable_web_page_preview=True)
    except Exception: bot.send_message(chat_id, text, reply_markup=m, parse_mode='HTML', disable_web_page_preview=True)

def _xr_receipt(amt, new_bal, did):
    return "\n".join([
        "✅ <b>xROCKET PAYMENT SUCCESSFUL</b>", UI_LINE, _stars_steps(3), "",
        "<blockquote>"
        f"💰 <b>Added</b> › {_html.escape(money(amt))}\n"
        f"💳 <b>New balance</b> › {_html.escape(money(new_bal))}</blockquote>",
        f"📌 <b>Deposit ID</b> › <code>{did}</code>", "", "🎉 <i>Thank you!</i>"])

def _xr_credit(did, notify_user=True):
    """Atomically credit a paid xRocket deposit. Returns the new balance, or None if it was not credited now."""
    r = _db("SELECT user_id, amount, trx_id FROM deposits WHERE id=? AND method='xrocket'", (did,), fetch='one')
    if not r: return None
    uid, amt, inv = r
    n = _db("UPDATE deposits SET status='approved', handled_by=0, handled_at=? WHERE id=? AND status IN ('xr_pending','expired')",
            (datetime.now().isoformat(), did), commit=True)
    if n == 0: return None          # already credited (poller vs. button race)
    try:
        new_bal = change_balance(uid, amt)
    except Exception as e:
        logger.critical(f"XROCKET PAID BUT NOT CREDITED user={uid} amt={amt} invoice={inv}: {e}", exc_info=True)
        for aid in admin_ids:
            try: bot.send_message(aid, f"🚨 <b>xROCKET PAID — CREDIT FAILED</b>\n<blockquote>User <code>{uid}</code> paid {_html.escape(_tk(amt))}.\nInvoice: <code>{_html.escape(str(inv))}</code> · Deposit: <code>{did}</code></blockquote>Add the balance manually.", parse_mode='HTML')
            except Exception: pass
        return None
    if notify_user:
        try: bot.send_message(uid, _xr_receipt(amt, new_bal, did), parse_mode='HTML')
        except Exception as e: logger.error(f"xRocket receipt to {uid} failed: {e}")
    who = '—'
    try:
        ch = bot.get_chat(uid); who = f"{_html.escape(ch.first_name or '')} ({'@' + _html.escape(ch.username) if ch.username else 'no username'})"
    except Exception: pass
    card = "\n".join([
        "🚀 <b>xROCKET DEPOSIT (AUTO)</b>", UI_LINE,
        "<blockquote>"
        f"💰 <b>Credited</b> › {_html.escape(money(amt))}\n"
        f"🔖 <b>Invoice</b> › <code>{_html.escape(str(inv))}</code></blockquote>",
        f"👤 <b>User</b> › {who}", f"🆔 <b>User ID</b> › <code>{uid}</code>",
        f"📌 <b>Deposit ID</b> › <code>{did}</code>", "📍 <b>Status</b> › ✅ Approved automatically"])
    for aid in admin_ids:
        try: bot.send_message(aid, card, parse_mode='HTML')
        except Exception as e: logger.error(f"xRocket notify to admin {aid} failed: {e}")
    return new_bal

def xr_check_callback(call):
    did = call.data.split('_', 2)[2]
    r = _db("SELECT user_id, amount, trx_id, status FROM deposits WHERE id=? AND method='xrocket'", (did,), fetch='one')
    if not r or r[0] != call.from_user.id:
        bot.answer_callback_query(call.id, "⚠️ Invoice not found.", show_alert=True); return
    uid, amt, inv, status = r
    if status == 'approved':
        bot.answer_callback_query(call.id, "✅ Already credited to your wallet.", show_alert=True)
        try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        except Exception: pass
        return
    try: st = _xr_invoice_status(inv)
    except XRError as e:
        logger.warning(f"xRocket status check failed ({did}): {e}")
        bot.answer_callback_query(call.id, "⚠️ Couldn't reach xRocket. Try again in a moment.", show_alert=True); return
    if st == 'paid':
        new_bal = _xr_credit(did, notify_user=False)
        if new_bal is None:
            bot.answer_callback_query(call.id, "✅ Already credited to your wallet.", show_alert=True); return
        bot.answer_callback_query(call.id, "✅ Payment received!")
        try: bot.edit_message_text(_xr_receipt(amt, new_bal, did), call.message.chat.id, call.message.message_id, parse_mode='HTML')
        except Exception: bot.send_message(call.message.chat.id, _xr_receipt(amt, new_bal, did), parse_mode='HTML')
    elif st in ('expired', 'cancelled'):
        _db("UPDATE deposits SET status='expired' WHERE id=? AND status='xr_pending'", (did,), commit=True)
        bot.answer_callback_query(call.id, "⌛ This invoice expired. Please start a new deposit.", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "⏳ Payment not received yet. Pay with xRocket, then tap Check again.", show_alert=True)

def _xr_poller():
    """Background auto-credit: checks unpaid xRocket invoices every 20 s."""
    while True:
        try:
            rows = _db("SELECT id, trx_id, created FROM deposits WHERE method='xrocket' AND status='xr_pending' ORDER BY created ASC LIMIT 50", fetch='all') or []
            for did, inv, created in rows:
                try:
                    if datetime.now() - datetime.fromisoformat(created) > timedelta(days=XR_STALE_DAYS):
                        _db("UPDATE deposits SET status='expired' WHERE id=? AND status='xr_pending'", (did,), commit=True); continue
                    st = _xr_invoice_status(inv)
                    if st == 'paid': _xr_credit(did)
                    elif st in ('expired', 'cancelled'):
                        _db("UPDATE deposits SET status='expired' WHERE id=? AND status='xr_pending'", (did,), commit=True)
                except XRError as e: logger.warning(f"xRocket poll {did}: {e}")
                except Exception as e: logger.error(f"xRocket poll {did} error: {e}", exc_info=True)
                time.sleep(0.6)
        except Exception as e:
            logger.error(f"xRocket poller loop error: {e}", exc_info=True)
        time.sleep(20)

# ---------- Admin controls for xRocket ----------
def pg_xr_toggle_callback(call):
    if not xr_on_flag():
        if not xr_token(): bot.answer_callback_query(call.id, "⚠️ Set the API token first.", show_alert=True); return
        if xr_rate() <= 0: bot.answer_callback_query(call.id, "⚠️ Set the USDT rate first.", show_alert=True); return
        set_setting('pg_xr_on', '1')
    else:
        set_setting('pg_xr_on', '0')
    pg_menu_callback(call)

def pg_xr_token_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id,
        "🔑 Send your *xRocket API token*.\n\n"
        "Get it in @xRocket → *Pay API* → your app → *Settings* → *🔑 API Token*.\n"
        "Both the new Pay API and the Legacy API tokens work.\n"
        "🔒 Your message is deleted right after it is saved.\n\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_pg_xr_token)

def process_pg_xr_token(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    tok = (message.text or '').strip()
    try: bot.delete_message(message.chat.id, message.message_id)      # don't leave the secret in chat
    except Exception: pass
    if len(tok) < 10 or re.search(r'\s', tok):
        msg = bot.send_message(message.chat.id, "⚠️ That doesn't look like a token. Send it again, or /cancel.")
        bot.register_next_step_handler(msg, process_pg_xr_token); return
    try: mode, info = _xr_detect(tok)
    except XRError as e:
        msg = bot.send_message(message.chat.id, f"❌ xRocket rejected this token.\n`{_md(str(e))[:300]}`\n\nSend a valid token, or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_pg_xr_token); return
    set_setting('pg_xr_token', tok); set_setting('pg_xr_mode', mode)
    app = info.get('name') if isinstance(info, dict) else None
    bot.send_message(message.chat.id,
        f"✅ xRocket token saved & verified\n🔌 API: *{'Pay API' if mode == 'pay' else 'Legacy API'}*" + (f"\n📦 App: *{_md(app)}*" if app else '') + f"\n🔑 `{_xr_masked(tok)}`",
        parse_mode='Markdown',
        reply_markup=types.InlineKeyboardMarkup().add(ColorButton('💳 Payment Gateway', 'primary', callback_data='pg_menu')))

def pg_xr_test_callback(call):
    tok = xr_token()
    if not tok: bot.answer_callback_query(call.id, "⚠️ Set the API token first.", show_alert=True); return
    try:
        mode, _ = _xr_detect(tok); set_setting('pg_xr_mode', mode)
        bot.answer_callback_query(call.id, f"✅ Connected · {'Pay API' if mode == 'pay' else 'Legacy API'}", show_alert=True)
    except XRError as e:
        bot.answer_callback_query(call.id, f"❌ {str(e)[:180]}", show_alert=True)

_PG_XR_PROMPTS = {
    'rate': f"💱 Send how many *Taka equal 1 {XR_ASSET}* (e.g. `122`).\nUsers pay {XR_ASSET} = amount ÷ rate.",
    'min':  f"📉 Send the *minimum* xRocket deposit in {CURRENCY_CODE} (e.g. `100`).",
    'max':  f"📈 Send the *maximum* xRocket deposit in {CURRENCY_CODE} (e.g. `50000`).",
}

def pg_xr_edit_callback(call):
    field = call.data.split('_', 2)[2]
    if field not in _PG_XR_PROMPTS: bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, _PG_XR_PROMPTS[field] + "\n\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_pg_xr_value, field)

def process_pg_xr_value(message, field):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    v = parse_amount(message.text)
    ok = v is not None and (
        (field == 'rate' and 1 <= v <= 100000) or
        (field == 'min' and v < xr_max()) or
        (field == 'max' and xr_min() < v <= MAX_DEPOSIT))
    if not ok:
        msg = bot.reply_to(message, "⚠️ Invalid value. Send a valid number, or /cancel.")
        bot.register_next_step_handler(msg, process_pg_xr_value, field); return
    set_setting(f'pg_xr_{field}', v)
    shown = f"{_tk(v)} = 1 {XR_ASSET}" if field == 'rate' else _tk(v)
    bot.reply_to(message, f"✅ xRocket {field} set: *{shown}*", parse_mode='Markdown',
                 reply_markup=types.InlineKeyboardMarkup().add(ColorButton('💳 Payment Gateway', 'primary', callback_data='pg_menu')))

# ---------- Admin: 💳 Payment Gateway ----------
def _build_pg_menu():
    pend = _db("SELECT COUNT(*) FROM deposits WHERE status='pending'", fetch='one')[0]
    tot = _db("SELECT COALESCE(SUM(amount),0) FROM deposits WHERE status='approved'", fetch='one')[0]
    lines = []
    m = types.InlineKeyboardMarkup(row_width=2)
    for k, (name, icon) in GATEWAYS.items():
        on = get_setting(f'pg_{k}_on', '0') == '1'; num = get_setting(f'pg_{k}_num') or 'not set'
        lines.append(f"{icon} *{name}*: {'🟢 ON' if on else '🔴 OFF'} • `{num}`")
        m.row(ColorButton(f"{icon} {name}: {'Turn OFF' if on else 'Turn ON'}", 'danger' if on else 'success', callback_data=f'pg_tog_{k}'),
              ColorButton(f"✏️ {name} Number", 'primary', callback_data=f'pg_num_{k}'))
    _son = stars_enabled()
    lines.append(f"⭐ *Telegram Stars*: {'🟢 ON' if _son else '🔴 OFF'} • 1⭐ = {_tk(stars_rate())} • {_tk(stars_min())} – {_tk(stars_max())}")
    m.row(ColorButton(f"⭐ Stars: {'Turn OFF' if _son else 'Turn ON'}", 'danger' if _son else 'success', callback_data='pg_st_tog'),
          ColorButton('💱 Stars Rate', 'primary', callback_data='pg_st_rate'))
    m.row(ColorButton('📉 Stars Min', 'primary', callback_data='pg_st_min'), ColorButton('📈 Stars Max', 'primary', callback_data='pg_st_max'))
    _xon = xr_on_flag(); _xt = xr_token()
    lines.append(f"🚀 *xRocket Pay*: {'🟢 ON' if _xon else '🔴 OFF'} • {(_tk(xr_rate()) + ' = 1 ' + XR_ASSET) if xr_rate() else 'rate not set'} • 🔑 {_xr_masked(_xt)}")
    m.row(ColorButton(f"🚀 xRocket: {'Turn OFF' if _xon else 'Turn ON'}", 'danger' if _xon else 'success', callback_data='pg_xr_tog'),
          ColorButton('🔑 API Token', 'primary', callback_data='pg_xr_tok'))
    m.row(ColorButton('💱 USDT Rate', 'primary', callback_data='pg_xr_rate'), ColorButton('🧪 Test API', 'success', callback_data='pg_xr_test'))
    m.row(ColorButton('📉 xRocket Min', 'primary', callback_data='pg_xr_min'), ColorButton('📈 xRocket Max', 'primary', callback_data='pg_xr_max'))
    lines += ["", f"📉 Min Deposit: *{money(parse_amount(get_setting('pg_min', '10')) or 10)}*",
              f"⏳ Pending: *{pend}*", f"💵 Total Deposited: *{money(tot)}*"]
    m.row(ColorButton('💰 Min Deposit', 'primary', callback_data='pg_min'), ColorButton(f'📥 Pending ({pend})', 'success', callback_data='pg_pend'))
    m.row(ColorButton('➕ Add Balance', 'success', callback_data='pg_addbal'))
    m.row(ColorButton('🔙 Back to Admin', 'primary', callback_data='admin_panel'))
    return ui_card("Payment Gateway", lines), m

def pg_menu_callback(call):
    bot.answer_callback_query(call.id)
    text, m = _build_pg_menu()
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown')

def pg_toggle_callback(call):
    key = call.data.split('_', 2)[2]
    if key not in GATEWAYS: bot.answer_callback_query(call.id); return
    on = get_setting(f'pg_{key}_on', '0') == '1'
    if not on and not get_setting(f'pg_{key}_num'):
        bot.answer_callback_query(call.id, "⚠️ Set the number first.", show_alert=True); return
    set_setting(f'pg_{key}_on', '0' if on else '1')
    pg_menu_callback(call)

def pg_number_callback(call):
    key = call.data.split('_', 2)[2]
    if key not in GATEWAYS: bot.answer_callback_query(call.id); return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, f"✏️ Send the *{GATEWAYS[key][0]}* number (digits only).\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_pg_number, key)

def process_pg_number(message, key):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    num = re.sub(r'[\s-]', '', message.text or '')
    if not re.fullmatch(r'\+?\d{10,15}', num):
        msg = bot.reply_to(message, "⚠️ Invalid number. Send digits only (10-15), or /cancel.")
        bot.register_next_step_handler(msg, process_pg_number, key); return
    set_setting(f'pg_{key}_num', num)
    bot.reply_to(message, f"✅ {GATEWAYS[key][0]} number saved: `{num}`", parse_mode='Markdown',
                 reply_markup=types.InlineKeyboardMarkup().add(ColorButton('💳 Payment Gateway', 'primary', callback_data='pg_menu')))

def pg_min_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, f"💰 Send the minimum deposit amount in {CURRENCY_CODE}.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_pg_min)

def process_pg_min(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    v = parse_amount(message.text)
    if v is None or v > MAX_DEPOSIT:
        msg = bot.reply_to(message, "⚠️ Invalid amount. Send a number, or /cancel.")
        bot.register_next_step_handler(msg, process_pg_min); return
    set_setting('pg_min', v)
    bot.reply_to(message, f"✅ Minimum deposit set to {money(v)}",
                 reply_markup=types.InlineKeyboardMarkup().add(ColorButton('💳 Payment Gateway', 'primary', callback_data='pg_menu')))

def pg_pending_callback(call):
    rows = _db("SELECT id FROM deposits WHERE status='pending' ORDER BY created ASC LIMIT 10", fetch='all')
    if not rows: bot.answer_callback_query(call.id, "✅ No pending deposits.", show_alert=True); return
    bot.answer_callback_query(call.id)
    for (did,) in rows:
        text, m = _deposit_card(did)
        bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='HTML'); time.sleep(0.05)

def pg_addbal_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "➕ *Add Balance*\n\nSend: `User ID | Amount`\nUse a negative amount to deduct.\nExample: `12345678 | 50`\n\n/cancel to abort.", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_pg_addbal)

def process_pg_addbal(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    try:
        a, b = [x.strip() for x in re.split(r'[|\s]+', (message.text or '').strip(), maxsplit=1)]
        uid = int(a); neg = b.strip().startswith('-')
        amt = parse_amount(b.lstrip('-+'))
        if uid <= 0 or amt is None: raise ValueError
    except (ValueError, TypeError):
        msg = bot.reply_to(message, "⚠️ Format: `User ID | Amount` or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(msg, process_pg_addbal); return
    new_bal = change_balance(uid, -amt if neg else amt)
    if new_bal is None: bot.reply_to(message, "❌ User balance is too low to deduct that amount."); return
    bot.reply_to(message, f"✅ Done. `{uid}` balance: *{money(new_bal)}*", parse_mode='Markdown')
    try: bot.send_message(uid, f"{'➖ Deducted' if neg else '➕ Added'}: *{money(amt)}*\n💳 New Balance: *{money(new_bal)}*", parse_mode='Markdown')
    except Exception: pass

# ---------- Admin: 🛒 User Orders ----------
def orders_list_callback(call):
    bot.answer_callback_query(call.id)
    cnt, rev = _db('SELECT COUNT(*), COALESCE(SUM(price),0) FROM orders', fetch='one')
    rows = _db('SELECT id, user_id, plan_name, price, created FROM orders ORDER BY id DESC LIMIT 15', fetch='all')
    lines = [f"🛒 Total Orders: *{cnt}*", f"💵 Revenue: *{money(rev)}*", ""]
    if not rows: lines.append("📭 No orders yet.")
    for oid, uid, pname, price, created in rows:
        lines.append(f"*ORD-{oid}* • `{uid}`\n   📦 {_md(pname)} • {money(price)} • {created[5:16].replace('T', ' ')}")
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🔄 Refresh', 'primary', callback_data='ord_list'), ColorButton('🔙 Back to Admin', 'primary', callback_data='admin_panel'))
    try: bot.edit_message_text(ui_card("User Orders", lines), call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): bot.send_message(call.message.chat.id, ui_card("User Orders", lines), reply_markup=m, parse_mode='Markdown')

def _inline_open(call, fn):
    """Run a message-style logic function from an inline button (acts as the clicking user)."""
    bot.answer_callback_query(call.id)
    call.message.from_user = call.from_user
    fn(call.message)


def _logic_referral_msg(message):
    uid = message.from_user.id
    try: me = bot.get_me().username
    except Exception: me = None
    link = f"https://t.me/{me}?start=ref_{uid}" if me else "(link unavailable)"
    text = ui_card("Refer & Earn", [
        f"👥 Your Referrals: *{get_referral_count(uid)}*",
        f"🎁 Reward: *+{ref_bonus()}* file slot per friend", "",
        "🔗 Your invite link:", f"`{link}`"])
    bot.reply_to(message, text, parse_mode='Markdown')

# --- Command Handlers & Text Handlers for ReplyKeyboard ---
@bot.message_handler(commands=['start', 'help'])
def command_send_welcome(message): 
    if maint_blocks(message.from_user.id):
        maint_send_page(message.chat.id); return
    if message.text.startswith('/help'):
        _logic_help(message)
    else:
        # Deep-link referral: /start ref_<referrer_id>
        try:
            parts = message.text.split(maxsplit=1)
            if len(parts) == 2 and parts[1].startswith('ref_') and message.from_user.id not in active_users:
                referrer_id = int(parts[1][4:])
                new_id = message.from_user.id
                if referrer_id != new_id and referrer_id in active_users:
                    if add_referral(referrer_id, new_id):
                        try:
                            bot.send_message(referrer_id,
                                f"🎉 *New referral!*\n{_md(message.from_user.first_name)} joined with your link.\n"
                                f"🎁 +{ref_bonus()} file slot added.", parse_mode='Markdown')
                        except Exception: pass
        except Exception as e:
            logger.warning(f"Referral parse failed: {e}")
        _logic_send_welcome(message)

@bot.message_handler(commands=['status']) # Kept for direct command
def command_show_status(message): _logic_statistics(message)

@bot.message_handler(commands=['updateschannel'])
def command_updates_channel(message): _logic_updates_channel(message)
@bot.message_handler(commands=['uploadfile'])
def command_upload_file(message): _logic_upload_file(message)
@bot.message_handler(commands=['checkfiles'])
def command_check_files(message): _logic_check_files(message)
@bot.message_handler(commands=['botspeed'])
def command_bot_speed(message): _logic_bot_speed(message)
@bot.message_handler(commands=['contactowner'])
def command_contact_owner(message): _logic_contact_owner(message)
@bot.message_handler(commands=['subscriptions'])
def command_subscriptions(message): _logic_subscriptions_panel(message)
@bot.message_handler(commands=['statistics']) # Alias for /status
def command_statistics(message): _logic_statistics(message)
@bot.message_handler(commands=['broadcast'])
def command_broadcast(message): _logic_broadcast_init(message)
@bot.message_handler(commands=['lockbot']) 
def command_lock_bot(message): _logic_toggle_lock_bot(message)
@bot.message_handler(commands=['adminpanel'])
def command_admin_panel(message): _logic_admin_panel(message)
@bot.message_handler(commands=['runningallcode']) # Added
def command_run_all_code(message): _logic_run_all_scripts(message)
@bot.message_handler(commands=['managechannels']) # New command for channel management
def command_manage_channels(message): _logic_manage_mandatory_channels(message)
@bot.message_handler(commands=['usermanagement'])
def command_user_management(message): _logic_user_management(message)
@bot.message_handler(commands=['manualinstall'])
def command_manual_install(message): _logic_manual_install(message)
@bot.message_handler(commands=['admininstall'])
def command_admin_install(message): _logic_admin_install(message)

# --- Extra Commands (+10): /myid /mylimit /myfiles /running /logs /stopall /uptime /ban /unban /userinfo ---
import html as _html
# FIX: BOT_START_TIME is defined ONCE above (epoch float, set right after the GitHub host
# section). A previous build reassigned it here to datetime.now(), so on every runtime call
# "time.time() - BOT_START_TIME" became float - datetime and raised
# "TypeError: unsupported operand type(s) for -: 'float' and 'datetime.datetime'" --
# which made the ⚡ Bot Speed card (and its fallback) die with "❌ Error during speed test."
# Do NOT reassign BOT_START_TIME anywhere else in this file.

def _cmd_gate(message, admin_only=False):
    """Shared checks for the extra commands. Returns True if the command may proceed."""
    uid = message.from_user.id
    if is_user_banned(uid):
        bot.reply_to(message, "❌ You are banned from using this bot."); return False
    if admin_only and uid not in admin_ids:
        bot.reply_to(message, "⚠️ Admin permissions required."); return False
    if uid in admin_ids:
        return True
    if maint_blocks(uid):
        maint_send_page(message.chat.id); return False
    if bot_locked:
        bot.reply_to(message, "⚠️ Bot locked by admin. Try later."); return False
    ok, not_joined = check_mandatory_subscription(uid)
    if not ok:
        txt, mk = create_subscription_check_message(not_joined, uid)
        bot.reply_to(message, txt, reply_markup=mk, parse_mode='Markdown'); return False
    return True

def _cmd_args(message):
    parts = (message.text or '').split(maxsplit=2)
    return parts[1:] if len(parts) > 1 else []

def _fmt_td(td):
    s = int(td.total_seconds()); d, s = divmod(s, 86400); h, s = divmod(s, 3600); m, s = divmod(s, 60)
    return (f"{d}d " if d else "") + f"{h}h {m}m {s}s"

@bot.message_handler(commands=['myid'])
def cmd_myid(message):
    if not _cmd_gate(message): return
    u = message.from_user
    bot.reply_to(message, f"🆔 <b>Your ID:</b> <code>{u.id}</code>\n💬 <b>Chat ID:</b> <code>{message.chat.id}</code>", parse_mode='HTML')

@bot.message_handler(commands=['mylimit'])
def cmd_mylimit(message):
    if not _cmd_gate(message): return
    uid = message.from_user.id
    bot.reply_to(message, f"📦 <b>File slots:</b> {get_user_file_count(uid)} / {fmt_file_limit(get_user_file_limit(uid))}", parse_mode='HTML')

@bot.message_handler(commands=['redeem'])
def cmd_redeem(message):
    if not _cmd_gate(message): return
    parts = (message.text or '').split(maxsplit=1)
    if len(parts) > 1: _gift_reply_redeem(message, parts[1])
    else: _logic_redeem(message)

@bot.message_handler(commands=['myfiles'])
def cmd_myfiles(message):
    if not _cmd_gate(message): return
    uid = message.from_user.id
    files = user_files.get(uid, [])
    if not files:
        bot.reply_to(message, "📂 You have no uploaded files."); return
    lines = [f"{'🟢' if is_bot_running(uid, n) else '🔴'} <code>{_html.escape(n)}</code> ({_html.escape(str(t))})" for n, t in files]
    bot.reply_to(message, f"📂 <b>Your files ({len(files)}):</b>\n" + "\n".join(lines), parse_mode='HTML')

@bot.message_handler(commands=['running'])
def cmd_running(message):
    if not _cmd_gate(message): return
    uid = message.from_user.id
    rows = []
    for key, info in list(bot_scripts.items()):
        if info.get('script_owner_id') == uid and is_bot_running(uid, info.get('file_name')):
            up = _fmt_td(datetime.now() - info['start_time'])
            rows.append(f"🟢 <code>{_html.escape(info['file_name'])}</code> — PID {info['process'].pid} — ⏱ {up}")
    bot.reply_to(message, ("⚙️ <b>Running scripts:</b>\n" + "\n".join(rows)) if rows else "😴 No scripts running.", parse_mode='HTML')

@bot.message_handler(commands=['logs'])
def cmd_logs(message):
    if not _cmd_gate(message): return
    uid = message.from_user.id
    args = _cmd_args(message)
    if not args:
        bot.reply_to(message, "Usage: /logs <file_name>"); return
    name = os.path.basename(args[0])
    if name not in [f[0] for f in user_files.get(uid, [])]:
        bot.reply_to(message, "❌ File not found in your list."); return
    log_path = os.path.join(get_user_folder(uid), f"{os.path.splitext(name)[0]}.log")
    if not os.path.exists(log_path):
        bot.reply_to(message, "📭 No log yet. Run the script first."); return
    try:
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            tail = ''.join(f.readlines()[-40:])[-3500:] or "(empty log)"
        bot.reply_to(message, f"📜 <b>Log: {_html.escape(name)}</b>\n<pre>{_html.escape(tail)}</pre>", parse_mode='HTML')
    except Exception as e:
        logger.error(f"/logs error: {e}", exc_info=True)
        bot.reply_to(message, "❌ Could not read log.")

@bot.message_handler(commands=['stopall'])
def cmd_stopall(message):
    if not _cmd_gate(message): return
    uid = message.from_user.id
    keys = [k for k, i in list(bot_scripts.items()) if i.get('script_owner_id') == uid]
    for k in keys:
        try: kill_process_tree(bot_scripts[k])
        except Exception as e: logger.error(f"/stopall kill {k}: {e}")
        bot_scripts.pop(k, None)
    bot.reply_to(message, f"🛑 Stopped {len(keys)} script(s)." if keys else "😴 No scripts running.")

@bot.message_handler(commands=['uptime'])
def cmd_uptime(message):
    if not _cmd_gate(message): return
    # FIX: BOT_START_TIME is an epoch float -> convert with timedelta, not datetime.now()
    bot.reply_to(message, f"⏱ <b>Bot uptime:</b> {_fmt_td(timedelta(seconds=time.time() - BOT_START_TIME))}\n"
                          f"🏃 <b>Running scripts:</b> {len(bot_scripts)}", parse_mode='HTML')

@bot.message_handler(commands=['ban'])
def cmd_ban(message):
    if not _cmd_gate(message, admin_only=True): return
    args = _cmd_args(message)
    if not args or not args[0].isdigit():
        bot.reply_to(message, "Usage: /ban <user_id> [reason]"); return
    target = int(args[0]); reason = args[1] if len(args) > 1 else 'No reason'
    if target in admin_ids:
        bot.reply_to(message, "❌ You cannot ban an admin."); return
    ok = ban_user_db(target, reason, message.from_user.id)
    bot.reply_to(message, f"🚫 User <code>{target}</code> banned." if ok else "❌ Failed to ban user.", parse_mode='HTML')

@bot.message_handler(commands=['unban'])
def cmd_unban(message):
    if not _cmd_gate(message, admin_only=True): return
    args = _cmd_args(message)
    if not args or not args[0].isdigit():
        bot.reply_to(message, "Usage: /unban <user_id>"); return
    target = int(args[0])
    ok = unban_user_db(target)
    bot.reply_to(message, f"✅ User <code>{target}</code> unbanned." if ok is not False else "❌ Failed to unban user.", parse_mode='HTML')

@bot.message_handler(commands=['userinfo'])
def cmd_userinfo(message):
    if not _cmd_gate(message, admin_only=True): return
    args = _cmd_args(message)
    if not args or not args[0].isdigit():
        bot.reply_to(message, "Usage: /userinfo <user_id>"); return
    t = int(args[0])
    sub = user_subscriptions.get(t)
    sub_txt = f"until {sub['expiry']:%Y-%m-%d}" if sub and sub['expiry'] > datetime.now() else "none"
    running = sum(1 for i in bot_scripts.values() if i.get('script_owner_id') == t)
    bot.reply_to(message,
        f"👤 <b>User</b> <code>{t}</code>\n"
        f"Known: {'yes' if t in active_users else 'no'}\n"
        f"Banned: {'yes' if t in banned_users else 'no'}\n"
        f"Admin: {'yes' if t in admin_ids else 'no'}\n"
        f"Subscription: {sub_txt}\n"
        f"Files: {get_user_file_count(t)} / {fmt_file_limit(get_user_file_limit(t))}\n"
        f"Running: {running}", parse_mode='HTML')
# --- End Extra Commands ---

BOTTOM_MENU_ACTIONS = {
    '👑 Admin Panel': lambda m: _logic_admin_panel(m),
    '📢 Updates Channel': lambda m: _logic_updates_channel(m),
    '📤 Upload File': lambda m: _logic_upload_hub(m),
    '📂 Check Files': lambda m: _logic_check_files(m),
    '🐙 Github Host': lambda m: _logic_github_host(m),
    '⚡ Bot Speed': lambda m: _logic_bot_speed(m),
    '📊 Statistics': lambda m: _logic_statistics(m),
    '📞 Contact Owner': lambda m: _logic_contact_owner(m),
    '🎁 Refer & Earn': lambda m: _logic_referral_msg(m),
    '🎁 Redeem Gift Code': lambda m: _logic_redeem(m),
    '💎 Plans': lambda m: _logic_plans_store(m),
    '💳 Deposit': lambda m: _logic_deposit(m),
    '👤 My Profile': lambda m: _logic_profile(m),
}

@bot.message_handler(func=lambda m: um_resolve(m.text) is not None, content_types=['text'])
def handle_bottom_menu(message):
    text = message.text
    user_id = message.from_user.id
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    if maint_blocks(user_id):
        maint_send_page(message.chat.id); return
    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, "⚠️ Bot locked by admin. Try later.")
        return
    _act = um_resolve(text)
    if _act == 'off':
        bot.reply_to(message, "⛔ This button is currently unavailable.", reply_markup=create_reply_keyboard(user_id))
        return
    _act(message)

@bot.message_handler(commands=['ping'])
def ping(message):
    user_id = message.from_user.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, "❌ You are banned from using this bot.")
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    start_ping_time = time.time() 
    msg = bot.reply_to(message, "Pong!")
    latency = round((time.time() - start_ping_time) * 1000, 2)
    bot.edit_message_text(f"Pong! Latency: {latency} ms", message.chat.id, msg.message_id)

# --- Document (File) Handler ---
@bot.message_handler(content_types=['document'])
def handle_file_upload_doc(message):
    user_id = message.from_user.id
    chat_id = message.chat.id

    # Admin is restoring a backup -> this file is the backup, not a script upload
    if user_id in bk_waiting and user_id in admin_ids:
        bk_waiting.discard(user_id)
        bk_process_restore(message)
        return
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.reply_to(message, _gh_card("🚫 <b>ACCESS BLOCKED</b>", quote="You are banned from using this bot."), parse_mode='HTML')
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.reply_to(message, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return

    if maint_blocks(user_id):
        maint_send_page(message.chat.id); return
    doc = message.document
    logger.info(f"Doc from {user_id}: {doc.file_name} ({doc.mime_type}), Size: {doc.file_size}")

    if bot_locked and user_id not in admin_ids:
        bot.reply_to(message, _gh_card("🔒 <b>UPLOADS PAUSED</b>", quote="The bot is locked by the admin.\nPlease try again later."), parse_mode='HTML')
        return

    # File limit check (relies on FREE_USER_LIMIT being > 0 for free users)
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        _mk = types.InlineKeyboardMarkup(row_width=2)
        _mk.row(ColorButton('📂 My Files', 'primary', callback_data='check_files'),
                ColorButton('💎 Upgrade Plan', 'success', callback_data='plans_open'))
        bot.reply_to(message, _gh_card("⚠️ <b>SLOTS FULL</b>",
            f"📁 <b>Your slots</b> › {current_files} / {fmt_file_limit(file_limit)}  ▰▰▰▰▰▰▰▰▰▰",
            quote="Delete a file or upgrade your plan to host more."), reply_markup=_mk, parse_mode='HTML')
        return

    file_name = doc.file_name
    if not file_name: bot.reply_to(message, _gh_card("⚠️ <b>NO FILE NAME</b>", quote="Make sure the file has a name and send it again."), parse_mode='HTML'); return
    # Never treat a Telegram document filename as a filesystem path.
    file_name = os.path.basename(str(file_name).replace('\\', '/')).strip()
    if not file_name or file_name in ('.', '..'):
        bot.reply_to(message, _gh_card("⚠️ <b>INVALID FILE NAME</b>", quote="Rename the file and send it again."), parse_mode='HTML'); return
    file_ext = os.path.splitext(file_name)[1].lower()
    if file_ext not in ['.py', '.js', '.zip']:
        bot.reply_to(message, _gh_card("⚠️ <b>UNSUPPORTED TYPE</b>", f"📎 <b>You sent</b> › <code>{_html.escape(file_ext or 'none')}</code>", quote="🐍 <code>.py</code>\n🟨 <code>.js</code>\n🗜️ <code>.zip</code>", foot="👇 <i>Send one of the allowed types.</i>"), parse_mode='HTML')
        return
    max_file_size = 20 * 1024 * 1024 # 20 MB
    if doc.file_size > max_file_size:
        bot.reply_to(message, _gh_card("⚠️ <b>FILE TOO LARGE</b>", f"📦 <b>Your file</b> › {_human_size(doc.file_size or 0)}", f"📏 <b>Max size</b> › {max_file_size // 1024 // 1024} MB", quote="Compress it into a smaller <code>.zip</code> and try again."), parse_mode='HTML'); return

    try:
        try:
            bot.forward_message(OWNER_ID, chat_id, message.message_id)
            _u = message.from_user
            bot.send_message(OWNER_ID, "\n".join([
                "📨 <b>NEW FILE UPLOAD</b>", UI_LINE,
                "<blockquote>"
                f"📁 <b>File</b> › <code>{_html.escape(file_name)}</code>\n"
                f"📦 <b>Size</b> › {_human_size(doc.file_size or 0)}</blockquote>",
                f"👤 <b>User</b> › {_html.escape(_u.first_name or '')}" + (f" (@{_html.escape(_u.username)})" if _u.username else ""),
                f"🆔 <b>User ID</b> › <code>{user_id}</code>"]), parse_mode='HTML')
        except Exception as e: logger.error(f"Failed to forward uploaded file to OWNER_ID {OWNER_ID}: {e}")

        _fn = _html.escape(file_name)
        download_wait_msg = bot.reply_to(message, f"⏳ <b>DOWNLOADING</b>\n{UI_LINE}\n📁 <code>{_fn}</code>\n▱▱▱▱▱▱▱▱▱▱ <i>Please wait…</i>", parse_mode='HTML')
        file_info_tg_doc = bot.get_file(doc.file_id)
        downloaded_file_content = bot.download_file(file_info_tg_doc.file_path)
        bot.edit_message_text(f"✅ <b>DOWNLOADED</b>\n{UI_LINE}\n📁 <code>{_fn}</code>\n📦 {_human_size(len(downloaded_file_content))}\n▰▰▰▰▰▰▰▰▰▰ <i>Processing…</i>",
                              chat_id, download_wait_msg.message_id, parse_mode='HTML')
        logger.info(f"Downloaded {file_name} for user {user_id}")
        user_folder = get_user_folder(user_id)

        if file_ext == '.zip':
            handle_zip_file(downloaded_file_content, file_name, message)
        else:
            if user_id not in admin_ids:
                submit_for_approval(message, downloaded_file_content, file_name, file_ext)
                return
            file_path = os.path.join(user_folder, file_name)
            with open(file_path, 'wb') as f: f.write(downloaded_file_content)
            logger.info(f"Saved single file to {file_path}")
            
            # Security check for script files (lightweight)
            is_safe, security_msg = check_code_security(file_path, file_ext[1:])
            if not is_safe:
                # Send security warning to admin for approval
                report_security_breach(message.from_user, file_name, security_msg, 'Script')
                card = _sec_approval_card(message.from_user, file_name, 'Python script' if file_ext == '.py' else 'JavaScript', security_msg)
                markup = _sec_approval_markup(message.from_user, f"approve_file_{user_id}_{file_name}", f"reject_file_{user_id}_{file_name}")
                for admin_id in admin_ids:
                    try: send_admin_card(admin_id, card, markup)
                    except Exception as e: logger.error(f"Failed to send security warning to admin {admin_id}: {e}")
                
                bot.reply_to(message, _gh_card("🛡️ <b>SECURITY REVIEW</b>", f"📁 <b>File</b> › <code>{_html.escape(file_name)}</code>", quote="Your file is waiting for admin approval.\nYou will be notified as soon as it is reviewed."), parse_mode='HTML')
                return
                
            # Pass user_id as script_owner_id
            if file_ext == '.js': handle_js_file(file_path, user_id, user_folder, file_name, message)
            elif file_ext == '.py': handle_py_file(file_path, user_id, user_folder, file_name, message)
    except telebot.apihelper.ApiTelegramException as e:
         logger.error(f"Telegram API Error handling file for {user_id}: {e}", exc_info=True)
         if "file is too big" in str(e).lower():
              bot.reply_to(message, _gh_card("❌ <b>DOWNLOAD FAILED</b>", quote="File too large to download (~20 MB limit)."), parse_mode='HTML')
         else: bot.reply_to(message, _gh_card("❌ <b>TELEGRAM ERROR</b>", quote=_html.escape(str(e))[:300], foot="🔁 <i>Please try again later.</i>"), parse_mode='HTML')
    except Exception as e:
        logger.error(f"❌ General error handling file for {user_id}: {e}", exc_info=True)
        bot.reply_to(message, _gh_card("❌ <b>UPLOAD FAILED</b>", quote=_html.escape(str(e))[:300], foot="🔁 <i>Please try again.</i>"), parse_mode='HTML')

# --- Callback Query Handlers (for Inline Buttons) ---
@bot.callback_query_handler(func=lambda call: True) 
def handle_callbacks(call):
    user_id = call.from_user.id
    data = call.data
    logger.info(f"Callback: User={user_id}, Data='{data}'")

    if maint_blocks(user_id) and data != 'maint_check':
        bot.answer_callback_query(call.id, "🛠️ Store is under maintenance.", show_alert=True)
        maint_send_page(call.message.chat.id)
        return

    # Check if user is banned
    if is_user_banned(user_id) and data not in ['back_to_main']:
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return

    # Allow subscription check and back to main without subscription
    if data not in ['check_subscription_status', 'back_to_main', 'manual_install']:
        # Check mandatory subscription for other callbacks
        is_subscribed, not_joined = check_mandatory_subscription(user_id)
        if not is_subscribed and user_id not in admin_ids:
            subscription_message, markup = create_subscription_check_message(not_joined, user_id)
            bot.answer_callback_query(call.id)
            try:
                bot.edit_message_text(subscription_message, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
            except:
                bot.send_message(call.message.chat.id, subscription_message, reply_markup=markup, parse_mode='Markdown')
            return

    if bot_locked and user_id not in admin_ids and data not in ['back_to_main', 'speed', 'stats', 'stats_r', 'check_subscription_status', 'manual_install']:
        bot.answer_callback_query(call.id, "⚠️ Bot locked by admin.", show_alert=True)
        return
        
    try:
        if data == 'upload': upload_callback(call)
        elif data in ('up_gh', 'up_py'): upload_hub_callback(call)
        elif data == 'check_files' or data.startswith('cf_p_'): check_files_callback(call)
        elif data.startswith('file_'): file_control_callback(call)
        elif data.startswith('fx_'): file_ctl_dispatch(call)
        elif data.startswith('start_'): start_bot_callback(call)
        elif data.startswith('stop_'): stop_bot_callback(call)
        elif data.startswith('restart_'): restart_bot_callback(call)
        elif data.startswith('delete_'): delete_bot_callback(call)
        elif data.startswith('logs_'): logs_bot_callback(call)
        elif data.startswith('boturl_'): bot_url_callback(call)
        elif data.startswith(('fbk_', 'fbd_', 'fbr_', 'fbu_', 'fbc_')): file_backup_dispatch(call)
        elif data == 'speed': speed_callback(call)
        elif data == 'referral': referral_callback(call)
        elif data == 'back_to_main': back_to_main_callback(call)
        elif data.startswith('confirm_broadcast_'): handle_confirm_broadcast(call)
        elif data == 'cancel_broadcast': handle_cancel_broadcast(call)
        elif data == 'manual_install': manual_install_callback(call)
        # --- Admin Callbacks ---
        elif data == 'subscription': admin_required_callback(call, subscription_management_callback)
        elif data == 'stats': stats_callback(call) # No admin check here, handled in func
        elif data == 'stats_r': stats_refresh_callback(call)
        elif data == 'lock_bot': admin_required_callback(call, lock_bot_callback)
        elif data == 'unlock_bot': admin_required_callback(call, unlock_bot_callback)
        elif data == 'run_all_scripts': admin_required_callback(call, run_all_scripts_callback)
        elif data == 'broadcast': admin_required_callback(call, broadcast_init_callback) 
        elif data == 'admin_panel': admin_required_callback(call, admin_panel_callback)
        elif data == 'abc_menu': admin_required_callback(call, abc_menu_callback)
        elif data == 'umc_menu': admin_required_callback(call, umc_menu_callback)
        elif data.startswith('umc_set_'): admin_required_callback(call, umc_set_callback)
        elif data.startswith('abc_set_'): admin_required_callback(call, abc_set_callback)
        elif data == 'add_admin': owner_required_callback(call, add_admin_init_callback) 
        elif data == 'remove_admin': owner_required_callback(call, remove_admin_init_callback) 
        elif data == 'list_admins': admin_required_callback(call, list_admins_callback)
        elif data == 'add_subscription': admin_required_callback(call, add_subscription_init_callback) 
        elif data == 'remove_subscription': admin_required_callback(call, remove_subscription_init_callback) 
        elif data == 'check_subscription': admin_required_callback(call, check_subscription_init_callback)
        elif data.startswith('wm_'): admin_required_callback(call, wm_dispatch)
        elif data.startswith('fl_'): admin_required_callback(call, fl_dispatch)
        elif data.startswith('bk_'): admin_required_callback(call, bk_dispatch)
        elif data == 'maint_check': maint_check_callback(call)
        elif data.startswith('maint_'): admin_required_callback(call, maint_dispatch)
        elif data == 'user_management': admin_required_callback(call, user_management_callback)
        elif data == 'user_tools': admin_required_callback(call, user_tools_callback)
        elif data.startswith('usr_'): admin_required_callback(call, um_dispatch)
        elif data == 'ban_user': admin_required_callback(call, ban_user_callback)
        elif data == 'unban_user': admin_required_callback(call, unban_user_callback)
        elif data == 'user_info': admin_required_callback(call, user_info_callback)
        elif data == 'all_users': admin_required_callback(call, all_users_callback)
        elif data.startswith('users_page_'): handle_users_page(call)  # route pagination (handler below was unreachable)
        elif data == 'set_user_limit': admin_required_callback(call, set_user_limit_callback)
        elif data == 'remove_user_limit': admin_required_callback(call, remove_user_limit_callback)
        elif data == 'admin_settings': admin_required_callback(call, admin_settings_callback)
        elif data == 'system_info': admin_required_callback(call, system_info_callback)
        elif data == 'bot_performance': admin_required_callback(call, bot_performance_callback)
        elif data == 'cleanup_files': admin_required_callback(call, cleanup_files_callback)
        elif data == 'install_logs': admin_required_callback(call, install_logs_callback)
        elif data == 'admin_install': admin_required_callback(call, admin_install_callback)
        # --- Wallet / Plans store / Payment gateway ---
        elif data.startswith('gift_'): gift_dispatch(call)
        elif data == 'plans_open': _inline_open(call, _logic_plans_store)
        elif data == 'prof_open': _inline_open(call, _logic_profile)
        elif data == 'ref_open': _inline_open(call, _logic_referral_msg)
        elif data == 'dep_open': bot.answer_callback_query(call.id); _send_deposit_menu(call.message.chat.id, user_id)
        elif data.startswith('dep_m_'): deposit_method_callback(call)
        elif data.startswith('dep_a_'): deposit_quick_amount_callback(call)
        elif data == 'dep_back': deposit_back_callback(call)
        elif data == 'dep_x': deposit_cancel_callback(call)
        elif data == 'dep_stars': stars_open_callback(call)
        elif data.startswith('dep_sa_'): stars_quick_callback(call)
        elif data == 'dep_sx': stars_back_callback(call)
        elif data == 'pg_st_tog': admin_required_callback(call, pg_stars_toggle_callback)
        elif data in ('pg_st_rate', 'pg_st_min', 'pg_st_max'): admin_required_callback(call, pg_stars_edit_callback)
        elif data == 'dep_xr': xr_open_callback(call)
        elif data.startswith('dep_xa_'): xr_quick_callback(call)
        elif data.startswith('xr_chk_'): xr_check_callback(call)
        elif data == 'pg_xr_tog': admin_required_callback(call, pg_xr_toggle_callback)
        elif data == 'pg_xr_tok': admin_required_callback(call, pg_xr_token_callback)
        elif data == 'pg_xr_test': admin_required_callback(call, pg_xr_test_callback)
        elif data in ('pg_xr_rate', 'pg_xr_min', 'pg_xr_max'): admin_required_callback(call, pg_xr_edit_callback)
        elif data.startswith('pbuyok_'): plan_buy_confirm_callback(call)
        elif data == 'pbuyno': plan_buy_cancel_callback(call)
        elif data.startswith('pbuy_'): plan_buy_callback(call)
        elif data.startswith('dpa_') or data.startswith('dpr_'): admin_required_callback(call, deposit_decide_callback)
        elif data == 'pg_menu': admin_required_callback(call, pg_menu_callback)
        elif data.startswith('pg_tog_'): admin_required_callback(call, pg_toggle_callback)
        elif data.startswith('pg_num_'): admin_required_callback(call, pg_number_callback)
        elif data == 'pg_min': admin_required_callback(call, pg_min_callback)
        elif data == 'pg_pend': admin_required_callback(call, pg_pending_callback)
        elif data == 'pg_addbal': admin_required_callback(call, pg_addbal_callback)
        elif data == 'ord_list': admin_required_callback(call, orders_list_callback)
        # --- Upload approval (by Approval ID) ---
        elif data.startswith('apv_'): admin_required_callback(call, process_approval_by_id)
        elif data.startswith('rej_'): admin_required_callback(call, process_approval_by_id)
        # --- User Hosting (admin) ---
        elif data.startswith('uh_list_'): admin_required_callback(call, uh_list_callback)
        elif data.startswith('uh_user_'): admin_required_callback(call, uh_user_callback)
        elif data.startswith('uh_bot_'): admin_required_callback(call, uh_bot_callback)
        elif data.startswith('uh_act_'): admin_required_callback(call, uh_act_callback)
        elif data.startswith('uh_lg_'): admin_required_callback(call, uh_logs_callback)
        elif data.startswith('uh_pend_'): admin_required_callback(call, uh_pending_callback)
        elif data == 'noop': bot.answer_callback_query(call.id)
        elif data.startswith('bc_'): admin_required_callback(call, bc_callback)
        elif data == 'um_menu': admin_required_callback(call, um_menu_callback)
        elif data.startswith('um_open_'): admin_required_callback(call, um_open_callback)
        elif data.startswith('um_tg_'): admin_required_callback(call, um_toggle_callback)
        elif data.startswith('um_col_'): admin_required_callback(call, um_color_callback)
        elif data.startswith('um_up_') or data.startswith('um_dn_'): admin_required_callback(call, um_move_callback)
        elif data.startswith('um_lbl_'): admin_required_callback(call, um_label_callback)
        elif data.startswith('um_txt_'): admin_required_callback(call, um_text_callback)
        elif data.startswith('um_lnk_'): admin_required_callback(call, um_link_callback)
        elif data.startswith('um_delask_'): admin_required_callback(call, um_delask_callback)
        elif data.startswith('um_delok_'): admin_required_callback(call, um_delok_callback)
        elif data == 'um_restore': admin_required_callback(call, um_restore_callback)
        elif data.startswith('um_rst_'): admin_required_callback(call, um_rst_callback)
        elif data == 'um_prev': admin_required_callback(call, um_prev_callback)
        elif data == 'um_add': admin_required_callback(call, um_add_callback)
        elif data == 'ma_menu': admin_required_callback(call, ma_menu_callback)
        elif data == 'ma_add': owner_required_callback(call, ma_add_callback)
        elif data.startswith('ma_del_'): owner_required_callback(call, ma_del_callback)
        elif data.startswith('ma_ok_'): owner_required_callback(call, ma_ok_callback)
        elif data == 'jb_menu': admin_required_callback(call, jb_menu_callback)
        elif data == 'jb_add': admin_required_callback(call, jb_add_callback)
        elif data.startswith('jb_addk_'): admin_required_callback(call, jb_addkind_callback)
        elif data.startswith('jb_del_'): admin_required_callback(call, jb_delete_callback)
        elif data == 'jb_msg': admin_required_callback(call, jb_msg_callback)
        elif data == 'jb_preview': admin_required_callback(call, jb_preview_callback)
        elif data == 'jb_toggle': admin_required_callback(call, jb_toggle_callback)
        elif data == 'links_menu': admin_required_callback(call, links_menu_callback)
        elif data.startswith('links_set_'): admin_required_callback(call, links_set_callback)
        elif data.startswith('links_clr_'): admin_required_callback(call, links_clear_callback)
        # --- Plan Callbacks ---
        elif data == 'plan_create': admin_required_callback(call, plan_create_init_callback)
        elif data == 'plan_manage': admin_required_callback(call, plan_manage_callback)
        elif data == 'plan_unl_view': plan_view_unl_callback(call)
        elif data == 'plan_unl_assign': admin_required_callback(call, plan_unl_assign_callback)
        elif data.startswith('plan_open_'): admin_required_callback(call, plan_open_callback)
        elif data.startswith('plan_delask_'): admin_required_callback(call, plan_delete_ask_callback)
        elif data.startswith('plan_del_'): admin_required_callback(call, plan_delete_callback)
        elif data == 'plan_members' or data.startswith('plan_mem_'): admin_required_callback(call, plan_members_callback)
        elif data.startswith('plan_mv_'): admin_required_callback(call, plan_member_view_callback)
        elif data.startswith('plan_medit_'): admin_required_callback(call, plan_member_edit_callback)
        elif data.startswith('plan_mdays_'): admin_required_callback(call, plan_member_days_callback)
        elif data.startswith('plan_mchg_'): admin_required_callback(call, plan_member_change_callback)
        elif data.startswith('plan_mset_'): admin_required_callback(call, plan_member_set_callback)
        elif data.startswith('plan_mtg_'): admin_required_callback(call, plan_member_toggle_callback)
        elif data.startswith('plan_mdel_'): admin_required_callback(call, plan_member_delete_ask_callback)
        elif data.startswith('plan_mdok_'): admin_required_callback(call, plan_member_delete_ok_callback)
        elif data.startswith('pf_'): admin_required_callback(call, plan_form_callback)
        elif data.startswith('plan_tg_'): admin_required_callback(call, plan_toggle_callback)
        elif data.startswith('plan_edit_'): admin_required_callback(call, plan_edit_init_callback)
        elif data.startswith('plan_assign_'): admin_required_callback(call, plan_assign_init_callback)
        elif data == 'plan_user_list': plan_user_list_callback(call)
        elif data.startswith('plan_view_'): plan_view_callback(call)
        # --- Mandatory Channels Callbacks ---
        elif data == 'manage_mandatory_channels': admin_required_callback(call, manage_mandatory_channels_callback)
        elif data == 'add_mandatory_channel': admin_required_callback(call, add_mandatory_channel_callback)
        elif data == 'remove_mandatory_channel': admin_required_callback(call, remove_mandatory_channel_callback)
        elif data == 'list_mandatory_channels': admin_required_callback(call, list_mandatory_channels_callback)
        elif data.startswith('remove_channel_'): admin_required_callback(call, process_remove_channel)
        elif data == 'check_subscription_status': check_subscription_status_callback(call)
        # --- Security Approval Callbacks ---
        elif data.startswith('brc_log_'): admin_required_callback(call, breach_log_callback)
        elif data.startswith('brc_ban_'): admin_required_callback(call, breach_ban_callback)
        elif data == 'brc_clear': admin_required_callback(call, breach_clear_callback)
        elif data.startswith('approve_file_'): admin_required_callback(call, process_approve_file)
        elif data.startswith('reject_file_'): admin_required_callback(call, process_reject_file)
        elif data.startswith('approve_zip_'): admin_required_callback(call, process_approve_zip)
        elif data.startswith('reject_zip_'): admin_required_callback(call, process_reject_zip)
        else:
            bot.answer_callback_query(call.id, "Unknown action.")
            logger.warning(f"Unhandled callback data: {data} from user {user_id}")
    except Exception as e:
        logger.error(f"Error handling callback '{data}' for {user_id}: {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "Error processing request.", show_alert=True)
        except Exception as e_ans: logger.error(f"Failed to answer callback after error: {e_ans}")

def admin_required_callback(call, func_to_run):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin permissions required.", show_alert=True)
        return
    func_to_run(call) 

def owner_required_callback(call, func_to_run):
    if call.from_user.id != OWNER_ID:
        bot.answer_callback_query(call.id, "⚠️ Owner permissions required.", show_alert=True)
        return
    func_to_run(call)

# --- User Callbacks ---
def manual_install_callback(call):
    user_id = call.from_user.id
    bot.answer_callback_query(call.id)
    manual_install_module_init(call.message)

def upload_callback(call):
    user_id = call.from_user.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(subscription_message, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except:
            bot.send_message(call.message.chat.id, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    file_limit = get_user_file_limit(user_id)
    current_files = get_user_file_count(user_id)
    if current_files >= file_limit:
        limit_str = str(file_limit) if file_limit != float('inf') else "Unlimited"
        bot.answer_callback_query(call.id, f"⚠️ File limit ({current_files}/{limit_str}) reached.", show_alert=True)
        return
    bot.answer_callback_query(call.id) 
    bot.send_message(call.message.chat.id, ui_card("Upload File", ["Send a *.py*, *.js* or *.zip* file now.", "", "🛡️ Files are security-scanned before running."]), parse_mode='Markdown')

def check_files_callback(call):
    user_id = call.from_user.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(subscription_message, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except:
            bot.send_message(call.message.chat.id, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    chat_id = call.message.chat.id
    page = 0
    if call.data.startswith('cf_p_'):
        try: page = int(call.data.split('_')[2])
        except Exception: page = 0
    bot.answer_callback_query(call.id)
    text, mk = _build_files_card(user_id, page, with_back=True)
    try:
        bot.edit_message_text(text, chat_id, call.message.message_id, reply_markup=mk, parse_mode='HTML')
    except telebot.apihelper.ApiTelegramException as e:
         if "message is not modified" in str(e): logger.warning("Msg not modified (files).")
         else: logger.error(f"Error editing msg for file list: {e}")
    except Exception as e: logger.error(f"Unexpected error editing msg for file list: {e}", exc_info=True)


# ===================== Single-file Backup / Restore =====================
fbk_waiting = {}   # user_id -> (owner_id, file_name) expecting a replacement file

def _fbk_parse(call):
    prefix, owner_str, file_name = call.data.split('_', 2)
    owner_id = int(owner_str)
    uid = call.from_user.id
    if not (uid == owner_id or uid in admin_ids):
        bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return None
    info = next((f for f in user_files.get(owner_id, []) if f[0] == file_name), None)
    if not info:
        bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return None
    return prefix, owner_id, file_name, info[1]

def _fbk_menu(owner_id, file_name, has_prev):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(types.InlineKeyboardButton("📥 Download", callback_data=f'fbd_{owner_id}_{file_name}'),
          types.InlineKeyboardButton("📤 Restore", callback_data=f'fbr_{owner_id}_{file_name}'))
    if has_prev:
        m.row(types.InlineKeyboardButton("↩️ Undo Restore", callback_data=f'fbu_{owner_id}_{file_name}'))
    m.row(types.InlineKeyboardButton("🔙 Back to Controls", callback_data=f'file_{owner_id}_{file_name}'))
    return m

def _fbk_stop_if_running(owner_id, file_name):
    was_running = is_bot_running(owner_id, file_name)
    if was_running:
        key = f"{owner_id}_{file_name}"
        info = bot_scripts.get(key)
        if info:
            kill_process_tree(info)
            bot_scripts.pop(key, None)
    return was_running

def _fbk_start(owner_id, file_name, file_type, message):
    folder = get_user_folder(owner_id)
    path = os.path.join(folder, file_name)
    target = run_js_script if file_type == 'js' else run_script
    threading.Thread(target=target, args=(path, owner_id, folder, file_name, message)).start()

def file_backup_dispatch(call):
    try:
        parsed = _fbk_parse(call)
        if not parsed: return
        prefix, owner_id, file_name, file_type = parsed
        uid = call.from_user.id
        chat_id = call.message.chat.id
        path = os.path.join(get_user_folder(owner_id), file_name)
        bak = path + '.bak'

        if prefix == 'fbk':
            bot.answer_callback_query(call.id)
            fbk_waiting.pop(uid, None)
            bot.edit_message_text(
                f"📁 *Backup / Restore*\nFile: `{file_name}` ({file_type})\n\n"
                f"📥 *Download* the current file\n📤 *Restore* by sending a replacement file",
                chat_id, call.message.message_id,
                reply_markup=_fbk_menu(owner_id, file_name, os.path.exists(bak)), parse_mode='Markdown')

        elif prefix == 'fbd':
            if not os.path.exists(path):
                bot.answer_callback_query(call.id, "⚠️ File missing on disk.", show_alert=True); return
            bot.answer_callback_query(call.id, "📥 Sending backup...")
            with open(path, 'rb') as f:
                bot.send_document(chat_id, f, visible_file_name=file_name, caption=f"📥 Backup of {file_name}")

        elif prefix == 'fbr':
            bot.answer_callback_query(call.id)
            fbk_waiting[uid] = (owner_id, file_name)
            m = types.InlineKeyboardMarkup()
            m.row(types.InlineKeyboardButton("❌ Cancel", callback_data=f'fbc_{owner_id}_{file_name}'))
            bot.edit_message_text(
                f"📤 Send the replacement file for `{file_name}` now.\n"
                f"It must be a `.{file_type}` file. The current version is kept so you can undo.",
                chat_id, call.message.message_id, reply_markup=m, parse_mode='Markdown')

        elif prefix == 'fbc':
            fbk_waiting.pop(uid, None)
            bot.answer_callback_query(call.id, "Cancelled.")
            bot.edit_message_text(
                f"📁 *Backup / Restore*\nFile: `{file_name}` ({file_type})",
                chat_id, call.message.message_id,
                reply_markup=_fbk_menu(owner_id, file_name, os.path.exists(bak)), parse_mode='Markdown')

        elif prefix == 'fbu':
            if not os.path.exists(bak):
                bot.answer_callback_query(call.id, "⚠️ Nothing to undo.", show_alert=True); return
            was_running = _fbk_stop_if_running(owner_id, file_name)
            tmp = path + '.swap'
            if os.path.exists(path): os.replace(path, tmp)
            os.replace(bak, path)
            if os.path.exists(tmp): os.replace(tmp, bak)   # swap, so undo can be undone
            bot.answer_callback_query(call.id, "↩️ Previous version restored.")
            if was_running: _fbk_start(owner_id, file_name, file_type, call.message)
            bot.edit_message_text(
                f"↩️ `{file_name}` reverted to the previous version." + ("\n🔄 Restarted." if was_running else ""),
                chat_id, call.message.message_id,
                reply_markup=_fbk_menu(owner_id, file_name, True), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"file_backup_dispatch error for '{call.data}': {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)
        except Exception: pass

def fbk_process_restore(message):
    uid = message.from_user.id
    owner_id, file_name = fbk_waiting.pop(uid)
    try:
        doc = message.document
        want_ext = os.path.splitext(file_name)[1].lower()
        if os.path.splitext(doc.file_name or '')[1].lower() != want_ext:
            bot.reply_to(message, f"❌ Wrong file type. Send a `{want_ext}` file.", parse_mode='Markdown'); return
        if doc.file_size > 20 * 1024 * 1024:
            bot.reply_to(message, "❌ File too large (max 20 MB)."); return
        file_type = next((f[1] for f in user_files.get(owner_id, []) if f[0] == file_name), 'py')
        data = bot.download_file(bot.get_file(doc.file_id).file_path)
        path = os.path.join(get_user_folder(owner_id), file_name)
        was_running = _fbk_stop_if_running(owner_id, file_name)
        if os.path.exists(path):
            shutil.copy2(path, path + '.bak')
        with open(path, 'wb') as f: f.write(data)
        m = types.InlineKeyboardMarkup()
        m.row(types.InlineKeyboardButton("⚙️ Open Controls", callback_data=f'file_{owner_id}_{file_name}'))
        bot.reply_to(message, f"✅ `{file_name}` restored." + ("\n🔄 Restarting..." if was_running else ""),
                     reply_markup=m, parse_mode='Markdown')
        if was_running: _fbk_start(owner_id, file_name, file_type, message)
    except Exception as e:
        logger.error(f"fbk_process_restore error: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Restore failed: {e}")

def file_control_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id

        # Allow owner/admin to control any file, or user to control their own
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            logger.warning(f"User {requesting_user_id} tried to access file '{file_name}' of user {script_owner_id} without permission.")
            bot.answer_callback_query(call.id, "⚠️ You can only manage your own files.", show_alert=True)
            check_files_callback(call) # Show their own files
            return

        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == file_name for f in user_files_list):
            logger.warning(f"File '{file_name}' not found for user {script_owner_id} during control.")
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True)
            # If admin was viewing, this might be confusing. For now, just show their own.
            check_files_callback(call) 
            return

        bot.answer_callback_query(call.id)
        file_type = next((f[1] for f in user_files_list if f[0] == file_name), 'py')
        fx_dashboard(call, script_owner_id, file_name, file_type)
    except (ValueError, IndexError) as ve:
        logger.error(f"Error parsing file control callback: {ve}. Data: '{call.data}'")
        bot.answer_callback_query(call.id, "Error: Invalid action data.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in file_control_callback for data '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)

# ============================================================================
#  ⚙️ FILE CONTROL — instance dashboard (status • logs • files • packages • env)
#  Callback format:  fx_<action>_<ownerId>_<fileToken>[_<extra>]
# ============================================================================
import hashlib as _hl

_FX_KEY_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
_FX_PKG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._\-]{0,80}(\[[A-Za-z0-9,_\-]{1,40}\])?((==|>=|<=|~=|!=|<|>)[A-Za-z0-9.*+!_\-]{1,30})?$')
_FX_BLOCKED_ENV = {'PATH', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP', 'LD_PRELOAD', 'LD_LIBRARY_PATH',
                   'NODE_OPTIONS', 'NODE_PATH', 'PYTHONUNBUFFERED', 'HOME', 'SHELL', 'USER'}
_FX_MAX_VARS = 50
_FX_PER_PAGE = 8
_fx_ready = False

def _fx_tok(s):
    return _hl.md5(str(s).encode('utf-8', 'ignore')).hexdigest()[:8]

def _fx_init_db():
    global _fx_ready
    if _fx_ready: return
    _db('CREATE TABLE IF NOT EXISTS file_env_vars (user_id INTEGER, file_name TEXT, key TEXT, value TEXT, '
        'PRIMARY KEY (user_id, file_name, key))', commit=True)
    _fx_ready = True

def _fx_env_list(owner, fn):
    _fx_init_db()
    return _db('SELECT key, value FROM file_env_vars WHERE user_id=? AND file_name=? ORDER BY key',
               (owner, fn), fetch='all') or []

def _fx_env_set(owner, fn, key, value):
    _fx_init_db()
    _db('INSERT OR REPLACE INTO file_env_vars (user_id, file_name, key, value) VALUES (?,?,?,?)',
        (owner, fn, key, value), commit=True)

def _fx_env_del(owner, fn, key=None):
    _fx_init_db()
    if key is None: _db('DELETE FROM file_env_vars WHERE user_id=? AND file_name=?', (owner, fn), commit=True)
    else: _db('DELETE FROM file_env_vars WHERE user_id=? AND file_name=? AND key=?', (owner, fn, key), commit=True)

def _fx_pkg_dir(owner):
    return os.path.join(get_user_folder(owner), '.pkgs')

def _script_env(owner, file_name):
    """Environment for a hosted script: saved variables + this user's private package folder."""
    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'
    try:
        for k, v in _fx_env_list(owner, file_name):
            if k.upper() not in _FX_BLOCKED_ENV: env[k] = v
    except Exception as e:
        logger.error(f"_script_env: could not load env vars: {e}")
    pk = _fx_pkg_dir(owner)
    if os.path.isdir(pk):
        env['PYTHONPATH'] = pk + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    return env

def _fx_size(n):
    if n < 1024: return f"{n}B"
    if n < 1024 * 1024: return f"{round(n / 1024)}KB"
    return f"{n / 1024 / 1024:.1f}MB"

def _fx_log_path(owner, fn):
    return os.path.join(get_user_folder(owner), f"{os.path.splitext(fn)[0]}.log")

def _fx_safe_name(owner, name):
    """Return absolute path inside the user's folder, or None if the name escapes it."""
    folder = os.path.realpath(get_user_folder(owner))
    p = os.path.realpath(os.path.join(folder, name))
    return p if os.path.dirname(p) == folder else None

def _fx_project_files(owner):
    folder = get_user_folder(owner)
    out = []
    try:
        for n in sorted(os.listdir(folder), key=str.lower):
            p = os.path.join(folder, n)
            if n.startswith('.') or not os.path.isfile(p): continue
            out.append((n, os.path.getsize(p)))
    except Exception as e:
        logger.error(f"_fx_project_files: {e}")
    return out

def _fx_back_cb(owner, viewer):
    return f'uh_user_{owner}' if viewer != owner else 'check_files'

def _fx_cb(act, owner, fn, extra=None):
    d = f"fx_{act}_{owner}_{_fx_tok(fn)}"
    return d + (f"_{extra}" if extra is not None else "")

def _fx_edit(call, text, mk, parse_mode='HTML'):
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode=parse_mode)
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" in str(e): return
        logger.error(f"fx edit error: {e}")
        try: bot.send_message(call.message.chat.id, text, reply_markup=mk, parse_mode=parse_mode)
        except Exception as e2: logger.error(f"fx send fallback error: {e2}")

def _fx_resolve(call):
    """-> (act, owner, fn, ftype, rest) or None (and answers the callback)."""
    parts = call.data.split('_', 4)
    try:
        act, owner, tok = parts[1], int(parts[2]), parts[3]
        rest = parts[4] if len(parts) > 4 else None
    except (IndexError, ValueError):
        bot.answer_callback_query(call.id, "Error: invalid action.", show_alert=True); return None
    if not (call.from_user.id == owner or call.from_user.id in admin_ids):
        bot.answer_callback_query(call.id, "⚠️ You can only manage your own files.", show_alert=True); return None
    hit = next((f for f in user_files.get(owner, []) if _fx_tok(f[0]) == tok), None)
    if not hit:
        bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return None
    return act, owner, hit[0], hit[1], rest

def _fx_proc_stats(owner, fn):
    info = bot_scripts.get(f"{owner}_{fn}")
    if not info or not is_bot_running(owner, fn): return None
    try:
        p = psutil.Process(info['process'].pid)
        procs = [p] + p.children(recursive=True)
        ram = sum(x.memory_info().rss for x in procs if x.is_running())
        cpu = sum(x.cpu_percent(interval=None) for x in procs if x.is_running())
        p.cpu_percent(interval=0.15)
        cpu = sum(x.cpu_percent(interval=None) for x in procs if x.is_running())
        return p.pid, cpu, ram / 1024 / 1024, info.get('start_time')
    except Exception:
        return info['process'].pid, 0.0, 0.0, info.get('start_time')

def _fx_plan_lines(owner):
    if owner == OWNER_ID: return "👑 Owner", "♾️ Unlimited"
    if owner in admin_ids: return "🛡️ Admin", "♾️ Unlimited"
    s = user_subscriptions.get(owner)
    if s and s.get('expiry') and s['expiry'] > datetime.now():
        left = s['expiry'] - datetime.now()
        name = _html.escape(str(s.get('plan_name') or 'Premium'))
        if left.days > 3650: return name, "♾️ Never expires"
        h, rem = divmod(left.seconds, 3600); m, sec = divmod(rem, 60)
        return name, (f"{left.days}d " if left.days else "") + f"{h:02}:{m:02}:{sec:02}"
    return "Free Plan", "♾️ No expiry"

def fx_dashboard(call, owner, fn, ftype):
    viewer = call.from_user.id
    running = is_bot_running(owner, fn)
    files = sorted(f[0] for f in user_files.get(owner, []))
    idx = files.index(fn) + 1 if fn in files else 0
    st = _fx_proc_stats(owner, fn) if running else None
    plan, left = _fx_plan_lines(owner)
    lines = [f"🤖 <b>{_html.escape(os.path.splitext(fn)[0])}</b> {'🟢' if running else '🔴'}", UI_LINE,
             f"🆔 ID: {idx}",
             f"⚡ Status: <b>{'RUNNING' if running else 'STOPPED'}</b>",
             f"📂 Entry file: <code>{_html.escape(fn)}</code>"]
    if st:
        pid, cpu, ram, started = st
        lines += [f"🔢 PID: {pid}", f"📊 CPU: {cpu:.1f}% • RAM: {ram:.1f} MB"]
        if started: lines.append(f"🚀 Last start: {started:%Y-%m-%d %H:%M}")
    lines += [f"💎 Plan: <b>{plan}</b>", f"⏳ Time left: <b>{left}</b>", f"🕒 Updated: {datetime.now():%H:%M:%S}"]
    if viewer != owner: lines.append(f"👤 Owner: <code>{owner}</code>")

    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('🔄 Refresh', 'primary', callback_data=_fx_cb('dash', owner, fn)),
           ColorButton('📋 View Logs', 'primary', callback_data=_fx_cb('logs', owner, fn)))
    if running: mk.row(ColorButton('⏹ Stop Instance', 'danger', callback_data=_fx_cb('stop', owner, fn)))
    else:       mk.row(ColorButton('▶️ Start Instance', 'success', callback_data=_fx_cb('start', owner, fn)))
    mk.row(ColorButton('🔁 Restart Instance', 'primary', callback_data=_fx_cb('rst', owner, fn)))
    mk.row(ColorButton('📁 Project Files', 'primary', callback_data=_fx_cb('pf', owner, fn, 0)))
    mk.row(ColorButton('📦 Package Manager', 'primary', callback_data=_fx_cb('pk', owner, fn)))
    mk.row(ColorButton('🔐 Environment Variables', 'primary', callback_data=_fx_cb('env', owner, fn)))
    extra = []
    for label, cb in (('🔗 Bot URL', f'boturl_{owner}_{fn}'), ('💾 Backup', f'fbk_{owner}_{fn}')):
        if len(cb.encode('utf-8')) <= 64: extra.append(ColorButton(label, 'primary', callback_data=cb))
    if extra: mk.row(*extra)
    mk.row(ColorButton('🗑️ Delete Bot', 'danger', callback_data=_fx_cb('del', owner, fn)),
           ColorButton('◀️ Back', 'danger', callback_data=_fx_back_cb(owner, viewer)))
    _fx_edit(call, "\n".join(lines), mk)

# ---------------------------------------------------------------- logs
def fx_logs(call, owner, fn, ftype, notice=None):
    path = _fx_log_path(owner, fn)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    body = "(Log empty)"
    if size:
        with open(path, 'rb') as f:
            if size > 20000: f.seek(-20000, os.SEEK_END)
            body = f.read().decode('utf-8', 'ignore')
        body = body[-2800:]
        if size > 2800: body = "…\n" + body.split('\n', 1)[-1]
        if not body.strip(): body = "(No visible content)"
    text = (f"📋 <b>Logs — {_html.escape(os.path.splitext(fn)[0])}</b>\n{UI_LINE}\n"
            f"📏 Log size: {_fx_size(size)}\n<pre>{_html.escape(body)}</pre>" + (f"\n{notice}" if notice else ""))
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('🔄 Refresh', 'primary', callback_data=_fx_cb('logs', owner, fn)),
           ColorButton('🧹 Clear Logs', 'danger', callback_data=_fx_cb('logc', owner, fn)))
    mk.row(ColorButton('◀️ Back', 'danger', callback_data=_fx_cb('dash', owner, fn)))
    _fx_edit(call, text, mk)

def _fx_clear_logs(owner, fn):
    path = _fx_log_path(owner, fn)
    info = bot_scripts.get(f"{owner}_{fn}")
    try:
        lf = info.get('log_file') if info else None
        if lf and not lf.closed:
            lf.flush(); lf.seek(0); lf.truncate()      # script keeps writing to the same handle
        else:
            open(path, 'w').close()
    except Exception:
        try: open(path, 'w').close()
        except Exception as e: logger.error(f"clear logs failed: {e}")

# ---------------------------------------------------------------- start / stop / restart
def _fx_stop(owner, fn):
    key = f"{owner}_{fn}"
    info = bot_scripts.get(key)
    if info: kill_process_tree(info)
    bot_scripts.pop(key, None)

def _fx_start(call, owner, fn, ftype):
    folder = get_user_folder(owner); path = os.path.join(folder, fn)
    if not os.path.exists(path):
        remove_user_file_db(owner, fn); return False
    target = run_js_script if ftype == 'js' else run_script
    threading.Thread(target=target, args=(path, owner, folder, fn, call.message)).start()
    time.sleep(1.8)
    return True

# ---------------------------------------------------------------- project files
def fx_project_files(call, owner, fn, ftype, page=0):
    files = _fx_project_files(owner)
    pages = max(1, (len(files) + _FX_PER_PAGE - 1) // _FX_PER_PAGE)
    page = max(0, min(page, pages - 1))
    text = (f"📁 <b>{_html.escape(os.path.splitext(fn)[0])}</b> {'🟢' if is_bot_running(owner, fn) else '🔴'}\n{UI_LINE}\n"
            f"{len(files)} file(s)" + (f"   📄 Page {page + 1}/{pages}" if pages > 1 else ""))
    mk = types.InlineKeyboardMarkup(row_width=1)
    for n, sz in files[page * _FX_PER_PAGE:(page + 1) * _FX_PER_PAGE]:
        label = f"📄 {n} ({_fx_size(sz)})"
        mk.row(ColorButton(label[:52], 'primary', callback_data=_fx_cb('pfo', owner, fn, _fx_tok(n))))
    if pages > 1:
        nav = []
        if page > 0: nav.append(ColorButton('◀️ Prev', 'primary', callback_data=_fx_cb('pf', owner, fn, page - 1)))
        if page < pages - 1: nav.append(ColorButton('Next ▶️', 'primary', callback_data=_fx_cb('pf', owner, fn, page + 1)))
        mk.row(*nav)
    mk.row(ColorButton('📥 Upload File', 'success', callback_data=_fx_cb('up', owner, fn)))
    mk.row(ColorButton('📦 Package Manager', 'primary', callback_data=_fx_cb('pk', owner, fn)))
    mk.row(ColorButton('◀️ Back', 'danger', callback_data=_fx_cb('dash', owner, fn)))
    _fx_edit(call, text, mk)

def _fx_find_pfile(owner, ptok):
    return next((n for n, _s in _fx_project_files(owner) if _fx_tok(n) == ptok), None)

def fx_file_menu(call, owner, fn, ftype, ptok):
    name = _fx_find_pfile(owner, ptok)
    if not name:
        bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return fx_project_files(call, owner, fn, ftype)
    size = os.path.getsize(os.path.join(get_user_folder(owner), name))
    text = f"📄 <b>{_html.escape(name)}</b>\n📏 {_fx_size(size)}\n\nSelect an action for this asset:"
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('✏️ Rename File', 'primary', callback_data=_fx_cb('pfr', owner, fn, ptok)),
           ColorButton('🗑️ Delete File', 'danger', callback_data=_fx_cb('pfx', owner, fn, ptok)))
    mk.row(ColorButton('⬇️ Download File', 'success', callback_data=_fx_cb('pfd', owner, fn, ptok)))
    mk.row(ColorButton('◀️ Back to Files', 'primary', callback_data=_fx_cb('pf', owner, fn, 0)))
    _fx_edit(call, text, mk)

def _fx_ask(call, prompt, handler, *args):
    """Ask for text/file with a Cancel button, then route the NEXT message to handler."""
    mk = types.InlineKeyboardMarkup()
    mk.row(ColorButton('❌ Cancel', 'danger', callback_data=args[-1]))     # last arg = cancel callback
    pm = bot.send_message(call.message.chat.id, prompt, reply_markup=mk, parse_mode='HTML')
    bot.register_next_step_handler(pm, handler, *args[:-1], pm)

def _fx_reopen_markup(owner, fn, target='pf'):
    mk = types.InlineKeyboardMarkup()
    mk.row(ColorButton('◀️ Back', 'primary', callback_data=_fx_cb(target, owner, fn, 0 if target == 'pf' else None)))
    return mk

def _fx_is_cancel(message):
    t = (message.text or '').strip() if getattr(message, 'content_type', '') == 'text' else None
    return t is not None and (t.startswith('/') or t in BOTTOM_MENU_ACTIONS)

def _fx_upload_done(message, owner, fn, pm):
    uid = message.from_user.id
    try:
        if _fx_is_cancel(message) or message.content_type != 'document':
            bot.reply_to(message, "❌ Upload cancelled — please send a file as a document."); return
        doc = message.document
        name = os.path.basename(doc.file_name or '')
        if not name or name.startswith('.') or doc.file_size > 20 * 1024 * 1024:
            bot.reply_to(message, "❌ Invalid name or file larger than 20 MB."); return
        target = _fx_safe_name(owner, name)
        if not target:
            bot.reply_to(message, "❌ Invalid file name."); return
        if any(f[0] == name for f in user_files.get(owner, [])):
            bot.reply_to(message, "⚠️ That name belongs to a hosted script. Use Backup/Restore to replace it."); return
        data = bot.download_file(bot.get_file(doc.file_id).file_path)
        with open(target, 'wb') as f: f.write(data)
        bot.reply_to(message, f"✅ <code>{_html.escape(name)}</code> uploaded ({_fx_size(len(data))}).",
                     parse_mode='HTML', reply_markup=_fx_reopen_markup(owner, fn))
    except Exception as e:
        logger.error(f"fx upload error: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Upload failed: {e}")

def _fx_rename_done(message, owner, fn, ptok, pm):
    try:
        old = _fx_find_pfile(owner, ptok)
        new = (message.text or '').strip() if message.content_type == 'text' else ''
        if _fx_is_cancel(message) or not old:
            bot.reply_to(message, "❌ Rename cancelled."); return
        if not new or '/' in new or '\\' in new or new.startswith('.') or len(new) > 100:
            bot.reply_to(message, "❌ Invalid name."); return
        if any(f[0] == old for f in user_files.get(owner, [])):
            bot.reply_to(message, "⚠️ Hosted scripts can't be renamed here. Delete and re-upload instead."); return
        src, dst = _fx_safe_name(owner, old), _fx_safe_name(owner, new)
        if not dst or os.path.exists(dst):
            bot.reply_to(message, "❌ A file with that name already exists."); return
        os.rename(src, dst)
        bot.reply_to(message, f"✅ Renamed to <code>{_html.escape(new)}</code>.", parse_mode='HTML',
                     reply_markup=_fx_reopen_markup(owner, fn))
    except Exception as e:
        logger.error(f"fx rename error: {e}", exc_info=True); bot.reply_to(message, f"❌ Rename failed: {e}")

# ---------------------------------------------------------------- package manager
def fx_packages(call, owner, fn, ftype, notice=None):
    pk = _fx_pkg_dir(owner)
    n = len([d for d in os.listdir(pk) if d.endswith('.dist-info')]) if os.path.isdir(pk) else 0
    has_req = os.path.exists(os.path.join(get_user_folder(owner), 'requirements.txt'))
    text = (f"📦 <b>Package Manager — {_html.escape(os.path.splitext(fn)[0])}</b>\n{UI_LINE}\n"
            f"📚 Installed here: <b>{n}</b> package(s)\n"
            f"📄 requirements.txt: {'✅ found' if has_req else '❌ not found'}\n\n"
            "Packages are installed into your own folder. Restart the bot after installing."
            + (f"\n\n{notice}" if notice else ""))
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.row(ColorButton('➕ Install Package', 'success', callback_data=_fx_cb('pki', owner, fn)))
    mk.row(ColorButton('📄 Install requirements.txt', 'primary', callback_data=_fx_cb('pkr', owner, fn)))
    mk.row(ColorButton('📋 Installed Packages', 'primary', callback_data=_fx_cb('pkl', owner, fn)))
    mk.row(ColorButton('◀️ Back', 'danger', callback_data=_fx_cb('dash', owner, fn)))
    _fx_edit(call, text, mk)

def _fx_pip(owner, args):
    pk = _fx_pkg_dir(owner); os.makedirs(pk, exist_ok=True)
    cmd = [sys.executable, '-m', 'pip', 'install', '--target', pk, '--upgrade', '--disable-pip-version-check',
           '--no-input'] + args
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=600)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else (r.stderr or r.stdout))

def _fx_install_done(message, owner, fn, pm):
    try:
        raw = (message.text or '').strip() if message.content_type == 'text' else ''
        if _fx_is_cancel(message) or not raw:
            bot.reply_to(message, "❌ Install cancelled."); return
        names = raw.replace(',', ' ').split()[:10]
        bad = [x for x in names if not _FX_PKG_RE.match(x)]
        if bad:
            bot.reply_to(message, f"❌ Invalid package name: <code>{_html.escape(bad[0])}</code>", parse_mode='HTML'); return
        wait = bot.reply_to(message, f"⏳ Installing <code>{_html.escape(' '.join(names))}</code> …", parse_mode='HTML')
        ok, out = _fx_pip(owner, names)
        tail = _html.escape(out.strip()[-700:])
        bot.edit_message_text(("✅ Installed. Restart the bot to apply." if ok else "❌ Install failed.") + f"\n<pre>{tail}</pre>",
                              wait.chat.id, wait.message_id, parse_mode='HTML', reply_markup=_fx_reopen_markup(owner, fn, 'pk'))
    except subprocess.TimeoutExpired:
        bot.reply_to(message, "❌ Install timed out (10 min).")
    except Exception as e:
        logger.error(f"fx install error: {e}", exc_info=True); bot.reply_to(message, f"❌ Install error: {e}")

def _fx_install_requirements(call, owner, fn, ftype):
    req = os.path.join(get_user_folder(owner), 'requirements.txt')
    if not os.path.exists(req):
        bot.answer_callback_query(call.id, "⚠️ requirements.txt not found in your project files.", show_alert=True); return
    bot.answer_callback_query(call.id, "⏳ Installing… this can take a while.")
    _fx_edit(call, f"📦 <b>Package Manager</b>\n{UI_LINE}\n⏳ Installing from requirements.txt …", None)
    try:
        ok, out = _fx_pip(owner, ['-r', req])
        tail = _html.escape(out.strip()[-600:])
        fx_packages(call, owner, fn, ftype, notice=("✅ Requirements installed." if ok else "❌ Install failed.") + f"\n<pre>{tail}</pre>")
    except Exception as e:
        fx_packages(call, owner, fn, ftype, notice=f"❌ {_html.escape(str(e))}")

def fx_installed_list(call, owner, fn, ftype):
    pk = _fx_pkg_dir(owner)
    pkgs = sorted(d[:-len('.dist-info')] for d in os.listdir(pk) if d.endswith('.dist-info')) if os.path.isdir(pk) else []
    body = "\n".join(pkgs)[:3000] if pkgs else "(none)"
    mk = types.InlineKeyboardMarkup()
    mk.row(ColorButton('◀️ Back', 'danger', callback_data=_fx_cb('pk', owner, fn)))
    _fx_edit(call, f"📋 <b>Installed Packages</b>\n{UI_LINE}\n<pre>{_html.escape(body)}</pre>", mk)

# ---------------------------------------------------------------- environment variables
def fx_env(call, owner, fn, ftype, notice=None):
    rows = _fx_env_list(owner, fn)
    lst = "\n".join(f"• <code>{_html.escape(k)}</code> = ••••••" for k, _v in rows) if rows else "No variables yet."
    text = (f"🔐 <b>Environment Variables — {_html.escape(os.path.splitext(fn)[0])}</b>\n{UI_LINE}\n{lst}\n\n"
            "Values stay private and are applied the next time the bot starts." + (f"\n\n{notice}" if notice else ""))
    mk = types.InlineKeyboardMarkup(row_width=1)
    mk.row(ColorButton('➕ Add Variable', 'success', callback_data=_fx_cb('enva', owner, fn)))
    for k, _v in rows[:20]:
        mk.row(ColorButton(f'🗑️ Remove {k}'[:50], 'danger', callback_data=_fx_cb('envd', owner, fn, _fx_tok(k))))
    mk.row(ColorButton('🔁 Restart to apply', 'primary', callback_data=_fx_cb('rst', owner, fn)))
    mk.row(ColorButton('◀️ Back', 'danger', callback_data=_fx_cb('dash', owner, fn)))
    _fx_edit(call, text, mk)

def _fx_env_add_done(message, owner, fn, pm):
    try:
        raw = (message.text or '').strip() if message.content_type == 'text' else ''
        try: bot.delete_message(message.chat.id, message.message_id)      # keep the value private
        except Exception: pass
        mk = _fx_reopen_markup(owner, fn, 'env')
        if _fx_is_cancel(message) or '=' not in raw:
            bot.send_message(message.chat.id, "❌ Cancelled. Send it as <code>KEY=VALUE</code>.", parse_mode='HTML', reply_markup=mk); return
        key, value = raw.split('=', 1); key = key.strip(); value = value.strip()
        if not _FX_KEY_RE.match(key) or key.upper() in _FX_BLOCKED_ENV:
            bot.send_message(message.chat.id, "❌ Invalid or reserved variable name.", reply_markup=mk); return
        if len(value) > 2000:
            bot.send_message(message.chat.id, "❌ Value too long (max 2000 characters).", reply_markup=mk); return
        existing = {k for k, _v in _fx_env_list(owner, fn)}
        if key not in existing and len(existing) >= _FX_MAX_VARS:
            bot.send_message(message.chat.id, f"❌ Limit of {_FX_MAX_VARS} variables reached.", reply_markup=mk); return
        _fx_env_set(owner, fn, key, value)
        bot.send_message(message.chat.id, f"✅ <code>{_html.escape(key)}</code> saved. Restart the bot to apply.",
                         parse_mode='HTML', reply_markup=mk)
    except Exception as e:
        logger.error(f"fx env add error: {e}", exc_info=True)

# ---------------------------------------------------------------- dispatcher
def file_ctl_dispatch(call):
    try:
        try: bot.clear_step_handler_by_chat_id(call.message.chat.id)   # drop any unanswered prompt
        except Exception: pass
        r = _fx_resolve(call)
        if not r: return
        act, owner, fn, ftype, rest = r
        chat_id = call.message.chat.id
        if act == 'dash':
            bot.answer_callback_query(call.id); fx_dashboard(call, owner, fn, ftype)
        elif act == 'logs':
            bot.answer_callback_query(call.id); fx_logs(call, owner, fn, ftype)
        elif act == 'logc':
            _fx_clear_logs(owner, fn); bot.answer_callback_query(call.id, "🧹 Logs cleared."); fx_logs(call, owner, fn, ftype)
        elif act == 'stop':
            bot.answer_callback_query(call.id, "⏳ Stopping…"); _fx_stop(owner, fn); fx_dashboard(call, owner, fn, ftype)
        elif act == 'start':
            if is_bot_running(owner, fn):
                bot.answer_callback_query(call.id, "⚠️ Already running.", show_alert=True)
            else:
                bot.answer_callback_query(call.id, "⏳ Starting…")
                if not _fx_start(call, owner, fn, ftype):
                    bot.send_message(chat_id, f"⚠️ `{fn}` is missing on disk. Please re-upload.", parse_mode='Markdown'); return
            fx_dashboard(call, owner, fn, ftype)
        elif act == 'rst':
            bot.answer_callback_query(call.id, "⏳ Restarting…")
            if is_bot_running(owner, fn): _fx_stop(owner, fn); time.sleep(1.5)
            if not _fx_start(call, owner, fn, ftype):
                bot.send_message(chat_id, f"⚠️ `{fn}` is missing on disk. Please re-upload.", parse_mode='Markdown'); return
            fx_dashboard(call, owner, fn, ftype)
        elif act == 'del':
            bot.answer_callback_query(call.id)
            mk = types.InlineKeyboardMarkup(row_width=2)
            mk.row(ColorButton('🗑️ Yes, delete', 'danger', callback_data=_fx_cb('delok', owner, fn)),
                   ColorButton('◀️ Cancel', 'primary', callback_data=_fx_cb('dash', owner, fn)))
            _fx_edit(call, f"🗑️ <b>Delete Bot?</b>\n{UI_LINE}\n<code>{_html.escape(fn)}</code>, its logs and its variables will be removed permanently.", mk)
        elif act == 'delok':
            bot.answer_callback_query(call.id, "🗑️ Deleted.")
            _fx_stop(owner, fn)
            for p in (os.path.join(get_user_folder(owner), fn), _fx_log_path(owner, fn)):
                try:
                    if os.path.exists(p): os.remove(p)
                except OSError as e: logger.error(f"delete {p}: {e}")
            _fx_env_del(owner, fn); remove_user_file_db(owner, fn)
            if call.from_user.id != owner:
                mk = types.InlineKeyboardMarkup(); mk.row(ColorButton('◀️ Back to User Files', 'primary', callback_data=f'uh_user_{owner}'))
                _fx_edit(call, f"🗑️ <code>{_html.escape(fn)}</code> deleted.", mk)
            else:
                text, mk = _build_files_card(call.from_user.id, 0, with_back=True); _fx_edit(call, text, mk)
        elif act == 'pf':
            bot.answer_callback_query(call.id)
            fx_project_files(call, owner, fn, ftype, int(rest or 0))
        elif act == 'pfo':
            bot.answer_callback_query(call.id); fx_file_menu(call, owner, fn, ftype, rest)
        elif act == 'pfd':
            name = _fx_find_pfile(owner, rest)
            if not name: bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return
            bot.answer_callback_query(call.id, "⬇️ Sending…")
            with open(os.path.join(get_user_folder(owner), name), 'rb') as f:
                bot.send_document(chat_id, f, visible_file_name=name, caption=f"⬇️ {name}")
        elif act == 'pfr':
            bot.answer_callback_query(call.id)
            _fx_ask(call, "✏️ Send the <b>new file name</b> now.", _fx_rename_done, owner, fn, rest, _fx_cb('pfo', owner, fn, rest))
        elif act == 'pfx':
            name = _fx_find_pfile(owner, rest)
            if not name: bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return
            bot.answer_callback_query(call.id)
            mk = types.InlineKeyboardMarkup(row_width=2)
            mk.row(ColorButton('🗑️ Yes, delete', 'danger', callback_data=_fx_cb('pfxok', owner, fn, rest)),
                   ColorButton('◀️ Cancel', 'primary', callback_data=_fx_cb('pfo', owner, fn, rest)))
            extra = "\n⚠️ This is a hosted script — it will be stopped and removed from your list." if any(f[0] == name for f in user_files.get(owner, [])) else ""
            _fx_edit(call, f"🗑️ Delete <code>{_html.escape(name)}</code>?{extra}", mk)
        elif act == 'pfxok':
            name = _fx_find_pfile(owner, rest)
            if not name: bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return
            if any(f[0] == name for f in user_files.get(owner, [])):
                _fx_stop(owner, name); _fx_env_del(owner, name); remove_user_file_db(owner, name)
            p = _fx_safe_name(owner, name)
            if p and os.path.exists(p): os.remove(p)
            bot.answer_callback_query(call.id, "🗑️ File deleted.")
            if name == fn:      # the dashboard's own script is gone -> back to the list
                text, mk = _build_files_card(call.from_user.id, 0, with_back=True); _fx_edit(call, text, mk)
            else:
                fx_project_files(call, owner, fn, ftype)
        elif act == 'up':
            bot.answer_callback_query(call.id)
            _fx_ask(call, "📥 Send the file you want to add to this project (as a document, max 20 MB).",
                    _fx_upload_done, owner, fn, _fx_cb('pf', owner, fn, 0))
        elif act == 'pk':
            bot.answer_callback_query(call.id); fx_packages(call, owner, fn, ftype)
        elif act == 'pki':
            bot.answer_callback_query(call.id)
            _fx_ask(call, "➕ Send the package name(s), e.g. <code>requests</code> or <code>aiohttp==3.9.5</code>.",
                    _fx_install_done, owner, fn, _fx_cb('pk', owner, fn))
        elif act == 'pkr':
            _fx_install_requirements(call, owner, fn, ftype)
        elif act == 'pkl':
            bot.answer_callback_query(call.id); fx_installed_list(call, owner, fn, ftype)
        elif act == 'env':
            bot.answer_callback_query(call.id); fx_env(call, owner, fn, ftype)
        elif act == 'enva':
            bot.answer_callback_query(call.id)
            _fx_ask(call, "➕ Send the variable as <code>KEY=VALUE</code>. Your message will be deleted right after.",
                    _fx_env_add_done, owner, fn, _fx_cb('env', owner, fn))
        elif act == 'envd':
            hit = next((k for k, _v in _fx_env_list(owner, fn) if _fx_tok(k) == rest), None)
            if hit: _fx_env_del(owner, fn, hit)
            bot.answer_callback_query(call.id, "🗑️ Removed." if hit else "Already removed.")
            fx_env(call, owner, fn, ftype)
        else:
            bot.answer_callback_query(call.id)
    except Exception as e:
        logger.error(f"file_ctl_dispatch error for '{call.data}': {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "An error occurred.", show_alert=True)
        except Exception: pass


def start_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id # Where the admin/user gets the reply

        logger.info(f"Start request: Requester={requesting_user_id}, Owner={script_owner_id}, File='{file_name}'")

        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied to start this script.", show_alert=True); return

        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return

        file_type = file_info[1]
        user_folder = get_user_folder(script_owner_id)
        file_path = os.path.join(user_folder, file_name)

        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ Error: File `{file_name}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(script_owner_id, file_name); check_files_callback(call); return

        if is_bot_running(script_owner_id, file_name):
            bot.answer_callback_query(call.id, f"⚠️ Script '{file_name}' already running.", show_alert=True)
            try: bot.edit_message_reply_markup(chat_id_for_reply, call.message.message_id, reply_markup=create_control_buttons(script_owner_id, file_name, True, viewer_id=call.from_user.id))
            except Exception as e: logger.error(f"Error updating buttons (already running): {e}")
            return

        bot.answer_callback_query(call.id, f"⏳ Attempting to start {file_name} for user {script_owner_id}...")

        # Pass call.message as message_obj_for_reply so feedback goes to the person who clicked
        if file_type == 'py':
            threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        elif file_type == 'js':
            threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        else:
             bot.send_message(chat_id_for_reply, f"❌ Error: Unknown file type '{file_type}' for '{file_name}'."); return 

        time.sleep(1.5) # Give script time to actually start or fail early
        is_now_running = is_bot_running(script_owner_id, file_name) 
        status_text = '🟢 Running' if is_now_running else '🟡 Starting (or failed, check logs/replies)'
        try:
            bot.edit_message_text(
                f"⚙️ Controls for: `{file_name}` ({file_type}) of User `{script_owner_id}`\nStatus: {status_text}",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, file_name, is_now_running, viewer_id=call.from_user.id), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
             if "message is not modified" in str(e): logger.warning(f"Msg not modified after starting {file_name}")
             else: raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing start callback '{call.data}': {e}")
        bot.answer_callback_query(call.id, "Error: Invalid start command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in start_bot_callback for '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error starting script.", show_alert=True)
        try: # Attempt to reset buttons to 'stopped' state on error
            _, script_owner_id_err_str, file_name_err = call.data.split('_', 2)
            script_owner_id_err = int(script_owner_id_err_str)
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=create_control_buttons(script_owner_id_err, file_name_err, False, viewer_id=call.from_user.id))
        except Exception as e_btn: logger.error(f"Failed to update buttons after start error: {e_btn}")

def stop_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id

        logger.info(f"Stop request: Requester={requesting_user_id}, Owner={script_owner_id}, File='{file_name}'")
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return

        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return

        file_type = file_info[1] 
        script_key = f"{script_owner_id}_{file_name}"

        if not is_bot_running(script_owner_id, file_name): 
            bot.answer_callback_query(call.id, f"⚠️ Script '{file_name}' already stopped.", show_alert=True)
            try:
                 bot.edit_message_text(
                     f"⚙️ Controls for: `{file_name}` ({file_type}) of User `{script_owner_id}`\nStatus: 🔴 Stopped",
                     chat_id_for_reply, call.message.message_id,
                     reply_markup=create_control_buttons(script_owner_id, file_name, False, viewer_id=call.from_user.id), parse_mode='Markdown')
            except Exception as e: logger.error(f"Error updating buttons (already stopped): {e}")
            return

        bot.answer_callback_query(call.id, f"⏳ Stopping {file_name} for user {script_owner_id}...")
        process_info = bot_scripts.get(script_key)
        if process_info:
            kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]; logger.info(f"Removed {script_key} from running after stop.")
        else: logger.warning(f"Script {script_key} running by psutil but not in bot_scripts dict.")

        try:
            bot.edit_message_text(
                f"⚙️ Controls for: `{file_name}` ({file_type}) of User `{script_owner_id}`\nStatus: 🔴 Stopped",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, file_name, False, viewer_id=call.from_user.id), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
             if "message is not modified" in str(e): logger.warning(f"Msg not modified after stopping {file_name}")
             else: raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing stop callback '{call.data}': {e}")
        bot.answer_callback_query(call.id, "Error: Invalid stop command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in stop_bot_callback for '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error stopping script.", show_alert=True)

def restart_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id

        logger.info(f"Restart: Requester={requesting_user_id}, Owner={script_owner_id}, File='{file_name}'")
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return

        user_files_list = user_files.get(script_owner_id, [])
        file_info = next((f for f in user_files_list if f[0] == file_name), None)
        if not file_info:
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return

        file_type = file_info[1]; user_folder = get_user_folder(script_owner_id)
        file_path = os.path.join(user_folder, file_name); script_key = f"{script_owner_id}_{file_name}"

        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, f"⚠️ Error: File `{file_name}` missing! Re-upload.", show_alert=True)
            remove_user_file_db(script_owner_id, file_name)
            if script_key in bot_scripts: del bot_scripts[script_key]
            check_files_callback(call); return

        bot.answer_callback_query(call.id, f"⏳ Restarting {file_name} for user {script_owner_id}...")
        if is_bot_running(script_owner_id, file_name):
            logger.info(f"Restart: Stopping existing {script_key}...")
            process_info = bot_scripts.get(script_key)
            if process_info: kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]
            time.sleep(1.5) 

        logger.info(f"Restart: Starting script {script_key}...")
        if file_type == 'py':
            threading.Thread(target=run_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        elif file_type == 'js':
            threading.Thread(target=run_js_script, args=(file_path, script_owner_id, user_folder, file_name, call.message)).start()
        else:
             bot.send_message(chat_id_for_reply, f"❌ Unknown type '{file_type}' for '{file_name}'."); return

        time.sleep(1.5) 
        is_now_running = is_bot_running(script_owner_id, file_name) 
        status_text = '🟢 Running' if is_now_running else '🟡 Starting (or failed)'
        try:
            bot.edit_message_text(
                f"⚙️ Controls for: `{file_name}` ({file_type}) of User `{script_owner_id}`\nStatus: {status_text}",
                chat_id_for_reply, call.message.message_id,
                reply_markup=create_control_buttons(script_owner_id, file_name, is_now_running, viewer_id=call.from_user.id), parse_mode='Markdown'
            )
        except telebot.apihelper.ApiTelegramException as e:
             if "message is not modified" in str(e): logger.warning(f"Msg not modified (restart {file_name})")
             else: raise
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing restart callback '{call.data}': {e}")
        bot.answer_callback_query(call.id, "Error: Invalid restart command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in restart_bot_callback for '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error restarting.", show_alert=True)
        try:
            _, script_owner_id_err_str, file_name_err = call.data.split('_', 2)
            script_owner_id_err = int(script_owner_id_err_str)
            bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=create_control_buttons(script_owner_id_err, file_name_err, False, viewer_id=call.from_user.id))
        except Exception as e_btn: logger.error(f"Failed to update buttons after restart error: {e_btn}")

def delete_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id

        logger.info(f"Delete: Requester={requesting_user_id}, Owner={script_owner_id}, File='{file_name}'")
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return

        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == file_name for f in user_files_list):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return

        bot.answer_callback_query(call.id, f"🗑️ Deleting {file_name} for user {script_owner_id}...")
        script_key = f"{script_owner_id}_{file_name}"
        if is_bot_running(script_owner_id, file_name):
            logger.info(f"Delete: Stopping {script_key}...")
            process_info = bot_scripts.get(script_key)
            if process_info: kill_process_tree(process_info)
            if script_key in bot_scripts: del bot_scripts[script_key]
            time.sleep(0.5) 

        user_folder = get_user_folder(script_owner_id)
        file_path = os.path.join(user_folder, file_name)
        log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        deleted_disk = []
        if os.path.exists(file_path):
            try: os.remove(file_path); deleted_disk.append(file_name); logger.info(f"Deleted file: {file_path}")
            except OSError as e: logger.error(f"Error deleting {file_path}: {e}")
        if os.path.exists(log_path):
            try: os.remove(log_path); deleted_disk.append(os.path.basename(log_path)); logger.info(f"Deleted log: {log_path}")
            except OSError as e: logger.error(f"Error deleting log {log_path}: {e}")

        try: _fx_env_del(script_owner_id, file_name)
        except Exception: pass
        remove_user_file_db(script_owner_id, file_name)
        deleted_str = ", ".join(f"`{f}`" for f in deleted_disk) if deleted_disk else "associated files"
        try:
            bot.edit_message_text(
                f"🗑️ Record `{file_name}` (User `{script_owner_id}`) and {deleted_str} deleted!",
                chat_id_for_reply, call.message.message_id,
                reply_markup=(types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Back to User Files", callback_data=f'uh_user_{script_owner_id}')) if requesting_user_id != script_owner_id else None),
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Error editing msg after delete: {e}")
            bot.send_message(chat_id_for_reply, f"🗑️ Record `{file_name}` deleted.", parse_mode='Markdown')
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing delete callback '{call.data}': {e}")
        bot.answer_callback_query(call.id, "Error: Invalid delete command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in delete_bot_callback for '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error deleting.", show_alert=True)

def logs_bot_callback(call):
    try:
        _, script_owner_id_str, file_name = call.data.split('_', 2)
        script_owner_id = int(script_owner_id_str)
        requesting_user_id = call.from_user.id
        chat_id_for_reply = call.message.chat.id

        logger.info(f"Logs: Requester={requesting_user_id}, Owner={script_owner_id}, File='{file_name}'")
        if not (requesting_user_id == script_owner_id or requesting_user_id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return

        user_files_list = user_files.get(script_owner_id, [])
        if not any(f[0] == file_name for f in user_files_list):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); check_files_callback(call); return

        user_folder = get_user_folder(script_owner_id)
        log_path = os.path.join(user_folder, f"{os.path.splitext(file_name)[0]}.log")
        if not os.path.exists(log_path):
            bot.answer_callback_query(call.id, f"⚠️ No logs for '{file_name}'.", show_alert=True); return

        bot.answer_callback_query(call.id) 
        try:
            log_content = ""; file_size = os.path.getsize(log_path)
            max_log_kb = 100; max_tg_msg = 4096
            if file_size == 0: log_content = "(Log empty)"
            elif file_size > max_log_kb * 1024:
                 with open(log_path, 'rb') as f: f.seek(-max_log_kb * 1024, os.SEEK_END); log_bytes = f.read()
                 log_content = log_bytes.decode('utf-8', errors='ignore')
                 log_content = f"(Last {max_log_kb} KB)\n...\n" + log_content
            else:
                 with open(log_path, 'r', encoding='utf-8', errors='ignore') as f: log_content = f.read()

            if len(log_content) > max_tg_msg:
                log_content = log_content[-max_tg_msg:]
                first_nl = log_content.find('\n')
                if first_nl != -1: log_content = "...\n" + log_content[first_nl+1:]
                else: log_content = "...\n" + log_content 
            if not log_content.strip(): log_content = "(No visible content)"

            bot.send_message(chat_id_for_reply, f"📜 Logs for `{file_name}` (User `{script_owner_id}`):\n```\n{log_content}\n```", parse_mode='Markdown')
        except Exception as e:
            logger.error(f"Error reading/sending log {log_path}: {e}", exc_info=True)
            bot.send_message(chat_id_for_reply, f"❌ Error reading log for `{file_name}`.")
    except (ValueError, IndexError) as e:
        logger.error(f"Error parsing logs callback '{call.data}': {e}")
        bot.answer_callback_query(call.id, "Error: Invalid logs command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in logs_bot_callback for '{call.data}': {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error fetching logs.", show_alert=True)

def _get_me_with_retry(token, tries=3):
    """Call getMe for a token, retrying on network errors; falls back to telebot's own session."""
    last = None
    for i in range(tries):
        try:
            r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=(5, 15))
            return r.json()
        except Exception as e:
            last = e
            time.sleep(1 + i)
    try:  # fallback: same HTTP stack the main bot uses (honours its proxy/session settings)
        me = telebot.TeleBot(token).get_me()
        return {'ok': True, 'result': {'username': me.username}}
    except telebot.apihelper.ApiTelegramException:
        return {'ok': False}
    except Exception as e:
        raise last or e

def bot_url_callback(call):
    """Find the Telegram bot token inside the hosted script and show that bot's t.me link."""
    try:
        _, owner_str, file_name = call.data.split('_', 2)
        script_owner_id = int(owner_str)
        if not (call.from_user.id == script_owner_id or call.from_user.id in admin_ids):
            bot.answer_callback_query(call.id, "⚠️ Permission denied.", show_alert=True); return
        if not any(f[0] == file_name for f in user_files.get(script_owner_id, [])):
            bot.answer_callback_query(call.id, "⚠️ File not found.", show_alert=True); return
        file_path = os.path.join(get_user_folder(script_owner_id), file_name)
        if not os.path.exists(file_path):
            bot.answer_callback_query(call.id, "⚠️ File missing on disk.", show_alert=True); return
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        tokens = re.findall(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b', content)
        if not tokens:
            bot.answer_callback_query(call.id, "⚠️ No bot token found in this file.", show_alert=True); return
        bot.answer_callback_query(call.id)
        for tk in dict.fromkeys(tokens):
            try:
                r = _get_me_with_retry(tk)
            except Exception as e:
                logger.error(f"getMe failed for {file_name}: {type(e).__name__}: {e}")
                bot.send_message(call.message.chat.id,
                                 f"❌ Could not reach Telegram ({type(e).__name__}). Try again in a moment.")
                continue
            try:
                if r.get('ok'):
                    uname = r['result'].get('username') or ''
                    url = f"https://t.me/{uname}"
                    # HTML mode: usernames with "_" (and file names) break legacy Markdown
                    bot.send_message(call.message.chat.id,
                                     f"🔗 <b>Bot URL</b> for <code>{_html.escape(file_name)}</code>:\n"
                                     f"<a href=\"{url}\">{url}</a>",
                                     parse_mode='HTML', disable_web_page_preview=True)
                else:
                    bot.send_message(call.message.chat.id,
                                     f"❌ Token in <code>{_html.escape(file_name)}</code> is invalid or revoked.",
                                     parse_mode='HTML')
            except Exception as e:
                logger.error(f"Bot URL send failed for {file_name}: {type(e).__name__}: {e}")
                bot.send_message(call.message.chat.id, f"🔗 Bot URL: https://t.me/{r.get('result', {}).get('username', '')}")
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid command.", show_alert=True)
    except Exception as e:
        logger.error(f"Error in bot_url_callback: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error fetching Bot URL.", show_alert=True)

def speed_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(subscription_message, chat_id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except:
            bot.send_message(chat_id, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    try:
        bot.answer_callback_query(call.id, "⚡ Testing…")
        text, mk = _build_speed_card(user_id)
        _speed_edit(text, mk, chat_id, call.message.message_id)
    except Exception as e:
        if "message is not modified" in str(e): return
        logger.error(f"Error during speed test (cb): {type(e).__name__}: {e}", exc_info=True)
        try: bot.answer_callback_query(call.id, "Error in speed test.", show_alert=True)
        except Exception: pass

def back_to_main_callback(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    
    # Check if user is banned
    if is_user_banned(user_id):
        bot.answer_callback_query(call.id, "❌ You are banned from using this bot.", show_alert=True)
        return
    
    # Check mandatory subscription first
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    if not is_subscribed and user_id not in admin_ids:
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        bot.answer_callback_query(call.id)
        try:
            bot.edit_message_text(subscription_message, chat_id, call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except:
            bot.send_message(chat_id, subscription_message, reply_markup=markup, parse_mode='Markdown')
        return
        
    main_menu_text = build_welcome_text(call.from_user, back=True)
    _mk = create_main_menu_inline(user_id)
    try:
        bot.answer_callback_query(call.id)
        # FIX: edit_message_caption is NOT covered by the HTML monkey-patch, so a photo
        # hero edited with legacy Markdown raised "can't parse entities". _card_edit
        # picks the right parse mode and always falls back to plain text.
        _card_edit(main_menu_text, chat_id, call.message.message_id, markup=_mk,
                   caption=(call.message.content_type == 'photo'))
    except telebot.apihelper.ApiTelegramException as e:
         if "message is not modified" in str(e): logger.warning("Msg not modified (back_to_main).")
         else: logger.error(f"API error on back_to_main: {e}")
    except Exception as e: logger.error(f"Error handling back_to_main: {e}", exc_info=True)

# --- Admin Callback Implementations (for Inline Buttons) ---
def subscription_management_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("💳 Subscription Management\nSelect action:",
                              call.message.chat.id, call.message.message_id, reply_markup=create_subscription_menu())
    except Exception as e: logger.error(f"Error showing sub menu: {e}")

def stats_callback(call): # Called by user and admin
    bot.answer_callback_query(call.id)
    call.message.from_user = call.from_user
    _logic_statistics(call.message)

def stats_refresh_callback(call):
    try:
        text, mk = _build_stats_card(call.from_user.id)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=mk, parse_mode='HTML')
        bot.answer_callback_query(call.id, "🔄 Updated")
    except Exception as e:
        if "message is not modified" in str(e):
            bot.answer_callback_query(call.id, "Already up to date")
        else:
            logger.error(f"Stats refresh error: {e}", exc_info=True)
            try: bot.answer_callback_query(call.id, "Error refreshing.", show_alert=True)
            except Exception: pass

def lock_bot_callback(call):
    global bot_locked; bot_locked = True
    logger.warning(f"Bot locked by Admin {call.from_user.id}")
    bot.answer_callback_query(call.id, "🔒 Bot locked.")
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=create_main_menu_inline(call.from_user.id))
    except Exception as e: logger.error(f"Error updating menu (lock): {e}")

def unlock_bot_callback(call):
    global bot_locked; bot_locked = False
    logger.warning(f"Bot unlocked by Admin {call.from_user.id}")
    bot.answer_callback_query(call.id, "🔓 Bot unlocked.")
    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=create_main_menu_inline(call.from_user.id))
    except Exception as e: logger.error(f"Error updating menu (unlock): {e}")

def run_all_scripts_callback(call): # Added
    _logic_run_all_scripts(call) # Pass the call object

def broadcast_init_callback(call):
    bot.answer_callback_query(call.id)
    _bc_start(call.message.chat.id, call.from_user.id, call.message.message_id)

def process_broadcast_message(message):
    user_id = message.from_user.id
    if user_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text and message.text.lower() == '/cancel': bot.reply_to(message, "Broadcast cancelled."); return

    broadcast_content = message.text # Can also handle photos, videos etc. if message.content_type is checked
    if not broadcast_content and not (message.photo or message.video or message.document or message.sticker or message.voice or message.audio): # If no text and no other media
         bot.reply_to(message, "⚠️ Cannot broadcast empty message. Send text or media, or /cancel.")
         msg = bot.send_message(message.chat.id, "📢 Send broadcast message or /cancel.")
         bot.register_next_step_handler(msg, process_broadcast_message)
         return

    target_count = len(active_users)
    markup = types.InlineKeyboardMarkup()
    markup.row(types.InlineKeyboardButton("✅ Confirm & Send", callback_data=f"confirm_broadcast_{message.message_id}"),
               types.InlineKeyboardButton("❌ Cancel", callback_data="cancel_broadcast"))

    preview_text = broadcast_content[:1000].strip() if broadcast_content else "(Media message)"
    bot.reply_to(message, f"⚠️ Confirm Broadcast:\n\n```\n{preview_text}\n```\n" 
                          f"To **{target_count}** users. Sure?", reply_markup=markup, parse_mode='Markdown')

def handle_confirm_broadcast(call):
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    if user_id not in admin_ids: bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True); return
    try:
        original_message = call.message.reply_to_message
        if not original_message: raise ValueError("Could not retrieve original message.")

        # Check content type and get content
        broadcast_text = None
        broadcast_photo_id = None
        broadcast_video_id = None
        # Add other types as needed: document, sticker, voice, audio

        if original_message.text:
            broadcast_text = original_message.text
        elif original_message.photo:
            broadcast_photo_id = original_message.photo[-1].file_id # Get highest quality
        elif original_message.video:
            broadcast_video_id = original_message.video.file_id
        # Add more elif for other content types
        else:
            raise ValueError("Message has no text or supported media for broadcast.")

        bot.answer_callback_query(call.id, "🚀 Starting broadcast...")
        bot.edit_message_text(f"📢 Broadcasting to {len(active_users)} users...",
                              chat_id, call.message.message_id, reply_markup=None)
        # Pass all potential content types to execute_broadcast
        thread = threading.Thread(target=execute_broadcast, args=(
            broadcast_text, broadcast_photo_id, broadcast_video_id, 
            original_message.caption if (broadcast_photo_id or broadcast_video_id) else None, # Pass caption
            chat_id))
        thread.start()
    except ValueError as ve: 
        logger.error(f"Error retrieving msg for broadcast confirm: {ve}")
        bot.edit_message_text(f"❌ Error starting broadcast: {ve}", chat_id, call.message.message_id, reply_markup=None)
    except Exception as e:
        logger.error(f"Error in handle_confirm_broadcast: {e}", exc_info=True)
        bot.edit_message_text("❌ Unexpected error during broadcast confirm.", chat_id, call.message.message_id, reply_markup=None)

def handle_cancel_broadcast(call):
    bot.answer_callback_query(call.id, "Broadcast cancelled.")
    bot.delete_message(call.message.chat.id, call.message.message_id)
    # Optionally delete the original message too if call.message.reply_to_message exists
    if call.message.reply_to_message:
        try: bot.delete_message(call.message.chat.id, call.message.reply_to_message.message_id)
        except: pass

def execute_broadcast(broadcast_text, photo_id, video_id, caption, admin_chat_id):
    sent_count = 0; failed_count = 0; blocked_count = 0
    start_exec_time = time.time() 
    users_to_broadcast = list(active_users); total_users = len(users_to_broadcast)
    logger.info(f"Executing broadcast to {total_users} users.")
    batch_size = 25; delay_batches = 1.5

    for i, user_id_bc in enumerate(users_to_broadcast): # Renamed
        try:
            if broadcast_text:
                bot.send_message(user_id_bc, broadcast_text, parse_mode='Markdown')
            elif photo_id:
                bot.send_photo(user_id_bc, photo_id, caption=caption, parse_mode='Markdown' if caption else None)
            elif video_id:
                bot.send_video(user_id_bc, video_id, caption=caption, parse_mode='Markdown' if caption else None)
            # Add other send methods for other types
            sent_count += 1
        except telebot.apihelper.ApiTelegramException as e:
            err_desc = str(e).lower()
            if any(s in err_desc for s in ["bot was blocked", "user is deactivated", "chat not found", "kicked from", "restricted"]): 
                logger.warning(f"Broadcast failed to {user_id_bc}: User blocked/inactive.")
                blocked_count += 1
            elif "flood control" in err_desc or "too many requests" in err_desc:
                retry_after = 5; match = re.search(r"retry after (\d+)", err_desc)
                if match: retry_after = int(match.group(1)) + 1 
                logger.warning(f"Flood control. Sleeping {retry_after}s...")
                time.sleep(retry_after)
                try: # Retry once
                    if broadcast_text: bot.send_message(user_id_bc, broadcast_text, parse_mode='Markdown')
                    elif photo_id: bot.send_photo(user_id_bc, photo_id, caption=caption, parse_mode='Markdown' if caption else None)
                    elif video_id: bot.send_video(user_id_bc, video_id, caption=caption, parse_mode='Markdown' if caption else None)
                    sent_count += 1
                except Exception as e_retry: logger.error(f"Broadcast retry failed to {user_id_bc}: {e_retry}"); failed_count +=1
            else: logger.error(f"Broadcast failed to {user_id_bc}: {e}"); failed_count += 1
        except Exception as e: logger.error(f"Unexpected error broadcasting to {user_id_bc}: {e}"); failed_count += 1

        if (i + 1) % batch_size == 0 and i < total_users - 1:
            logger.info(f"Broadcast batch {i//batch_size + 1} sent. Sleeping {delay_batches}s...")
            time.sleep(delay_batches)
        elif i % 5 == 0: time.sleep(0.2) 

    duration = round(time.time() - start_exec_time, 2)
    result_msg = (f"📢 Broadcast Complete!\n\n✅ Sent: {sent_count}\n❌ Failed: {failed_count}\n"
                  f"🚫 Blocked/Inactive: {blocked_count}\n👥 Targets: {total_users}\n⏱️ Duration: {duration}s")
    logger.info(result_msg)
    try: bot.send_message(admin_chat_id, result_msg)
    except Exception as e: logger.error(f"Failed to send broadcast result to admin {admin_chat_id}: {e}")

# --- Admin: User Hosting panel (premium UI) ---
UH_USERS_PER_PAGE = 8

def _uh_ans(call):
    try: bot.answer_callback_query(call.id)
    except Exception: pass

def _uh_owner(uid):
    try: return _admin_name(uid) or str(uid)
    except Exception: return str(uid)

def _uh_bar(on, total, n=10):
    f = round(n * on / total) if total else 0
    return "▰" * f + "▱" * (n - f)

def _uh_entries():
    """Unified list: pending approvals first, then every hosted bot (owner, name)."""
    ents = [('p', aid, r) for aid, r in list(pending_approvals.items())]
    bots = sorted(((uid, f[0], f[1]) for uid, fl in user_files.items() for f in fl), key=lambda x: (x[0], x[1].lower()))
    ents += [('b', uid, (fn, ft)) for uid, fn, ft in bots]
    return ents

def _uh_find(uid, tok):
    return next((f for f in user_files.get(uid, []) if _fx_tok(f[0]) == tok), None)

def uh_list_callback(call):
    """🖥️ User Hosting -> every hosted bot with ON / OFF / waiting-for-approval state."""
    try: page = int(call.data.split('_')[-1])
    except ValueError: page = 0
    _uh_ans(call)
    ents = _uh_entries()
    users = [u for u, fl in user_files.items() if fl]
    n_bots = sum(len(user_files[u]) for u in users)
    on = sum(1 for u in users for f in user_files[u] if is_bot_running(u, f[0]))
    pend = len(pending_approvals)
    pages = max(1, (len(ents) + UH_USERS_PER_PAGE - 1) // UH_USERS_PER_PAGE)
    page = max(0, min(page, pages - 1))
    chunk = ents[page * UH_USERS_PER_PAGE:(page + 1) * UH_USERS_PER_PAGE]

    mk = types.InlineKeyboardMarkup(row_width=1)
    for kind, a, b in chunk:
        if kind == 'p':
            label = f"⏳ {os.path.splitext(b['file_name'])[0]} · {b.get('name') or b['user_id']}"
            mk.row(ColorButton(label[:52], 'primary', callback_data=f'uh_pend_{a}_{page}'))
        else:
            fn, ft = b
            running = is_bot_running(a, fn)
            label = f"{'🟢' if running else '🔴'} {os.path.splitext(fn)[0]} · {_uh_owner(a)}"
            cb = f'uh_bot_{a}_{_fx_tok(fn)}_{page}'
            mk.row(ColorButton(label[:52], 'success' if running else 'danger', callback_data=cb))
    if pages > 1:
        nav = []
        if page > 0: nav.append(ColorButton("⬅️ Prev", 'primary', callback_data=f'uh_list_{page - 1}'))
        nav.append(ColorButton(f"{page + 1}/{pages}", 'primary', callback_data='noop'))
        if page < pages - 1: nav.append(ColorButton("Next ➡️", 'primary', callback_data=f'uh_list_{page + 1}'))
        mk.row(*nav)
    mk.row(ColorButton("🔄 Refresh", 'success', callback_data=f'uh_list_{page}'))
    mk.row(ColorButton("◀️ Return to Admin Panel", 'primary', callback_data='admin_panel'))

    if not ents:
        text = f"🖥️ <b>USER HOSTING</b>\n{UI_LINE}\n<blockquote>📭 No user has hosted any bot yet.</blockquote>"
    else:
        pct = round(100 * on / n_bots) if n_bots else 0
        text = "\n".join([
            "🖥️ <b>USER HOSTING</b>", UI_LINE,
            "<blockquote>"
            f"👥 <b>Users</b> › {len(users)}\n🤖 <b>Bots</b> › {n_bots}\n"
            f"🟢 <b>ON</b> › {on}   🔴 <b>OFF</b> › {n_bots - on}   ⏳ <b>Pending</b> › {pend}</blockquote>",
            f"📈 <b>Online</b> › {_uh_bar(on, n_bots)} {pct}%",
            f"📄 <b>Page</b> › {page + 1} / {pages}", UI_LINE,
            "🟢 ON   🔴 OFF   ⏳ Waiting for approval", "", "👇 <i>Tap a bot to manage it</i>"])
    _fx_edit(call, text, mk)

def uh_bot_callback(call):
    """Admin view of one hosted bot."""
    try:
        _, _, uid_s, tok, page = call.data.split('_')[:5]; uid = int(uid_s); page = int(page)
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid data.", show_alert=True); return
    hit = _uh_find(uid, tok)
    if not hit:
        bot.answer_callback_query(call.id, "⚠️ Bot not found.", show_alert=True); return uh_list_callback(call)
    fn, ft = hit
    _uh_ans(call)
    running = is_bot_running(uid, fn)
    path = os.path.join(get_user_folder(uid), fn)
    token_saved, uploaded = False, '—'
    try:
        uploaded = datetime.fromtimestamp(os.path.getmtime(path)).strftime('%Y-%m-%d %H:%M')
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            token_saved = bool(re.search(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b', f.read(2_000_000)))
    except Exception: pass
    allf = sorted(f[0] for f in user_files.get(uid, [])); idx = allf.index(fn) + 1
    plan, left = _fx_plan_lines(uid)
    st = _fx_proc_stats(uid, fn) if running else None
    lines = [f"🤖 <b>{_html.escape(os.path.splitext(fn)[0])}</b> {'🟢' if running else '🔴'}", UI_LINE,
             f"🆔 ID: {idx}",
             f"👤 Owner: {_html.escape(_uh_owner(uid))} (<code>{uid}</code>)",
             f"📂 File: <code>{_html.escape(fn)}</code>",
             f"🚦 Status: {'🟢 ON' if running else '🔴 OFF'}",
             "🛡️ Approval: ✅ Approved"]
    if st: lines += [f"🔢 PID: {st[0]}", f"📊 CPU: {st[1]:.1f}% • RAM: {st[2]:.1f} MB"]
    lines += [f"🔑 Token saved: {'✅ Yes' if token_saved else '❌ No'}",
              f"💎 Plan: {plan} • ⏳ {left}",
              f"📅 Uploaded: {uploaded}", f"🕒 Updated: {datetime.now():%H:%M:%S}"]
    t = f"{uid}_{tok}_{page}"
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('🔄 Reset', 'primary', callback_data=f'uh_act_rst_{t}'),
           ColorButton('🔴 Turn OFF', 'danger', callback_data=f'uh_act_stop_{t}') if running
           else ColorButton('🟢 Turn ON', 'success', callback_data=f'uh_act_start_{t}'))
    mk.row(ColorButton('🔗 Bot URL', 'primary', callback_data=f'boturl_{uid}_{fn}') if len(f'boturl_{uid}_{fn}'.encode()) <= 64
           else ColorButton('🔄 Refresh', 'primary', callback_data=f'uh_bot_{t}'),
           ColorButton('📋 Logs', 'primary', callback_data=f'uh_lg_{t}'))
    mk.row(ColorButton('⚙️ File Control', 'primary', callback_data=_fx_cb('dash', uid, fn)),
           ColorButton('🔄 Refresh', 'primary', callback_data=f'uh_bot_{t}'))
    mk.row(ColorButton('🗑️ Delete', 'danger', callback_data=f'uh_act_del_{t}'),
           ColorButton('👤 View Owner', 'primary', callback_data=f'uh_user_{uid}'))
    mk.row(ColorButton('◀️ Back to All Bots', 'success', callback_data=f'uh_list_{page}'))
    _fx_edit(call, "\n".join(lines), mk)

def uh_act_callback(call):
    try:
        parts = call.data.split('_'); act = parts[2]; uid = int(parts[3]); tok = parts[4]; page = int(parts[5])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid data.", show_alert=True); return
    hit = _uh_find(uid, tok)
    if not hit:
        bot.answer_callback_query(call.id, "⚠️ Bot not found.", show_alert=True); return uh_list_callback(call)
    fn, ft = hit
    t = f"{uid}_{tok}_{page}"
    back = lambda: setattr(call, 'data', f'uh_bot_{t}') or uh_bot_callback(call)
    if act == 'stop':
        bot.answer_callback_query(call.id, "⏳ Turning OFF…"); _fx_stop(uid, fn); back()
    elif act == 'start':
        bot.answer_callback_query(call.id, "⏳ Turning ON…")
        if not _fx_start(call, uid, fn, ft):
            bot.send_message(call.message.chat.id, f"⚠️ {fn} is missing on disk."); return
        back()
    elif act == 'rst':
        bot.answer_callback_query(call.id, "⏳ Resetting…")
        if is_bot_running(uid, fn): _fx_stop(uid, fn); time.sleep(1.5)
        if not _fx_start(call, uid, fn, ft):
            bot.send_message(call.message.chat.id, f"⚠️ {fn} is missing on disk."); return
        back()
    elif act == 'del':
        _uh_ans(call)
        mk = types.InlineKeyboardMarkup(row_width=2)
        mk.row(ColorButton('🗑️ Yes, delete', 'danger', callback_data=f'uh_act_delok_{t}'),
               ColorButton('◀️ Cancel', 'primary', callback_data=f'uh_bot_{t}'))
        _fx_edit(call, f"🗑️ <b>Delete Bot?</b>\n{UI_LINE}\n<code>{_html.escape(fn)}</code> of <code>{uid}</code>, its logs and variables will be removed permanently.", mk)
    elif act == 'delok':
        bot.answer_callback_query(call.id, "🗑️ Deleted.")
        _fx_stop(uid, fn)
        for p in (os.path.join(get_user_folder(uid), fn), _fx_log_path(uid, fn)):
            try:
                if os.path.exists(p): os.remove(p)
            except OSError as e: logger.error(f"delete {p}: {e}")
        _fx_env_del(uid, fn); remove_user_file_db(uid, fn)
        call.data = f'uh_list_{page}'; uh_list_callback(call)

def uh_logs_callback(call):
    try:
        parts = call.data.split('_'); uid = int(parts[2]); tok = parts[3]; page = int(parts[4])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid data.", show_alert=True); return
    hit = _uh_find(uid, tok)
    if not hit:
        bot.answer_callback_query(call.id, "⚠️ Bot not found.", show_alert=True); return
    _uh_ans(call)
    fn = hit[0]; path = _fx_log_path(uid, fn)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    body = "(Log empty)"
    if size:
        with open(path, 'rb') as f:
            if size > 20000: f.seek(-20000, os.SEEK_END)
            body = f.read().decode('utf-8', 'ignore')[-2800:]
        if not body.strip(): body = "(No visible content)"
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('🔄 Refresh', 'primary', callback_data=f'uh_lg_{uid}_{tok}_{page}'),
           ColorButton('◀️ Back', 'danger', callback_data=f'uh_bot_{uid}_{tok}_{page}'))
    _fx_edit(call, f"📋 <b>Logs — {_html.escape(os.path.splitext(fn)[0])}</b>\n{UI_LINE}\n📏 Log size: {_fx_size(size)}\n<pre>{_html.escape(body)}</pre>", mk)

def uh_pending_callback(call):
    try: _, _, aid, page = call.data.split('_')[:4]; page = int(page)
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid data.", show_alert=True); return
    r = pending_approvals.get(aid)
    if not r:
        bot.answer_callback_query(call.id, "⚠️ Already handled or expired.", show_alert=True); call.data = f'uh_list_{page}'; return uh_list_callback(call)
    _uh_ans(call)
    kind = 'Python' if r['ext'] == '.py' else 'JavaScript'
    uname = f"@{r['username']}" if r.get('username') else "no username"
    text = "\n".join([
        "⏳ <b>WAITING FOR APPROVAL</b>", UI_LINE,
        "<blockquote>"
        f"📁 <b>File</b> › <code>{_html.escape(r['file_name'])}</code>\n"
        f"📦 <b>Size</b> › {_human_size(r['size'])}\n"
        f"{'🐍' if r['ext'] == '.py' else '🟨'} <b>Type</b> › {kind}</blockquote>",
        f"👤 <b>User</b> › {_html.escape(r.get('name') or '')} ({_html.escape(uname)})",
        f"🆔 <b>User ID</b> › <code>{r['user_id']}</code>",
        f"🕒 <b>Time</b> › {r['time']}",
        f"📌 <b>Approval ID</b> › <code>{aid}</code>", UI_LINE, "👇 <i>Choose an action below.</i>"])
    mk = types.InlineKeyboardMarkup(row_width=2)
    mk.row(ColorButton('✅ Approve', 'success', callback_data=f'apv_{aid}'),
           ColorButton('❌ Reject', 'danger', callback_data=f'rej_{aid}'))
    mk.row(ColorButton('◀️ Back to All Bots', 'primary', callback_data=f'uh_list_{page}'))
    _fx_edit(call, text, mk)

def uh_user_callback(call):
    """Owner card: profile, plan, usage and all of this user's bots."""
    try: uid = int(call.data.split('_', 2)[2])
    except (ValueError, IndexError):
        bot.answer_callback_query(call.id, "Error: Invalid data.", show_alert=True); return
    _uh_ans(call)
    files = sorted(user_files.get(uid, []))
    on = sum(1 for f in files if is_bot_running(uid, f[0]))
    username = ''
    try: username = bot.get_chat(uid).username or ''
    except Exception: pass
    plan, left = _fx_plan_lines(uid)
    text = "\n".join([
        "👤 <b>OWNER</b>", UI_LINE,
        "<blockquote>"
        f"🙍 <b>Name</b> › {_html.escape(_uh_owner(uid))}\n"
        f"🔖 <b>Username</b> › {('@' + _html.escape(username)) if username else '—'}\n"
        f"🆔 <b>User ID</b> › <code>{uid}</code></blockquote>",
        f"💎 <b>Plan</b> › {plan}",
        f"⏳ <b>Time left</b> › {left}",
        f"📁 <b>Slots</b> › {len(files)} / {fmt_file_limit(get_user_file_limit(uid))}",
        f"🟢 <b>{on}</b> ON   🔴 <b>{len(files) - on}</b> OFF", UI_LINE,
        "👇 <i>Tap a bot to manage it</i>" if files else "📭 <i>No hosted bots.</i>"])
    mk = types.InlineKeyboardMarkup(row_width=1)
    for fn, ft in files:
        running = is_bot_running(uid, fn)
        mk.row(ColorButton(f"{'🟢' if running else '🔴'} {os.path.splitext(fn)[0]}"[:52], 'success' if running else 'danger',
                           callback_data=f'uh_bot_{uid}_{_fx_tok(fn)}_0'))
    if username: mk.row(ColorButton('💬 Open Chat', 'primary', url=f"https://t.me/{username}"))
    mk.row(ColorButton('🔄 Refresh', 'success', callback_data=f'uh_user_{uid}'))
    mk.row(ColorButton('◀️ Back to All Bots', 'primary', callback_data='uh_list_0'))
    _fx_edit(call, text, mk)


_ABC_NAME = {'primary': '🔵 Blue', 'success': '🟢 Green', 'danger': '🔴 Red'}

def _build_abc():
    cur = _all_color()
    lines = ["🎨 *ALL BUTTON COLOUR*", UI_LINE,
             f"Now: *{_ABC_NAME.get(cur, '🔀 Default (mixed)')}*", UI_LINE,
             "👇 Pick one colour for *every* button in the bot (menu + bottom keyboard):"]
    m = types.InlineKeyboardMarkup(row_width=3)
    m.row(ColorButton('🔵 Blue', 'primary', callback_data='abc_set_primary'),
          ColorButton('🟢 Green', 'success', callback_data='abc_set_success'),
          ColorButton('🔴 Red', 'danger', callback_data='abc_set_danger'))
    m.row(ColorButton('🔀 Default Mix', 'primary', callback_data='abc_set_mix'))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'success', callback_data='admin_panel'))
    return "\n".join(lines), m

def abc_menu_callback(call):
    bot.answer_callback_query(call.id)
    t, m = _build_abc()
    try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): bot.send_message(call.message.chat.id, t, reply_markup=m, parse_mode='Markdown')

def abc_set_callback(call):
    mode = call.data.split('_', 2)[2]
    if mode == 'mix': _all_color_set(''); note = "🔀 Default colours restored"
    elif mode in _ABC_NAME: _all_color_set(mode); note = f"🎨 All buttons → {_ABC_NAME[mode]}"
    else: bot.answer_callback_query(call.id, "❌ Invalid colour.", show_alert=True); return
    bot.answer_callback_query(call.id, note)
    t, m = _build_abc()
    try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
    except Exception as e:
        if "message is not modified" not in str(e): logger.error(f"abc_set edit failed: {e}")
    try: bot.send_message(call.message.chat.id, "👁️ Preview — new bottom menu:", reply_markup=create_reply_keyboard(call.from_user.id))
    except Exception as e: logger.error(f"abc_set preview failed: {e}")

def admin_panel_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text(ui_card("Admin Panel", ["Manage users, plans, channels and scripts."]),
                              call.message.chat.id, call.message.message_id, reply_markup=create_admin_panel(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error showing admin panel: {e}")

def add_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID to promote to Admin.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_admin_id)

def process_add_admin_id(message):
    owner_id_check = message.from_user.id 
    if owner_id_check != OWNER_ID: bot.reply_to(message, "⚠️ Owner only."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "Admin promotion cancelled."); return
    try:
        new_admin_id = int(message.text.strip())
        if new_admin_id <= 0: raise ValueError("ID must be positive")
        if new_admin_id == OWNER_ID: bot.reply_to(message, "⚠️ Owner is already Owner."); return
        if new_admin_id in admin_ids: bot.reply_to(message, f"⚠️ User `{new_admin_id}` already Admin."); return
        add_admin_db(new_admin_id, owner_id_check) 
        logger.warning(f"Admin {new_admin_id} added by Owner {owner_id_check}.")
        bot.reply_to(message, f"✅ User `{new_admin_id}` promoted to Admin.")
        try: bot.send_message(new_admin_id, "🎉 Congrats! You are now an Admin.")
        except Exception as e: logger.error(f"Failed to notify new admin {new_admin_id}: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter User ID to promote or /cancel.")
        bot.register_next_step_handler(msg, process_add_admin_id)
    except Exception as e: logger.error(f"Error processing add admin: {e}", exc_info=True); bot.reply_to(message, "Error.")

def remove_admin_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👑 Enter User ID of Admin to remove.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_admin_id)

def process_remove_admin_id(message):
    owner_id_check = message.from_user.id
    if owner_id_check != OWNER_ID: bot.reply_to(message, "⚠️ Owner only."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "Admin removal cancelled."); return
    try:
        admin_id_remove = int(message.text.strip()) # Renamed
        if admin_id_remove <= 0: raise ValueError("ID must be positive")
        if admin_id_remove == OWNER_ID: bot.reply_to(message, "⚠️ Owner cannot remove self."); return
        if admin_id_remove not in admin_ids: bot.reply_to(message, f"⚠️ User `{admin_id_remove}` not Admin."); return
        if remove_admin_db(admin_id_remove): 
            logger.warning(f"Admin {admin_id_remove} removed by Owner {owner_id_check}.")
            bot.reply_to(message, f"✅ Admin `{admin_id_remove}` removed.")
            try: bot.send_message(admin_id_remove, "ℹ️ You are no longer an Admin.")
            except Exception as e: logger.error(f"Failed to notify removed admin {admin_id_remove}: {e}")
        else: bot.reply_to(message, f"❌ Failed to remove admin `{admin_id_remove}`. Check logs.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "👑 Enter Admin ID to remove or /cancel.")
        bot.register_next_step_handler(msg, process_remove_admin_id)
    except Exception as e: logger.error(f"Error processing remove admin: {e}", exc_info=True); bot.reply_to(message, "Error.")

def list_admins_callback(call):
    bot.answer_callback_query(call.id)
    try:
        admin_list_str = "\n".join(f"- `{aid}` {'(Owner)' if aid == OWNER_ID else ''}" for aid in sorted(list(admin_ids)))
        if not admin_list_str: admin_list_str = "(No Owner/Admins configured!)"
        bot.edit_message_text(f"👑 Current Admins:\n\n{admin_list_str}", call.message.chat.id,
                              call.message.message_id, reply_markup=create_admin_panel(), parse_mode='Markdown')
    except Exception as e: logger.error(f"Error listing admins: {e}")

def add_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID & days (e.g., `12345678 30`).\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_add_subscription_details)

def process_add_subscription_details(message):
    admin_id_check = message.from_user.id 
    if admin_id_check not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "Sub add cancelled."); return
    try:
        parts = message.text.split();
        if len(parts) != 2: raise ValueError("Incorrect format")
        sub_user_id = int(parts[0].strip()); days = int(parts[1].strip())
        if sub_user_id <= 0 or days <= 0: raise ValueError("User ID/days must be positive")

        current_expiry = user_subscriptions.get(sub_user_id, {}).get('expiry')
        start_date_new_sub = datetime.now() # Renamed
        if current_expiry and current_expiry > start_date_new_sub: start_date_new_sub = current_expiry
        new_expiry = start_date_new_sub + timedelta(days=days)
        save_subscription(sub_user_id, new_expiry)

        logger.info(f"Sub for {sub_user_id} by admin {admin_id_check}. Expiry: {new_expiry:%Y-%m-%d}")
        bot.reply_to(message, f"✅ Sub for `{sub_user_id}` by {days} days.\nNew expiry: {new_expiry:%Y-%m-%d}")
        try: bot.send_message(sub_user_id, f"🎉 Sub activated/extended by {days} days! Expires: {new_expiry:%Y-%m-%d}.")
        except Exception as e: logger.error(f"Failed to notify {sub_user_id} of new sub: {e}")
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid: {e}. Format: `ID days` or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID & days, or /cancel.")
        bot.register_next_step_handler(msg, process_add_subscription_details)
    except Exception as e: logger.error(f"Error processing add sub: {e}", exc_info=True); bot.reply_to(message, "Error.")

def remove_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to remove sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_remove_subscription_id)

def process_remove_subscription_id(message):
    admin_id_check = message.from_user.id
    if admin_id_check not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "Sub removal cancelled."); return
    try:
        sub_user_id_remove = int(message.text.strip()) # Renamed
        if sub_user_id_remove <= 0: raise ValueError("ID must be positive")
        if sub_user_id_remove not in user_subscriptions:
            bot.reply_to(message, f"⚠️ User `{sub_user_id_remove}` no active sub in memory."); return
        remove_subscription_db(sub_user_id_remove) 
        logger.warning(f"Sub removed for {sub_user_id_remove} by admin {admin_id_check}.")
        bot.reply_to(message, f"✅ Sub for `{sub_user_id_remove}` removed.")
        try: bot.send_message(sub_user_id_remove, "ℹ️ Your subscription removed by admin.")
        except Exception as e: logger.error(f"Failed to notify {sub_user_id_remove} of sub removal: {e}")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to remove sub from, or /cancel.")
        bot.register_next_step_handler(msg, process_remove_subscription_id)
    except Exception as e: logger.error(f"Error processing remove sub: {e}", exc_info=True); bot.reply_to(message, "Error.")

def check_subscription_init_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "💳 Enter User ID to check sub.\n/cancel to abort.")
    bot.register_next_step_handler(msg, process_check_subscription_id)

def process_check_subscription_id(message):
    admin_id_check = message.from_user.id
    if admin_id_check not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    if message.text.lower() == '/cancel': bot.reply_to(message, "Sub check cancelled."); return
    try:
        sub_user_id_check = int(message.text.strip()) # Renamed
        if sub_user_id_check <= 0: raise ValueError("ID must be positive")
        if sub_user_id_check in user_subscriptions:
            expiry_dt = user_subscriptions[sub_user_id_check].get('expiry')
            if expiry_dt:
                if expiry_dt > datetime.now():
                    days_left = (expiry_dt - datetime.now()).days
                    _pn = user_subscriptions[sub_user_id_check].get('plan_name')
                    _pn_note = f" — {_pn}" if _pn else ""
                    _exp_note = "♾ Never expires" if days_left > 3650 else f"{days_left} days left"
                    bot.reply_to(message, f"✅ User `{sub_user_id_check}` active sub{_pn_note}.\nExpires: {expiry_dt:%Y-%m-%d %H:%M:%S} ({_exp_note}).")
                else:
                    bot.reply_to(message, f"⚠️ User `{sub_user_id_check}` expired sub (On: {expiry_dt:%Y-%m-%d %H:%M:%S}).")
                    remove_subscription_db(sub_user_id_check) # Clean up
            else: bot.reply_to(message, f"⚠️ User `{sub_user_id_check}` in sub list, but expiry missing. Re-add if needed.")
        else: bot.reply_to(message, f"ℹ️ User `{sub_user_id_check}` no active sub record.")
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid ID. Send numerical ID or /cancel.")
        msg = bot.send_message(message.chat.id, "💳 Enter User ID to check, or /cancel.")
        bot.register_next_step_handler(msg, process_check_subscription_id)
    except Exception as e: logger.error(f"Error processing check sub: {e}", exc_info=True); bot.reply_to(message, "Error.")

# --- User Management Callbacks ---
def user_management_callback(call):
    bot.answer_callback_query(call.id)
    _um_show_search(call.message.chat.id, call=call)

# ---------- Admin: 👋 Welcome Message ----------
WM_MAX = 450
WM_DEFAULT = ("Welcome to *{store}*! 🚀\nYour #1 destination for instant premium digital subscriptions, "
              "software licenses, game keys, gift cards, and developer assets.\n\n"
              "⚡ Instant automated delivery\n🇧🇩 bKash, Nagad, Rocket supported\n🔒 100% verified & guaranteed")

def store_name(): return get_setting('store_name', '') or MAINT_STORE

def _fmt_bal(v):
    v = float(v or 0)
    return f"{CURRENCY}{v:,.0f}" if v.is_integer() else f"{CURRENCY}{v:,.2f}"

def _welcome_render(user, body):
    """Custom welcome layout. Placeholders: {name} {id} {store} {wallet}."""
    uid = user.id
    status, expiry_info = get_user_status(uid)
    bal = _fmt_bal(get_balance(uid))
    body = (body.replace('{store}', _md(store_name())).replace('{name}', _md(user.first_name))
                .replace('{id}', str(uid)).replace('{wallet}', bal))
    return (f"✨ *{_md(store_name()).upper()}* ✨\n{UI_LINE}\n"
            f"🤖 Welcome, *{_md(user.first_name)}*! 🎉\n{body}\n{UI_LINE}\n"
            f"💳 Wallet › *{bal}*\n🏅 Status › {status}{expiry_info}\n🆔 Customer ID › `{uid}`\n"
            f"👇 Tap a button below to continue:")

# --- Robust card delivery: the Hero (welcome card) must NEVER fail to display ---
def _card_parse_failed(e):
    """True when Telegram rejected the message because of entity/Markdown parsing."""
    s = str(e).lower()
    return ("can't parse" in s or 'parse entities' in s or 'entities' in s
            or 'markdown' in s or 'can not parse' in s)

def _card_plain(text):
    """HTML / legacy-Markdown card -> guaranteed-safe plain text."""
    t = str(text or '').replace('\u2063', '')          # drop the rich-HTML marker
    t = re.sub(r'<[^>]+>', '', t)                      # strip HTML tags
    try: t = _html.unescape(t)
    except Exception: pass
    t = re.sub(r'\\([_*`\[])', r'\1', t)               # unescape \* \_ \` \[
    t = re.sub(r'(?<!\w)([*_])(?=\S)([^*_\n]+)\1(?!\w)', r'\2', t)  # *bold* _it_
    return t.replace('`', '')

def _card_send(chat_id, text, markup=None, prefer=None, **kw):
    """Send a card that ALWAYS arrives: preferred parse mode -> plain-text retry."""
    if prefer is None:
        prefer = 'HTML' if _is_rich(text) else 'Markdown'
    try:
        return bot.send_message(chat_id, text, reply_markup=markup, parse_mode=prefer, **kw)
    except Exception as e:
        if not _card_parse_failed(e):
            raise
        logger.warning(f"Card parse failed ({prefer}); showing plain text instead: {e}")
    return bot.send_message(chat_id, _card_plain(text), reply_markup=markup, **kw)

def _card_edit(text, chat_id, msg_id, markup=None, prefer=None, caption=False):
    """Edit a card that ALWAYS updates: preferred parse mode -> plain-text retry."""
    if prefer is None:
        prefer = 'HTML' if _is_rich(text) else 'Markdown'
    try:
        if caption:
            bot.edit_message_caption(text, chat_id, msg_id, reply_markup=markup, parse_mode=prefer)
        else:
            bot.edit_message_text(text, chat_id, msg_id, reply_markup=markup, parse_mode=prefer)
        return
    except Exception as e:
        if 'message is not modified' in str(e).lower() or not _card_parse_failed(e):
            raise
        logger.warning(f"Card edit parse failed ({prefer}); showing plain text instead: {e}")
    if caption:
        bot.edit_message_caption(_card_plain(text), chat_id, msg_id, reply_markup=markup)
    else:
        bot.edit_message_text(_card_plain(text), chat_id, msg_id, reply_markup=markup)

def _user_logo(user_id):
    """file_id of the user's current Telegram profile photo (None if hidden / not set)."""
    try:
        ph = bot.get_user_profile_photos(user_id, limit=1)
        if ph and ph.total_count > 0 and ph.photos:
            return ph.photos[0][-1].file_id
    except Exception as e:
        logger.warning(f"profile photo lookup failed for {user_id}: {e}")
    return None

def welcome_send(chat_id, user, markup):
    text = build_welcome_text(user)
    mode = 'HTML' if _is_rich(text) else 'Markdown'
    # Logo = the user's own profile photo; falls back to the admin banner, then plain card.
    logo = _user_logo(user.id) or get_setting('welcome_banner', '')
    if logo:
        try:
            if len(_card_plain(text)) <= 1000:      # caption limit is 1024
                return bot.send_photo(chat_id, logo, caption=text, reply_markup=markup, parse_mode=mode)
            bot.send_photo(chat_id, logo)           # long card: logo first, card right under it
        except Exception as e:
            logger.error(f"welcome logo send failed: {e}")
    return _card_send(chat_id, text, markup)

def _wm_md_html(text):
    """Render the welcome-message Markdown subset (*bold* _italic_ `code`) as HTML so the admin
    sees it formatted -- not with raw * _ ` symbols. Placeholders like {telegram_id} are kept as-is."""
    out = []
    for i, part in enumerate(re.split(r'`([^`\n]+)`', str(text or ''))):
        if i % 2: out.append(f"<code>{_hx(part)}</code>"); continue
        t = _hx(part)
        t = re.sub(r'\*([^*\n]+)\*', r'<b>\1</b>', t)
        t = re.sub(r'(?<![\w])_([^_\n]+)_(?![\w])', r'<i>\1</i>', t)
        out.append(t)
    return ''.join(out)

def _build_wm_menu():
    custom = get_setting('welcome_msg', '')
    cur = custom or WM_DEFAULT
    n = len(cur)
    filled = min(10, round(10 * n / WM_MAX))
    dot = '🟢' if n <= WM_MAX * 0.7 else ('🟡' if n <= WM_MAX * 0.9 else '🔴')
    bar = '▰' * filled + '▱' * (10 - filled)
    banner = '✅ Set' if get_setting('welcome_banner', '') else '➖ None'
    # Short lines + UI_LINE dividers (no quote boxes) -> same fixed card width as the other screens.
    lines = ["👋 <b>WELCOME MESSAGE</b>", UI_LINE,
             "<i>Shown on /start and the main hub</i>",
             f"{dot} <b>Length</b> › <code>{n}/{WM_MAX}</code>", bar,
             f"🏪 <b>Store</b> › {_hx(store_name().replace('{store}', ''))}",
             f"🖼️ <b>Banner</b> › {banner}",
             f"🎨 <b>Style</b> › {'Custom text' if custom else 'Default text'}", UI_LINE,
             "📝 <b>CURRENT MESSAGE</b>", "",
             _wm_md_html(cur.replace('{store}', store_name())), "", UI_LINE,
             "🛠️ <b>FORMATTING</b>",
             "<code>*bold*</code> · <code>_italic_</code> · <code>`code`</code>",
             "🔤 <code>{name} {id} {store} {wallet}</code>",
             "💡 <i>2–4 short lines work best</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✏️ Edit Welcome Message', 'success', callback_data='wm_edit'))
    m.row(ColorButton('👁️ Preview', 'primary', callback_data='wm_prev'),
          ColorButton('🔄 Reset', 'danger', callback_data='wm_reset'))
    m.row(ColorButton('🖼️ Banner', 'primary', callback_data='wm_banner'),
          ColorButton('🏪 Store Name', 'primary', callback_data='wm_store'))
    m.row(ColorButton('🔙 Return to Admin Panel', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _wm_show(chat_id, call=None):
    t, m = _build_wm_menu()
    if call is not None:
        try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML'); return
        except Exception as e:
            if "message is not modified" in str(e): return
    bot.send_message(chat_id, t, reply_markup=m, parse_mode='HTML')

def process_wm_text(message, prompt_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    text = (message.text or '').strip()
    if not text or len(text) > WM_MAX:
        pm = bot.reply_to(message, f"⚠️ Send 1-{WM_MAX} characters (you sent {len(text)}). Try again or /cancel.")
        bot.register_next_step_handler(pm, process_wm_text, prompt_id); return
    try:   # make sure Telegram accepts the formatting before customers ever see it
        t = bot.send_message(message.chat.id, _welcome_render(message.from_user, text), parse_mode='Markdown')
        try: bot.delete_message(message.chat.id, t.message_id)
        except Exception: pass
    except Exception:
        pm = bot.reply_to(message, "⚠️ Invalid formatting — check that every `*`, `_` and backtick is closed. Try again or /cancel.")
        bot.register_next_step_handler(pm, process_wm_text, prompt_id); return
    set_setting('welcome_msg', text)
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    _wm_show(message.chat.id)

def process_wm_banner(message, prompt_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    if message.content_type == 'photo':
        set_setting('welcome_banner', message.photo[-1].file_id)
    elif (message.text or '').strip() == '-':
        set_setting('welcome_banner', '')
    else:
        pm = bot.reply_to(message, "⚠️ Send a photo, or `-` to remove the banner, or /cancel.", parse_mode='Markdown')
        bot.register_next_step_handler(pm, process_wm_banner, prompt_id); return
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    _wm_show(message.chat.id)

def process_wm_store(message, prompt_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    text = (message.text or '').strip()
    if not text or len(text) > 40:
        pm = bot.reply_to(message, "⚠️ Store name must be 1-40 characters. Try again or /cancel.")
        bot.register_next_step_handler(pm, process_wm_store, prompt_id); return
    set_setting('store_name', text)
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    _wm_show(message.chat.id)

def wm_dispatch(call):
    d, cid = call.data, call.message.chat.id
    if d == 'wm_prev':
        bot.answer_callback_query(call.id, "👁️ Preview sent")
        try: welcome_send(cid, call.from_user, create_main_menu_inline(call.from_user.id))
        except Exception as e: logger.error(f"welcome preview failed: {e}")
        return
    if d == 'wm_reset':
        set_setting('welcome_msg', '')
        bot.answer_callback_query(call.id, "🔄 Welcome message reset."); _wm_show(cid, call); return
    prompts = {
        'wm_edit': (f"✏️ Send the new <b>welcome message</b> (max {WM_MAX} characters).\n"
                    "Formatting: <code>*bold* _italic_ `code`</code>\n"
                    "Placeholders: <code>{name} {id} {store} {wallet}</code>", process_wm_text),
        'wm_banner': ("🖼️ Send a <b>photo</b> to use as the welcome banner.\nSend <code>-</code> to remove the current one.", process_wm_banner),
        'wm_store': ("🏪 Send the new <b>store name</b> (max 40 characters).", process_wm_store),
    }
    if d in prompts:
        txt, fn = prompts[d]
        bot.answer_callback_query(call.id)
        pm = bot.send_message(cid, txt + "\n\n/cancel to go back.", parse_mode='HTML')
        bot.register_next_step_handler(pm, fn, pm.message_id); return
    bot.answer_callback_query(call.id); _wm_show(cid, call)

# ---------- Admin: 📁 Free Upload Limit ----------
def free_limit():
    try: return max(0, int(get_setting('free_limit', FREE_USER_LIMIT)))
    except Exception: return FREE_USER_LIMIT

def ref_bonus():
    try: return max(0, int(get_setting('free_ref_bonus', REFERRAL_BONUS_SLOTS)))
    except Exception: return REFERRAL_BONUS_SLOTS

def _build_fl_menu():
    n, b = free_limit(), ref_bonus()
    lines = ["📁 <b>FREE UPLOAD LIMIT</b>", UI_LINE,
             "<blockquote>"
             f"👤 <b>Free users</b> › {n} file{'s' if n != 1 else ''}\n"
             f"🎁 <b>Referral bonus</b> › +{b} per friend\n"
             f"📤 <b>Uploads</b> › {'🟢 Allowed' if n > 0 else '🔴 Disabled for free users'}</blockquote>",
             "💡 <i>Applies instantly. Members, admins and users with a custom limit are not affected. "
             "Files already uploaded are kept if you lower the limit.</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('➖ 1', 'danger', callback_data='fl_dec'), ColorButton('➕ 1', 'success', callback_data='fl_inc'))
    # Fixed layout: every preset row has exactly 3 equal-width buttons (no cramped 5-button row)
    def _fl_preset(v):
        label = ('🚫 Off' if v == 0 else str(v)) + (' ✅' if v == n else '')
        return ColorButton(label, 'primary', callback_data=f'fl_set_{v}')
    m.row(*[_fl_preset(v) for v in (0, 1, 3)])
    m.row(*[_fl_preset(v) for v in (5, 10, 20)])
    m.row(ColorButton('✏️ Custom Limit', 'primary', callback_data='fl_custom'),
          ColorButton('🎁 Referral Bonus', 'primary', callback_data='fl_ref'))
    m.row(ColorButton('♻️ Reset to Default', 'danger', callback_data='fl_reset'))
    m.row(ColorButton('⬅️ Admin Menu', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _fl_edit(call):
    t, m = _build_fl_menu()
    try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, t, reply_markup=m, parse_mode='HTML')

def process_fl_value(message, key, prompt_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    mx = 1000 if key == 'free_limit' else 100
    try:
        v = int((message.text or '').strip())
        if v < 0 or v > mx: raise ValueError
    except ValueError:
        pm = bot.reply_to(message, f"⚠️ Send a whole number from 0 to {mx}, or /cancel.")
        bot.register_next_step_handler(pm, process_fl_value, key, prompt_id); return
    set_setting(key, v)
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    t, m = _build_fl_menu()
    bot.send_message(message.chat.id, t, reply_markup=m, parse_mode='HTML')

def fl_dispatch(call):
    d = call.data
    if d in ('fl_dec', 'fl_inc') or d.startswith('fl_set_'):
        if d == 'fl_dec': v = max(0, free_limit() - 1)
        elif d == 'fl_inc': v = min(1000, free_limit() + 1)
        else:
            try: v = int(d.split('_')[2])
            except Exception: bot.answer_callback_query(call.id); return
        set_setting('free_limit', v)
        bot.answer_callback_query(call.id, f"📁 Free limit: {v}")
        _fl_edit(call); return
    if d == 'fl_reset':
        set_setting('free_limit', FREE_USER_LIMIT); set_setting('free_ref_bonus', REFERRAL_BONUS_SLOTS)
        bot.answer_callback_query(call.id, "♻️ Reset to default."); _fl_edit(call); return
    if d in ('fl_custom', 'fl_ref'):
        key = 'free_limit' if d == 'fl_custom' else 'free_ref_bonus'
        bot.answer_callback_query(call.id)
        what = "free upload limit (0 disables uploads)" if key == 'free_limit' else "referral bonus (file slots per friend)"
        pm = bot.send_message(call.message.chat.id, f"✏️ Send the new <b>{what}</b> as a number.\n\n/cancel to go back.", parse_mode='HTML')
        bot.register_next_step_handler(pm, process_fl_value, key, pm.message_id); return
    bot.answer_callback_query(call.id); _fl_edit(call)

# ---------- Admin: 📁 Backup / Restore ----------
BK_MAX_SEND = 49 * 1024 * 1024  # Telegram bot upload limit is 50 MB
bk_waiting = set()              # admin ids currently expected to send a restore file

def _bk_fmt_size(n):
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or u == 'GB': return f"{n:.0f} {u}" if u == 'B' else f"{n:.1f} {u}"
        n /= 1024.0

def _bk_dir_size(path):
    total = 0
    for root, _d, files in os.walk(path):
        for f in files:
            try: total += os.path.getsize(os.path.join(root, f))
            except OSError: pass
    return total

def _bk_stats():
    tables = rows = 0
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            try:
                c = conn.cursor()
                names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                tables = len(names)
                for n in names:
                    rows += c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
            finally: conn.close()
    except Exception as e: logger.error(f"Backup stats error: {e}")
    db_size = os.path.getsize(DATABASE_PATH) if os.path.exists(DATABASE_PATH) else 0
    return tables, rows, db_size, _bk_dir_size(UPLOAD_BOTS_DIR)

def _build_bk_menu():
    tables, rows, db_size, files_size = _bk_stats()
    lines = ["📁 <b>BACKUP / RESTORE</b>", UI_LINE,
             "<blockquote>"
             f"🗄️ <b>Database</b> › <code>{os.path.basename(DATABASE_PATH)}</code>\n"
             f"👥 <b>Users</b> › {len(active_users)}\n"
             f"🗂️ <b>Tables</b> › {tables}\n"
             f"🧾 <b>Total rows</b> › {rows:,}\n"
             f"💾 <b>Database size</b> › {_bk_fmt_size(db_size)}\n"
             f"📦 <b>Hosted files</b> › {_bk_fmt_size(files_size)}</blockquote>",
             "📥 <b>Download Backup</b> — database + hosted files in one ZIP\n"
             "📤 <b>Restore Backup</b> — send a backup ZIP / .db to replace current data\n\n"
             "💡 <i>A safety copy of the current database is saved automatically before every restore.</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('📥 Download Backup', 'success', callback_data='bk_download'))
    m.row(ColorButton('📤 Restore Backup', 'primary', callback_data='bk_restore'))
    m.row(ColorButton('♻️ Refresh', 'primary', callback_data='bk_menu'),
          ColorButton('⬅️ Admin Menu', 'danger', callback_data='admin_panel'))
    return "\n".join(lines), m

def _bk_edit(call):
    t, m = _build_bk_menu()
    try: bot.edit_message_text(t, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, t, reply_markup=m, parse_mode='HTML')

def _bk_make_zip(include_files=True):
    """Build a backup ZIP in a temp dir. Returns (zip_path, tmp_dir, includes_files)."""
    tmp = tempfile.mkdtemp(prefix='bk_')
    db_copy = os.path.join(tmp, os.path.basename(DATABASE_PATH))
    with DB_LOCK:  # consistent snapshot via SQLite's online backup API
        src = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
        dst = sqlite3.connect(db_copy)
        try: src.backup(dst)
        finally: dst.close(); src.close()
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    zpath = os.path.join(tmp, f'backup_{stamp}.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(db_copy, os.path.basename(DATABASE_PATH))
        if include_files and os.path.isdir(UPLOAD_BOTS_DIR):
            for root, _d, files in os.walk(UPLOAD_BOTS_DIR):
                for f in files:
                    full = os.path.join(root, f)
                    z.write(full, os.path.join('upload_bots', os.path.relpath(full, UPLOAD_BOTS_DIR)))
    return zpath, tmp, include_files

def bk_send_backup(chat_id):
    tmp = None
    try:
        zpath, tmp, _ = _bk_make_zip(True)
        full = True
        if os.path.getsize(zpath) > BK_MAX_SEND:   # too big for Telegram -> database only
            os.remove(zpath)
            zpath, tmp2, _ = _bk_make_zip(False)
            shutil.rmtree(tmp, ignore_errors=True); tmp = tmp2; full = False
        cap = (f"📁 Backup • {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
               f"📦 {_bk_fmt_size(os.path.getsize(zpath))} • " + ("database + hosted files" if full else "database only (files too large for Telegram)"))
        with open(zpath, 'rb') as f:
            bot.send_document(chat_id, f, caption=cap, visible_file_name=os.path.basename(zpath))
    except Exception as e:
        logger.error(f"Backup error: {e}", exc_info=True)
        bot.send_message(chat_id, f"❌ Backup failed: {e}")
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)

def _bk_reload_memory():
    for d in (user_subscriptions, user_files, user_limits, mandatory_channels): d.clear()
    for s_ in (active_users, banned_users): s_.clear()
    admin_ids.clear(); admin_ids.update({ADMIN_ID, OWNER_ID})
    load_data()

def _bk_valid_db(path):
    try:
        conn = sqlite3.connect(path)
        try:
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': return False
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return {'active_users', 'user_files'} <= names or 'settings' in names
        finally: conn.close()
    except Exception: return False

def bk_process_restore(message):
    chat_id = message.chat.id
    doc = message.document
    name = (doc.file_name or '').lower()
    if not (name.endswith('.zip') or name.endswith('.db')):
        bot.reply_to(message, "⚠️ Send a backup <b>.zip</b> or <b>.db</b> file.", parse_mode='HTML'); return
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        bot.reply_to(message, "⚠️ Telegram bots can only download files up to 20 MB. Restore a smaller backup (database only)."); return
    status = bot.reply_to(message, "⏳ Restoring backup...")
    tmp = tempfile.mkdtemp(prefix='bkr_')
    try:
        fi = bot.get_file(doc.file_id)
        raw = os.path.join(tmp, 'upload.bin')
        with open(raw, 'wb') as f: f.write(bot.download_file(fi.file_path))

        new_db, files_dir = os.path.join(tmp, 'new.db'), None
        if name.endswith('.zip'):
            ex = os.path.join(tmp, 'x'); os.makedirs(ex)
            with zipfile.ZipFile(raw) as z:
                base = os.path.realpath(ex)
                for info in z.infolist():   # zip-slip protection
                    if not os.path.realpath(os.path.join(ex, info.filename)).startswith(base + os.sep) and info.filename.rstrip('/'):
                        raise ValueError("Unsafe path in ZIP")
                z.extractall(ex)
            found = None
            for root, _d, files in os.walk(ex):
                for f in files:
                    if f.endswith('.db') and os.sep + 'upload_bots' + os.sep not in os.path.join(root, f):
                        found = os.path.join(root, f); break
                if found: break
            if not found: raise ValueError("No .db file found inside the ZIP")
            shutil.copy2(found, new_db)
            cand = os.path.join(ex, 'upload_bots')
            if os.path.isdir(cand): files_dir = cand
        else:
            shutil.copy2(raw, new_db)

        if not _bk_valid_db(new_db): raise ValueError("This is not a valid bot database")

        # safety copy of the current DB, then swap
        safety = os.path.join(IROTECH_DIR, f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db")
        with DB_LOCK:
            if os.path.exists(DATABASE_PATH): shutil.copy2(DATABASE_PATH, safety)
            for ext in ('-wal', '-shm'):
                try: os.remove(DATABASE_PATH + ext)
                except OSError: pass
            shutil.copy2(new_db, DATABASE_PATH)
        restored_files = 0
        if files_dir:
            for root, _d, files in os.walk(files_dir):
                for f in files:
                    full = os.path.join(root, f)
                    dest = os.path.join(UPLOAD_BOTS_DIR, os.path.relpath(full, files_dir))
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy2(full, dest); restored_files += 1
        init_db()            # create any tables an older backup lacks
        _bk_reload_memory()
        bot.edit_message_text(f"✅ <b>Backup restored</b>\n{UI_LINE}\n👥 Users: {len(active_users)}\n📦 Files restored: {restored_files}\n"
                              f"💾 Safety copy: <code>{os.path.basename(safety)}</code>\n\n"
                              "⚠️ If hosted scripts were running, restart them from the admin panel.",
                              chat_id, status.message_id, parse_mode='HTML')
        t, m = _build_bk_menu(); bot.send_message(chat_id, t, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        logger.error(f"Restore error: {e}", exc_info=True)
        try: bot.edit_message_text(f"❌ Restore failed: {e}\nCurrent data was not changed.", chat_id, status.message_id)
        except Exception: bot.send_message(chat_id, f"❌ Restore failed: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def bk_dispatch(call):
    d, uid = call.data, call.from_user.id
    if d == 'bk_download':
        bot.answer_callback_query(call.id, "⏳ Preparing backup...")
        bk_send_backup(call.message.chat.id); return
    if d == 'bk_restore':
        bk_waiting.add(uid)
        bot.answer_callback_query(call.id)
        m = types.InlineKeyboardMarkup(); m.row(ColorButton('❌ Cancel', 'danger', callback_data='bk_cancel'))
        bot.send_message(call.message.chat.id,
                         "📤 <b>Send the backup file now</b> (.zip or .db, max 20 MB).\n\n"
                         "⚠️ This <b>replaces</b> all current data. A safety copy is kept automatically.",
                         reply_markup=m, parse_mode='HTML'); return
    if d == 'bk_cancel':
        bk_waiting.discard(uid)
        bot.answer_callback_query(call.id, "Cancelled")
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception: pass
        return
    bot.answer_callback_query(call.id); _bk_edit(call)

# ---------- Admin: 🛠️ Maintenance Mode ----------
import html as _html

MAINT_DEF_TITLE = "System Maintenance"
MAINT_DEF_MSG = ("Digital Mart BD is temporarily undergoing scheduled maintenance to upgrade "
                 "security and payment servers.\n\nPlease check back in a few minutes!")
MAINT_STORE = "Digital Mart BD"

def maint_on(): return get_setting('maint_on', '0') == '1'
def maint_blocks(uid): return uid not in admin_ids and maint_on()
def _mx(t): return _html.escape(str(t or ''))
def _maint_title(): return get_setting('maint_title', '') or MAINT_DEF_TITLE
def _maint_msg(): return get_setting('maint_msg', '') or MAINT_DEF_MSG
def _maint_back(): return get_setting('maint_back', '')

def _build_maint_customer_page():
    lines = [f"🛠️ <b>{_mx(_maint_title()).upper()}</b>", UI_LINE,
             f"<blockquote>{_mx(_maint_msg())}</blockquote>"]
    if _maint_back(): lines.append(f"⏱️ <b>Back at</b> › {_mx(_maint_back())}")
    lines += ["🔒 <b>Store</b> › Temporarily closed", "",
              f"💙 <i>Thank you for your patience — {_mx(store_name())}</i>"]
    m = types.InlineKeyboardMarkup()
    m.row(ColorButton('🔄 Check Again', 'primary', callback_data='maint_check'))
    return "\n".join(lines), m

def maint_send_page(chat_id, reply_to=None):
    text, m = _build_maint_customer_page()
    try: bot.send_message(chat_id, text, reply_markup=m, parse_mode='HTML')
    except Exception as e: logger.error(f"maintenance page send failed: {e}")

def _build_maint_menu():
    on = maint_on()
    lines = ["🛠️ <b>MAINTENANCE MODE</b>", UI_LINE,
             "<blockquote>"
             f"📡 <b>Status</b> › {'🔴 ENABLED' if on else '🟢 DISABLED'}\n"
             f"🏪 <b>Store</b> › {'🔒 Closed to customers' if on else '🛍️ Open &amp; accepting orders'}\n"
             "👑 <b>Admins</b> › ✅ Full access</blockquote>",
             "💬 <b>Message shown to customers</b>",
             f"<blockquote expandable>{_mx(_maint_msg())}</blockquote>",
             "🔴 <b>ENABLED</b> › <i>customers see the maintenance message</i>",
             "🟢 <b>DISABLED</b> › <i>store runs normally</i>", "",
             "💡 <i>Tap a state below to apply it instantly (✅ = current).</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🔴 ENABLED' + (' ✅' if on else ''), 'danger', callback_data='maint_on'),
          ColorButton('🟢 DISABLED' + ('' if on else ' ✅'), 'success', callback_data='maint_off'))
    m.row(ColorButton('🎨 Custom Page', 'primary', callback_data='maint_page'),
          ColorButton('👁️ Preview', 'primary', callback_data='maint_prev'))
    m.row(ColorButton('🖥️ Host Status', 'primary', callback_data='maint_host'),
          ColorButton('⬅️ Admin Menu', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _build_maint_page_editor():
    msg = _maint_msg().replace('\n', ' ')
    msg = msg if len(msg) <= 60 else msg[:60] + '…'
    lines = ["🎨 <b>CUSTOM MAINTENANCE PAGE</b>", UI_LINE,
             "<blockquote>"
             f"🏷️ <b>Title</b> › {_mx(_maint_title())}\n"
             f"💬 <b>Message</b> › {_mx(msg)}\n"
             f"⏱️ <b>Back at</b> › {_mx(_maint_back()) or '—'}</blockquote>",
             "💡 <i>Tap a field to edit it. Customers see this page while maintenance is ENABLED.</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🏷️ Title', 'primary', callback_data='maint_edit_title'),
          ColorButton('💬 Message', 'primary', callback_data='maint_edit_msg'))
    m.row(ColorButton('⏱️ Back at', 'primary', callback_data='maint_edit_back'),
          ColorButton('👁️ Preview', 'success', callback_data='maint_prev'))
    m.row(ColorButton('♻️ Reset to Default', 'danger', callback_data='maint_reset'))
    m.row(ColorButton('⬅️ Maintenance', 'primary', callback_data='maint_menu'))
    return "\n".join(lines), m

def _build_maint_host():
    running = 0
    for uid, files in list(user_files.items()):
        for fn, _t in list(files):
            try:
                if is_bot_running(uid, fn): running += 1
            except Exception: pass
    try: cpu, ram = psutil.cpu_percent(interval=0.2), psutil.virtual_memory().percent
    except Exception: cpu = ram = 0
    lines = ["🖥️ <b>HOST STATUS</b>", UI_LINE,
             "<blockquote>"
             f"🔐 <b>Hosting</b> › {'🔒 Locked (admins only)' if bot_locked else '🔓 Unlocked'}\n"
             f"🤖 <b>Running scripts</b> › {running}\n"
             f"⚙️ <b>CPU</b> › {cpu:.0f}%\n"
             f"🧠 <b>RAM</b> › {ram:.0f}%</blockquote>",
             "💡 <i>Locking hosting only stops customers from using script hosting. It is separate from Maintenance Mode.</i>"]
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🔓 Unlock Hosting' if bot_locked else '🔒 Lock Hosting', 'success' if bot_locked else 'danger', callback_data='maint_hostlock'),
          ColorButton('🔄 Refresh', 'primary', callback_data='maint_host'))
    m.row(ColorButton('⬅️ Maintenance', 'primary', callback_data='maint_menu'))
    return "\n".join(lines), m

def _maint_edit(call, text, m):
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        if "message is not modified" not in str(e):
            bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='HTML')

_MAINT_PROMPTS = {
    'title': "🏷️ Send the new <b>title</b> (max 40 characters).",
    'msg':   "💬 Send the new <b>message</b> customers will see (max 600 characters).",
    'back':  "⏱️ Send when the store will be back (e.g. <code>6:00 PM</code> or <code>Tomorrow 10 AM</code>).\nSend <code>-</code> to clear it.",
}

def process_maint_field(message, field, prompt_id):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    text = (message.text or '').strip()
    limit = {'title': 40, 'msg': 600, 'back': 60}[field]
    if field == 'back' and text == '-': text = ''
    elif not text or len(text) > limit:
        pm = bot.reply_to(message, f"⚠️ Must be 1-{limit} characters. Try again or /cancel.")
        bot.register_next_step_handler(pm, process_maint_field, field, prompt_id); return
    set_setting({'title': 'maint_title', 'msg': 'maint_msg', 'back': 'maint_back'}[field], text)
    for mid in (message.message_id, prompt_id):
        try: bot.delete_message(message.chat.id, mid)
        except Exception: pass
    t, m = _build_maint_page_editor()
    bot.send_message(message.chat.id, t, reply_markup=m, parse_mode='HTML')

def maint_check_callback(call):
    if maint_blocks(call.from_user.id):
        bot.answer_callback_query(call.id, "🛠️ Still under maintenance. Please check back soon.", show_alert=True); return
    bot.answer_callback_query(call.id, "✅ We're back!")
    try:
        bot.edit_message_text("✅ <b>We're back online!</b>\nSend /start to continue.", call.message.chat.id,
                              call.message.message_id, parse_mode='HTML')
    except Exception: pass

def maint_dispatch(call):
    global bot_locked
    d = call.data
    if d in ('maint_on', 'maint_off'):
        set_setting('maint_on', '1' if d == 'maint_on' else '0')
        logger.warning(f"Maintenance {'ENABLED' if d == 'maint_on' else 'DISABLED'} by admin {call.from_user.id}")
        bot.answer_callback_query(call.id, "🔴 Maintenance enabled." if d == 'maint_on' else "🟢 Maintenance disabled.")
        _maint_edit(call, *_build_maint_menu()); return
    if d == 'maint_prev':
        bot.answer_callback_query(call.id, "👁️ Preview sent")
        t, m = _build_maint_customer_page()
        bot.send_message(call.message.chat.id, "👁️ <b>Customer preview</b>\n\n" + t, reply_markup=m, parse_mode='HTML'); return
    if d.startswith('maint_edit_'):
        field = d.split('_')[2]
        if field not in _MAINT_PROMPTS: bot.answer_callback_query(call.id); return
        bot.answer_callback_query(call.id)
        pm = bot.send_message(call.message.chat.id, _MAINT_PROMPTS[field] + "\n\n/cancel to go back.", parse_mode='HTML')
        bot.register_next_step_handler(pm, process_maint_field, field, pm.message_id); return
    if d == 'maint_reset':
        for k in ('maint_title', 'maint_msg', 'maint_back'): set_setting(k, '')
        bot.answer_callback_query(call.id, "♻️ Reset to default.")
        _maint_edit(call, *_build_maint_page_editor()); return
    if d == 'maint_hostlock':
        bot_locked = not bot_locked
        bot.answer_callback_query(call.id, "🔒 Hosting locked." if bot_locked else "🔓 Hosting unlocked.")
        _maint_edit(call, *_build_maint_host()); return
    bot.answer_callback_query(call.id)
    if d == 'maint_page': _maint_edit(call, *_build_maint_page_editor())
    elif d == 'maint_host': _maint_edit(call, *_build_maint_host())
    else: _maint_edit(call, *_build_maint_menu())

# ---------- Admin: 👥 User Management (search + profile card) ----------
UM_RECENT = 5
_um_names = {}

def _um_chat_info(uid):
    """(display name, username or None) via Telegram, cached; falls back to the ID."""
    if uid in _um_names: return _um_names[uid]
    try:
        ch = bot.get_chat(uid)
        name = ' '.join(x for x in (ch.first_name, ch.last_name) if x) or str(uid)
        info = (name, ch.username)
    except Exception:
        info = (str(uid), None)
    _um_names[uid] = info
    return info

def _um_protected(uid):
    return uid == OWNER_ID or uid in admin_ids

def _um_resolve(text):
    t = (text or '').strip()
    if re.fullmatch(r'\d{5,15}', t): return int(t)
    if re.fullmatch(r'@?[A-Za-z][A-Za-z0-9_]{3,31}', t):
        try: return bot.get_chat('@' + t.lstrip('@')).id
        except Exception: return None
    return None

def _um_fmt_ts(s):
    try: return datetime.fromisoformat(s).strftime('%Y-%m-%d %H:%M:%S')
    except Exception: return '—'

def _build_um_search_view():
    rows = _db('SELECT user_id FROM active_users ORDER BY last_seen DESC LIMIT ?', (UM_RECENT,), fetch='all') or []
    lines = ["👥 *USER MANAGEMENT*", UI_LINE,
             "✍️ Send a *Telegram ID*",
             "🔖 or an *@username*",
             "to open their profile.", UI_LINE,
             "👇 _Or pick a recent user:_"]
    m = types.InlineKeyboardMarkup(row_width=1)
    for i, (uid,) in enumerate(rows):
        name, _u = _um_chat_info(uid)
        m.row(ColorButton(f"👤 {name} — {uid}"[:60], 'primary' if i % 2 == 0 else 'success', callback_data=f"usr_open_{uid}"))
    m.row(ColorButton('🛠️ More Tools', 'primary', callback_data='user_tools'))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'success', callback_data='admin_panel'))
    return "\n".join(lines), m

def _build_um_profile_view(uid):
    name, uname = _um_chat_info(uid)
    row = _db('SELECT join_date, last_seen FROM active_users WHERE user_id=?', (uid,), fetch='one')
    joined, seen = (_um_fmt_ts(row[0]), _um_fmt_ts(row[1])) if row else ('—', '—')
    banned = uid in banned_users
    role, _x = get_user_status(uid)
    limit = get_user_file_limit(uid)
    lim = '∞' if limit == float('inf') else limit
    lines = ["👤 *USER PROFILE*", UI_LINE, f"✨ *{_md(name)}*", "",
             f"🆔 ID › `{uid}`",
             f"🔗 Username › {('@' + _md(uname)) if uname else '_not set_'}",
             f"🌐 Profile › {('t.me/' + _md(uname)) if uname else f'tg://user?id={uid}'}",
             f"🚦 Status › {'🔴 Blocked' if banned else '🟢 Active'}",
             f"🔰 Role › {role}",
             UI_LINE,
             f"💰 Balance › *{CURRENCY}{get_balance(uid):,.0f}*" if float(get_balance(uid)).is_integer()
             else f"💰 Balance › *{CURRENCY}{get_balance(uid):,.2f}*",
             f"📁 Files › {get_user_file_count(uid)} / {lim}",
             f"📅 Joined › `{joined}`",
             f"🕒 Last Active › `{seen}`"]
    url = f"https://t.me/{uname}" if uname else f"tg://user?id={uid}"
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('👤 Open Profile', 'primary', url=url))
    if not _um_protected(uid):
        m.row(ColorButton('✅ Unblock' if banned else '🚫 Block', 'success' if banned else 'danger', callback_data=f"usr_blk_{uid}"),
              ColorButton('🗑️ Delete User', 'danger', callback_data=f"usr_del_{uid}"))
    m.row(ColorButton('➕ Add Balance', 'success', callback_data=f"usr_add_{uid}"),
          ColorButton('➖ Deduct Balance', 'danger', callback_data=f"usr_ded_{uid}"))
    m.row(ColorButton('🔎 Search Another User', 'success', callback_data='usr_search'))
    m.row(ColorButton('⬅️ Return to Admin Panel', 'primary', callback_data='admin_panel'))
    return "\n".join(lines), m

def _um_show_search(chat_id, message_id=None, call=None):
    text, m = _build_um_search_view()
    sent = None
    if call is not None:
        try:
            bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown')
            sent = call.message
        except Exception as e:
            if "message is not modified" in str(e): sent = call.message
            else: sent = bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown')
    else:
        sent = bot.send_message(chat_id, text, reply_markup=m, parse_mode='Markdown')
    bot.register_next_step_handler(sent, process_um_search)

def process_um_search(message):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    uid = _um_resolve(message.text)
    if uid is None:
        msg = bot.reply_to(message, "⚠️ Couldn't find that user. Send a numeric Telegram ID (or a public @username), or /cancel.")
        bot.register_next_step_handler(msg, process_um_search); return
    text, m = _build_um_profile_view(uid)
    bot.send_message(message.chat.id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def user_tools_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("🛠️ User Tools\nBan, limits, info and full user list.", call.message.chat.id,
                              call.message.message_id, reply_markup=create_user_management_menu())
    except Exception as e: logger.error(f"Error showing user tools: {e}")

def _um_amount_prompt(call, uid, neg):
    bot.answer_callback_query(call.id)
    verb = 'deduct' if neg else 'add'
    msg = bot.send_message(call.message.chat.id,
                           f"{'➖' if neg else '➕'} Send the amount to *{verb}* for `{uid}` (current: *{money(get_balance(uid))}*).\n/cancel to abort.",
                           parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_um_amount, uid, neg)

def process_um_amount(message, uid, neg):
    if message.from_user.id not in admin_ids: return
    if _step_abort(message): return
    amt = parse_amount(message.text)
    if amt is None or amt > 10000000:
        msg = bot.reply_to(message, "⚠️ Invalid amount. Send a positive number, or /cancel.")
        bot.register_next_step_handler(msg, process_um_amount, uid, neg); return
    new_bal = change_balance(uid, -amt if neg else amt)
    if new_bal is None:
        bot.reply_to(message, "❌ User balance is too low to deduct that amount."); return
    try: bot.send_message(uid, f"{'➖ Deducted' if neg else '➕ Added'}: *{money(amt)}*\n💳 New Balance: *{money(new_bal)}*", parse_mode='Markdown')
    except Exception: pass
    text, m = _build_um_profile_view(uid)
    bot.send_message(message.chat.id, f"✅ Done — balance is now *{money(new_bal)}*.", parse_mode='Markdown')
    bot.send_message(message.chat.id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)

def _um_delete_user(uid):
    remove_subscription_db(uid)
    for q in ('DELETE FROM active_users WHERE user_id=?', 'DELETE FROM balances WHERE user_id=?',
              'DELETE FROM user_limits WHERE user_id=?', 'DELETE FROM banned_users WHERE user_id=?'):
        _db(q, (uid,), commit=True)
    active_users.discard(uid); banned_users.discard(uid); user_limits.pop(uid, None); _um_names.pop(uid, None)

def um_dispatch(call):
    parts = call.data.split('_')          # usr_<action>_<uid>
    action = parts[1]
    admin_id = call.from_user.id
    if action == 'search':
        bot.answer_callback_query(call.id)
        _um_show_search(call.message.chat.id, call=call); return
    try: uid = int(parts[2])
    except Exception:
        bot.answer_callback_query(call.id, "Invalid user.", show_alert=True); return
    if action == 'open':
        bot.answer_callback_query(call.id)
        text, m = _build_um_profile_view(uid)
        try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)
        except Exception as e:
            if "message is not modified" not in str(e):
                bot.send_message(call.message.chat.id, text, reply_markup=m, parse_mode='Markdown', disable_web_page_preview=True)
        return
    if action in ('blk', 'del', 'delok') and _um_protected(uid):
        bot.answer_callback_query(call.id, "🛡️ Owner/admins can't be blocked or deleted.", show_alert=True); return
    if action == 'blk':
        if uid in banned_users: unban_user_db(uid); note = "✅ User unblocked."
        else: ban_user_db(uid, 'Blocked via admin panel', admin_id); note = "🚫 User blocked."
        bot.answer_callback_query(call.id, note)
        text, m = _build_um_profile_view(uid); _edit_or_send(call, text, m)
    elif action == 'del':
        bot.answer_callback_query(call.id)
        m = types.InlineKeyboardMarkup(row_width=2)
        m.row(ColorButton('✅ Yes, Delete', 'danger', callback_data=f"usr_delok_{uid}"),
              ColorButton('❌ No, Keep', 'success', callback_data=f"usr_open_{uid}"))
        _edit_or_send(call, f"🗑️ *Delete user `{uid}`?*\n{UI_LINE}\nRemoves their profile record, balance, plan and custom limit.\nHosted files are not touched. This can't be undone.", m)
    elif action == 'delok':
        _um_delete_user(uid)
        bot.answer_callback_query(call.id, "🗑️ User deleted.")
        _um_show_search(call.message.chat.id, call=call)
    elif action == 'add': _um_amount_prompt(call, uid, False)
    elif action == 'ded': _um_amount_prompt(call, uid, True)
    else: bot.answer_callback_query(call.id)

def ban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🚫 Enter User ID to ban and reason (e.g., `12345678 Spamming`)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_ban_user)

def process_ban_user(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Ban cancelled.")
        return
    
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Format: `user_id reason`\nExample: `12345678 Spamming`")
            return
        
        user_id = int(parts[0])
        reason = ' '.join(parts[1:])
        
        if user_id <= 0: raise ValueError("ID must be positive")
        if user_id == OWNER_ID: bot.reply_to(message, "⚠️ Cannot ban owner."); return
        if user_id in admin_ids: bot.reply_to(message, "⚠️ Cannot ban admin."); return
        
        if ban_user_db(user_id, reason, admin_id):
            bot.reply_to(message, f"✅ User `{user_id}` banned.\nReason: {reason}")
            # Stop all scripts for banned user
            for file_name, _ in user_files.get(user_id, []):
                script_key = f"{user_id}_{file_name}"
                if script_key in bot_scripts:
                    kill_process_tree(bot_scripts[script_key])
                    del bot_scripts[script_key]
            
            try:
                bot.send_message(user_id, f"🚫 You have been banned from using this bot.\nReason: {reason}")
            except Exception as e:
                logger.error(f"Failed to notify banned user {user_id}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to ban user.")
            
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error banning user: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def unban_user_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "✅ Enter User ID to unban\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_unban_user)

def process_unban_user(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Unban cancelled.")
        return
    
    try:
        user_id = int(message.text.strip())
        if user_id <= 0: raise ValueError("ID must be positive")
        
        if user_id not in banned_users:
            bot.reply_to(message, f"ℹ️ User `{user_id}` is not banned.")
            return
        
        if unban_user_db(user_id):
            bot.reply_to(message, f"✅ User `{user_id}` unbanned.")
            try:
                bot.send_message(user_id, "✅ Your ban has been lifted. You can now use the bot again.")
            except Exception as e:
                logger.error(f"Failed to notify unbanned user {user_id}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to unban user.")
            
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error unbanning user: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def user_info_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "👤 Enter User ID to get info\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_user_info)

def process_user_info(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Info request cancelled.")
        return
    
    try:
        user_id = int(message.text.strip())
        if user_id <= 0: raise ValueError("ID must be positive")
        
        # Gather user information
        info_parts = []
        
        # Basic info
        info_parts.append(f"👤 **User ID:** `{user_id}`")
        
        # Status
        if user_id == OWNER_ID:
            info_parts.append("👑 **Status:** Owner")
        elif user_id in admin_ids:
            info_parts.append("🛡️ **Status:** Admin")
        elif user_id in banned_users:
            info_parts.append("🚫 **Status:** Banned")
        elif user_id in user_subscriptions:
            expiry = user_subscriptions[user_id].get('expiry')
            if expiry and expiry > datetime.now():
                days_left = (expiry - datetime.now()).days
                _pn = user_subscriptions[user_id].get('plan_name') or 'Premium'
                _exp = "Never expires" if days_left > 3650 else f"Expires in {days_left} days"
                info_parts.append(f"⭐ **Status:** {_pn} ({_exp})")
            else:
                info_parts.append("🆓 **Status:** Free User (Expired subscription)")
        else:
            info_parts.append("🆓 **Status:** Free User")
        
        # Files
        file_count = get_user_file_count(user_id)
        file_limit = get_user_file_limit(user_id)
        info_parts.append(f"📁 **Files:** {file_count}/{file_limit if file_limit != float('inf') else 'Unlimited'}")
        
        # Custom limit
        if user_id in user_limits:
            info_parts.append(f"⚙️ **Custom Limit:** {fmt_file_limit(user_limits[user_id])}")
        
        # Active scripts
        running_scripts = 0
        for file_name, _ in user_files.get(user_id, []):
            if is_bot_running(user_id, file_name):
                running_scripts += 1
        info_parts.append(f"🤖 **Running Scripts:** {running_scripts}")
        
        # Last seen (if in active users)
        if user_id in active_users:
            info_parts.append("🟢 **Status:** Active")
        
        info_text = "\n".join(info_parts)
        bot.reply_to(message, info_text, parse_mode='Markdown')
        
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error getting user info: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def all_users_callback(call):
    bot.answer_callback_query(call.id)
    try:
        if not active_users:
            bot.edit_message_text("👥 No active users yet.", call.message.chat.id, call.message.message_id)
            return
        
        users_list = list(active_users)
        chunk_size = 20
        total_pages = (len(users_list) + chunk_size - 1) // chunk_size
        
        # Create pagination
        current_page = 0
        display_users_list(call.message.chat.id, call.message.message_id, users_list, current_page, total_pages, chunk_size)
        
    except Exception as e:
        logger.error(f"Error displaying all users: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error displaying users.", show_alert=True)

def display_users_list(chat_id, message_id, users_list, page, total_pages, chunk_size):
    start_idx = page * chunk_size
    end_idx = min(start_idx + chunk_size, len(users_list))
    
    user_chunk = users_list[start_idx:end_idx]
    
    message_text = f"👥 **Active Users** (Page {page + 1}/{total_pages})\n\n"
    for i, user_id in enumerate(user_chunk, start=start_idx + 1):
        status = ""
        if user_id == OWNER_ID: status = "👑"
        elif user_id in admin_ids: status = "🛡️"
        elif user_id in banned_users: status = "🚫"
        elif user_id in user_subscriptions and user_subscriptions[user_id].get('expiry', datetime.min) > datetime.now():
            status = "⭐"
        else: status = "🆓"
        
        message_text += f"{i}. `{user_id}` {status}\n"
    
    markup = types.InlineKeyboardMarkup(row_width=3)
    
    if total_pages > 1:
        page_buttons = []
        if page > 0:
            page_buttons.append(types.InlineKeyboardButton("⬅️ Previous", callback_data=f"users_page_{page-1}"))
        
        page_buttons.append(types.InlineKeyboardButton(f"{page+1}/{total_pages}", callback_data="noop"))
        
        if page < total_pages - 1:
            page_buttons.append(types.InlineKeyboardButton("Next ➡️", callback_data=f"users_page_{page+1}"))
        
        markup.row(*page_buttons)
    
    markup.row(types.InlineKeyboardButton("🔙 Back to User Management", callback_data='user_management'))
    
    try:
        bot.edit_message_text(message_text, chat_id, message_id, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error editing users list: {e}")

@bot.callback_query_handler(func=lambda call: call.data.startswith('users_page_'))
def handle_users_page(call):
    if call.from_user.id not in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Admin only.", show_alert=True)
        return
    
    try:
        page = int(call.data.split('_')[2])
        users_list = list(active_users)
        chunk_size = 20
        total_pages = (len(users_list) + chunk_size - 1) // chunk_size
        
        if 0 <= page < total_pages:
            bot.answer_callback_query(call.id)
            display_users_list(call.message.chat.id, call.message.message_id, users_list, page, total_pages, chunk_size)
    except Exception as e:
        logger.error(f"Error handling users page: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error.", show_alert=True)

def set_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🔧 Enter User ID and new limit (e.g., `12345678 50`, or `-1` for ♾️ unlimited)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_set_user_limit)

def process_set_user_limit(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Limit set cancelled.")
        return
    
    try:
        parts = message.text.split()
        if len(parts) != 2: raise ValueError("Format: user_id limit")
        
        user_id = int(parts[0])
        limit = int(parts[1])
        
        if user_id <= 0: raise ValueError("ID must be positive")
        if limit != UNLIMITED_FLAG and limit <= 0: raise ValueError("Limit must be positive, or -1 for unlimited")
        
        if set_user_limit_db(user_id, limit, admin_id):
            _lim_txt = "♾️ unlimited" if limit == UNLIMITED_FLAG else str(limit)
            bot.reply_to(message, f"✅ Set file limit {_lim_txt} for user `{user_id}`")
            try:
                bot.send_message(user_id, f"⚙️ Your file upload limit has been set to {_lim_txt}")
            except Exception as e:
                logger.error(f"Failed to notify user {user_id}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to set limit.")
            
    except ValueError as e:
        bot.reply_to(message, f"⚠️ Invalid input: {e}\nFormat: `user_id limit`")
    except Exception as e:
        logger.error(f"Error setting user limit: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

def remove_user_limit_callback(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "🗑️ Enter User ID to remove custom limit\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_remove_user_limit)

def process_remove_user_limit(message):
    admin_id = message.from_user.id
    if admin_id not in admin_ids: bot.reply_to(message, "⚠️ Not authorized."); return
    
    if message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Limit removal cancelled.")
        return
    
    try:
        user_id = int(message.text.strip())
        if user_id <= 0: raise ValueError("ID must be positive")
        
        if user_id not in user_limits:
            bot.reply_to(message, f"ℹ️ User `{user_id}` has no custom limit.")
            return
        
        if remove_user_limit_db(user_id):
            bot.reply_to(message, f"✅ Removed custom limit for user `{user_id}`")
            try:
                bot.send_message(user_id, "⚙️ Your custom file limit has been removed")
            except Exception as e:
                logger.error(f"Failed to notify user {user_id}: {e}")
        else:
            bot.reply_to(message, "❌ Failed to remove limit.")
            
    except ValueError:
        bot.reply_to(message, "⚠️ Invalid user ID. Must be a number.")
    except Exception as e:
        logger.error(f"Error removing user limit: {e}", exc_info=True)
        bot.reply_to(message, f"❌ Error: {str(e)}")

# --- Admin Settings Callbacks ---
def admin_settings_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("⚙️ Admin Settings\nSelect action:", call.message.chat.id, 
                              call.message.message_id, reply_markup=create_admin_settings_menu())
    except Exception as e: logger.error(f"Error showing admin settings: {e}")

def system_info_callback(call):
    bot.answer_callback_query(call.id)
    try:
        # Get system information
        import platform
        
        info_parts = []
        
        # Bot info
        info_parts.append("🤖 **Bot Information:**")
        info_parts.append(f"• Python: {platform.python_version()}")
        info_parts.append(f"• Platform: {platform.platform()}")
        info_parts.append(f"• Uptime: {time.strftime('%H:%M:%S', time.gmtime(time.time() - psutil.boot_time()))}")
        
        # System info
        info_parts.append("\n💻 **System Information:**")
        try:
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            info_parts.append(f"• CPU Usage: {cpu_percent}%")
            info_parts.append(f"• Memory: {memory.percent}% used ({memory.used//1024//1024}MB/{memory.total//1024//1024}MB)")
            info_parts.append(f"• Disk: {disk.percent}% used ({disk.used//1024//1024}MB/{disk.total//1024//1024}MB)")
        except Exception as e:
            info_parts.append(f"• System stats error: {str(e)}")
        
        # Bot stats
        info_parts.append("\n📊 **Bot Statistics:**")
        info_parts.append(f"• Active Users: {len(active_users)}")
        info_parts.append(f"• Running Scripts: {len(bot_scripts)}")
        info_parts.append(f"• Total Files: {sum(len(files) for files in user_files.values())}")
        info_parts.append(f"• Bot Status: {'🔒 Locked' if bot_locked else '🔓 Unlocked'}")
        
        info_text = "\n".join(info_parts)
        
        bot.edit_message_text(info_text, call.message.chat.id, call.message.message_id, 
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing system info: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing system info.", show_alert=True)

def bot_performance_callback(call):
    bot.answer_callback_query(call.id)
    try:
        # Calculate performance metrics
        performance_parts = []
        
        # Script performance
        running_scripts = len(bot_scripts)
        total_files = sum(len(files) for files in user_files.values())
        
        performance_parts.append("📈 **Bot Performance Metrics:**")
        performance_parts.append(f"• Running Scripts: {running_scripts}")
        performance_parts.append(f"• Total Scripts: {total_files}")
        performance_parts.append(f"• Uptime Ratio: {running_scripts}/{total_files} ({running_scripts/total_files*100:.1f}% if total > 0)")
        
        # Resource usage
        try:
            bot_process = psutil.Process()
            memory_usage = bot_process.memory_info().rss / 1024 / 1024  # MB
            cpu_usage = bot_process.cpu_percent(interval=0.5)
            
            performance_parts.append(f"\n💾 **Resource Usage:**")
            performance_parts.append(f"• Memory: {memory_usage:.1f} MB")
            performance_parts.append(f"• CPU: {cpu_usage:.1f}%")
        except Exception as e:
            performance_parts.append(f"\n⚠️ Resource stats error: {str(e)}")
        
        # Database stats
        performance_parts.append(f"\n🗄️ **Database:**")
        performance_parts.append(f"• Active Users: {len(active_users)}")
        performance_parts.append(f"• Subscriptions: {len(user_subscriptions)}")
        performance_parts.append(f"• Banned Users: {len(banned_users)}")
        performance_parts.append(f"• Custom Limits: {len(user_limits)}")
        
        performance_text = "\n".join(performance_parts)
        
        bot.edit_message_text(performance_text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error showing performance: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing performance.", show_alert=True)

def cleanup_files_callback(call):
    bot.answer_callback_query(call.id, "🧹 Cleaning up temporary files...")
    
    try:
        # Clean up empty user directories
        cleaned_dirs = 0
        cleaned_files = 0
        
        for user_dir in os.listdir(UPLOAD_BOTS_DIR):
            user_path = os.path.join(UPLOAD_BOTS_DIR, user_dir)
            if os.path.isdir(user_path):
                # Check if directory is empty
                if not os.listdir(user_path):
                    try:
                        os.rmdir(user_path)
                        cleaned_dirs += 1
                    except Exception as e:
                        logger.error(f"Error removing empty dir {user_path}: {e}")
                
                # Clean old log files (older than 7 days)
                else:
                    for file_name in os.listdir(user_path):
                        if file_name.endswith('.log'):
                            file_path = os.path.join(user_path, file_name)
                            try:
                                file_age = time.time() - os.path.getmtime(file_path)
                                if file_age > 7 * 24 * 3600:  # 7 days
                                    os.remove(file_path)
                                    cleaned_files += 1
                            except Exception as e:
                                logger.error(f"Error cleaning log file {file_path}: {e}")
        
        result_msg = f"🧹 **Cleanup Complete:**\n• Removed empty directories: {cleaned_dirs}\n• Cleared old log files: {cleaned_files}"
        
        bot.edit_message_text(result_msg, call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
        
    except Exception as e:
        logger.error(f"Error during cleanup: {e}", exc_info=True)
        bot.edit_message_text(f"❌ Cleanup error: {str(e)}", call.message.chat.id, call.message.message_id)

def install_logs_callback(call):
    bot.answer_callback_query(call.id)
    try:
        with DB_LOCK:
            conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            c = conn.cursor()
            c.execute('SELECT user_id, module_name, package_name, status, install_date FROM install_logs ORDER BY install_date DESC LIMIT 20')
            logs = c.fetchall()
            conn.close()
        
        if not logs:
            bot.edit_message_text("📋 **No installation logs found**", call.message.chat.id, 
                                  call.message.message_id, reply_markup=create_admin_settings_menu())
            return
        
        log_text = "📋 **Recent Installation Logs (Last 20):**\n\n"
        for user_id, module_name, package_name, status, install_date in logs:
            status_icon = "✅" if status == "success" else "❌" if status == "failed" else "⚠️"
            log_text += f"{status_icon} `{user_id}`: {module_name} -> {package_name}\n"
            log_text += f"   📅 {install_date[:19]}\n\n"
        
        bot.edit_message_text(log_text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_admin_settings_menu(), parse_mode='Markdown')
        
    except Exception as e:
        logger.error(f"Error showing install logs: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "Error showing logs.", show_alert=True)

def admin_install_callback(call):
    bot.answer_callback_query(call.id)
    _logic_admin_install(call.message)

# --- Mandatory Channels Callbacks ---
def manage_mandatory_channels_callback(call):
    """Handle mandatory channels management request"""
    bot.answer_callback_query(call.id)
    try:
        bot.edit_message_text("📢 Manage Mandatory Channels\nChoose desired action:",
                              call.message.chat.id, call.message.message_id, 
                              reply_markup=create_mandatory_channels_menu())
    except Exception as e:
        logger.error(f"Error showing channel management menu: {e}")

def add_mandatory_channel_callback(call):
    """Add new mandatory channel"""
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, "📢 Send channel ID or username (example: @channel_username or -1001234567890)\n/cancel to cancel")
    bot.register_next_step_handler(msg, process_add_channel)

def process_add_channel(message):
    """Process channel addition"""
    admin_id = message.from_user.id
    if admin_id not in admin_ids:
        bot.reply_to(message, "⚠️ Not authorized.")
        return
        
    if message.text and message.text.lower() == '/cancel':
        bot.reply_to(message, "❌ Channel addition cancelled.")
        return
        
    channel_identifier = message.text.strip()
    
    try:
        # Get channel info
        chat = bot.get_chat(channel_identifier)
        channel_id = str(chat.id)
        channel_username = f"@{chat.username}" if chat.username else ""
        channel_name = chat.title
        
        # Ensure bot is admin in the channel
        try:
            bot_member = bot.get_chat_member(channel_id, bot.get_me().id)
            if bot_member.status not in ['administrator', 'creator']:
                bot.reply_to(message, f"❌ Bot is not admin in the channel! Must be promoted first.")
                return
        except Exception as e:
            bot.reply_to(message, f"❌ Bot is not admin in the channel or cannot access it!")
            return
            
        # Save channel to database
        if save_mandatory_channel(channel_id, channel_username, channel_name, admin_id):
            bot.reply_to(message, f"✅ Mandatory channel added:\n**{channel_name}**\n{channel_username or channel_id}")
        else:
            bot.reply_to(message, "❌ Failed to add channel. Try again.")
            
    except Exception as e:
        logger.error(f"Error adding channel: {e}")
        bot.reply_to(message, f"❌ Error adding channel: {str(e)}")

def remove_mandatory_channel_callback(call):
    """Remove mandatory channel"""
    if not mandatory_channels:
        bot.answer_callback_query(call.id, "❌ No mandatory channels.", show_alert=True)
        return
        
    bot.answer_callback_query(call.id)
    
    markup = types.InlineKeyboardMarkup()
    for channel_id, channel_info in mandatory_channels.items():
        channel_name = channel_info.get('name', 'Unknown')
        button_text = f"🗑️ {channel_name}"
        markup.add(types.InlineKeyboardButton(button_text, callback_data=f'remove_channel_{channel_id}'))
    
    markup.add(types.InlineKeyboardButton("🔙 Back", callback_data='manage_mandatory_channels'))
    
    try:
        bot.edit_message_text("📢 Choose channel to delete:",
                              call.message.chat.id, call.message.message_id, 
                              reply_markup=markup)
    except Exception as e:
        logger.error(f"Error showing remove channel menu: {e}")

def process_remove_channel(call):
    """Process channel removal"""
    channel_id = call.data.replace('remove_channel_', '')
    
    if channel_id in mandatory_channels:
        channel_name = mandatory_channels[channel_id].get('name', 'Unknown')
        if remove_mandatory_channel_db(channel_id):
            bot.answer_callback_query(call.id, f"✅ Channel deleted: {channel_name}")
            try:
                bot.edit_message_text(f"✅ Mandatory channel deleted: **{channel_name}**",
                                      call.message.chat.id, call.message.message_id,
                                      reply_markup=create_mandatory_channels_menu(), parse_mode='Markdown')
            except Exception as e:
                logger.error(f"Error updating message after channel removal: {e}")
        else:
            bot.answer_callback_query(call.id, "❌ Failed to delete channel.", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "❌ Channel not found.", show_alert=True)

def list_mandatory_channels_callback(call):
    """Show list of mandatory channels"""
    bot.answer_callback_query(call.id)
    
    if not mandatory_channels:
        message_text = "📢 **No mandatory channels currently**"
    else:
        message_text = "📢 **Mandatory Channels:**\n\n"
        for channel_id, channel_info in mandatory_channels.items():
            channel_name = channel_info.get('name', 'Unknown')
            channel_username = channel_info.get('username', 'No username')
            message_text += f"• **{channel_name}**\n  {channel_username or channel_id}\n\n"
    
    try:
        bot.edit_message_text(message_text, call.message.chat.id, call.message.message_id,
                              reply_markup=create_mandatory_channels_menu(), parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error listing channels: {e}")

def check_subscription_status_callback(call):
    """Check subscription status"""
    user_id = call.from_user.id
    is_subscribed, not_joined = check_mandatory_subscription(user_id)
    
    if is_subscribed or user_id in admin_ids:
        bot.answer_callback_query(call.id, "✅ Verified!")   # toast banner (no OK popup)
        # Remove the locked gate card, then show the welcome for the REAL user
        # (call.message.from_user is the bot itself, which caused the wrong name/ID)
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception: pass
        try:
            import copy as _copy
            _m = _copy.copy(call.message)
            _m.from_user = call.from_user
            _logic_send_welcome(_m)
        except Exception as e:
            logger.error(f"Welcome after verify failed: {e}", exc_info=True)
            bot.send_message(call.message.chat.id, build_welcome_text(call.from_user),
                             reply_markup=create_main_menu_inline(call.from_user.id), parse_mode='Markdown')
    else:
        # Toast banner naming exactly which channels are still missing
        try:
            _lb = jb_labels()
            _miss = [f"{_lb[c][0]} {_lb[c][1]}" for c, _i in not_joined if c in _lb]
        except Exception: _miss = []
        _msg = "❌ Not verified yet"
        if _miss: _msg += "\nJoin: " + ", ".join(_miss[:4]) + ("…" if len(_miss) > 4 else "")
        _msg += "\nThen press ✅ Continue again."
        bot.answer_callback_query(call.id, _msg[:200], show_alert=True)   # pop-up error with OK button
        # Refresh the gate (progress bar updates as channels get joined)
        subscription_message, markup = create_subscription_check_message(not_joined, user_id)
        try:
            bot.edit_message_text(subscription_message, call.message.chat.id,
                                  call.message.message_id, reply_markup=markup, parse_mode='Markdown')
        except Exception as e:
            if 'not modified' not in str(e).lower():
                logger.error(f"Error updating subscription message: {e}")

# --- Upload Approval System (Approval ID) ---
PENDING_DIR = os.path.join(IROTECH_DIR, 'pending')
PENDING_DB = os.path.join(IROTECH_DIR, 'pending_approvals.json')
os.makedirs(PENDING_DIR, exist_ok=True)
pending_approvals = {}   # {approval_id: {...}}
_PENDING_LOCK = threading.Lock()

def _load_pending():
    try:
        if os.path.exists(PENDING_DB):
            with open(PENDING_DB, 'r', encoding='utf-8') as f:
                pending_approvals.update(json.load(f))
    except Exception as e:
        logger.error(f"Could not load pending approvals: {e}")

def _save_pending():
    try:
        with open(PENDING_DB, 'w', encoding='utf-8') as f:
            json.dump(pending_approvals, f)
    except Exception as e:
        logger.error(f"Could not save pending approvals: {e}")

_load_pending()

def _human_size(n):
    for unit in ('B', 'KB', 'MB'):
        if n < 1024: return f"{n:.0f} {unit}" if unit == 'B' else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"

def submit_for_approval(message, content, file_name, file_ext):
    """Store the upload in a pending area and ask the admins to approve it."""
    user = message.from_user
    user_id = user.id
    safe_name = os.path.basename(file_name)
    kind = 'Python' if file_ext == '.py' else 'JavaScript'
    with _PENDING_LOCK:
        aid = uuid.uuid4().hex[:8].upper()
        while aid in pending_approvals:
            aid = uuid.uuid4().hex[:8].upper()
        path = os.path.join(PENDING_DIR, f"{aid}_{safe_name}")
        with open(path, 'wb') as f: f.write(content)
        pending_approvals[aid] = {
            'user_id': user_id, 'file_name': safe_name, 'ext': file_ext, 'path': path,
            'size': len(content), 'name': user.first_name or '', 'username': user.username or '',
            'time': datetime.now().strftime('%Y-%m-%d %H:%M'),
        }
        _save_pending()

    _safe, _why = check_code_security(path, file_ext[1:])
    if not _safe:
        try: report_security_breach(user, safe_name, _why, kind)
        except Exception as e: logger.error(f"Breach report failed: {e}", exc_info=True)

    bot.reply_to(message, "\n".join([
        f"✅ <b>{kind.upper()} FILE RECEIVED</b>", UI_LINE,
        f"📁 <b>File</b> › <code>{_html.escape(safe_name)}</code>",
        f"📦 <b>Size</b> › {_human_size(len(content))}",
        "⏳ <b>Status</b> › Waiting for admin approval",
        f"📌 <b>Approval ID</b> › <code>{aid}</code>", UI_LINE,
        "🔔 <i>You'll be notified as soon as it's reviewed.</i>"]), parse_mode='HTML')

    uname = f"@{user.username}" if user.username else "no username"
    icon = '🐍' if file_ext == '.py' else '🟨'
    card = "\n".join([
        "📥 <b>NEW UPLOAD REQUEST</b>", UI_LINE,
        "<blockquote>"
        f"📁 <b>File</b> › <code>{_html.escape(safe_name)}</code>\n"
        f"📦 <b>Size</b> › {_human_size(len(content))}\n"
        f"{icon} <b>Type</b> › {kind}</blockquote>",
        f"👤 <b>User</b> › {_html.escape(user.first_name or '')} ({_html.escape(uname)})",
        f"🆔 <b>User ID</b> › <code>{user_id}</code>",
        f"🕒 <b>Time</b> › {pending_approvals[aid]['time']}",
        f"📌 <b>Approval ID</b> › <code>{aid}</code>", UI_LINE,
        "👇 <i>Choose an action below.</i>"])
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.row(ColorButton('✅ Approve', 'success', callback_data=f'apv_{aid}'),
               ColorButton('❌ Reject', 'danger', callback_data=f'rej_{aid}'))
    markup.row(ColorButton('👤 Open User', 'primary', url=(f"https://t.me/{user.username}" if user.username else f"tg://user?id={user_id}")))
    for admin_id in admin_ids:
        try: send_admin_card(admin_id, card, markup)
        except Exception as e: logger.error(f"Failed to send approval request to admin {admin_id}: {e}")

def _apv_result_card(ok, aid, uid, fname, by):
    return "\n".join([
        f"{'✅' if ok else '❌'} <b>UPLOAD {'APPROVED' if ok else 'REJECTED'}</b>", UI_LINE,
        f"📁 <b>File</b> › <code>{_html.escape(fname)}</code>",
        f"🆔 <b>User ID</b> › <code>{uid}</code>",
        f"📌 <b>Approval ID</b> › <code>{aid}</code>",
        f"👮 <b>By</b> › {_html.escape(by)}",
        f"🕒 <b>At</b> › {datetime.now():%Y-%m-%d %H:%M}"])

# ===================== 🚨 Security-review approval card (flagged ZIP / script) =====================
def _sec_flags(security_msg):
    r = clean_reason(security_msg)
    r = r.split(': ', 1)[1] if ': ' in r else r
    more = 0
    m = re.search(r'\(\+(\d+) more\)', r)
    if m: more = int(m.group(1)); r = r.replace(m.group(0), '')
    flags = [x.strip(' .') for x in r.split(',') if x.strip(' .')]
    return flags, more

def _sec_approval_card(user, file_name, kind, security_msg):
    flags, more = _sec_flags(security_msg)
    n = len(flags) + more
    sev = "🔴 High" if n >= 4 else "🟠 Medium" if n >= 2 else "🟡 Low"
    shown = flags[:5]
    lst = "\n".join(f"▫️ <code>{_html.escape(f[:60])}</code>" for f in shown) or "▫️ <i>Unspecified</i>"
    extra = n - len(shown)
    if extra > 0: lst += f"\n➕ <i>{extra} more</i>"
    uname = f"@{user.username}" if getattr(user, 'username', None) else "no username"
    return "\n".join([
        "🚨 <b>SECURITY REVIEW REQUIRED</b>", UI_LINE,
        "<blockquote>"
        f"📁 <b>File</b> › <code>{_html.escape(_short_fn(file_name, 40))}</code>\n"
        f"📦 <b>Type</b> › {kind}\n"
        f"🛡️ <b>Severity</b> › {sev}</blockquote>",
        f"👤 <b>User</b> › {_html.escape(user.first_name or '')} ({_html.escape(uname)})",
        f"🆔 <b>User ID</b> › <code>{user.id}</code>",
        f"🕒 <b>Time</b> › {datetime.now():%Y-%m-%d %H:%M}", UI_LINE,
        f"⚠️ <b>Flagged ({n})</b>", lst, UI_LINE,
        "👇 <i>Review the flags, then choose an action.</i>"])

def _sec_approval_markup(user, approve_cb, reject_cb):
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('✅ Approve', 'success', callback_data=approve_cb),
          ColorButton('❌ Reject', 'danger', callback_data=reject_cb))
    m.row(ColorButton('👤 Open User', 'primary',
                      url=(f"https://t.me/{user.username}" if getattr(user, 'username', None) else f"tg://user?id={user.id}")))
    return m

def _sec_result_card(ok, kind, uid, fname, by):
    return "\n".join([
        f"{'✅' if ok else '❌'} <b>{kind.upper()} {'APPROVED' if ok else 'REJECTED'}</b>", UI_LINE,
        f"📁 <b>File</b> › <code>{_html.escape(fname)}</code>",
        f"🆔 <b>User ID</b> › <code>{uid}</code>",
        f"👮 <b>By</b> › {_html.escape(by)}",
        f"🕒 <b>At</b> › {datetime.now():%Y-%m-%d %H:%M}"])

def _sec_user_notice(ok, kind, fname):
    if ok:
        return (f"✅ <b>{kind.upper()} APPROVED</b>\n{UI_LINE}\n📁 <code>{_html.escape(fname)}</code>\n\n"
                f"🚀 <i>{'Your file is starting now.' if kind == 'File' else 'Your archive has been processed.'}</i>")
    return (f"❌ <b>{kind.upper()} REJECTED</b>\n{UI_LINE}\n📁 <code>{_html.escape(fname)}</code>\n\n"
            "💬 <i>It was rejected for security reasons. Contact the owner if you think this is a mistake.</i>")

def _sec_by(call):
    return call.from_user.first_name or str(call.from_user.id)


def process_approval_by_id(call):
    action, aid = call.data.split('_', 1)
    with _PENDING_LOCK:
        req = pending_approvals.pop(aid, None)
        if req: _save_pending()
    if not req:
        bot.answer_callback_query(call.id, "⚠️ Already handled or expired.", show_alert=True)
        try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        except Exception: pass
        return
    uid, fname, src = req['user_id'], req['file_name'], req['path']
    by = call.from_user.first_name or str(call.from_user.id)

    if action == 'rej':
        try:
            if os.path.exists(src): os.remove(src)
        except OSError as e: logger.error(f"Error removing rejected file {src}: {e}")
        bot.answer_callback_query(call.id, "❌ Rejected")
        bot.edit_message_text(_apv_result_card(False, aid, uid, fname, by),
                              call.message.chat.id, call.message.message_id, parse_mode='HTML')
        try: bot.send_message(uid, f"❌ <b>FILE REJECTED</b>\n{UI_LINE}\n📁 <code>{_html.escape(fname)}</code>\n📌 <b>Approval ID</b> › <code>{aid}</code>\n\n💬 <i>Contact the owner if you think this is a mistake.</i>", parse_mode='HTML')
        except Exception as e: logger.error(f"Failed to notify user {uid}: {e}")
        return

    # approve
    if not os.path.exists(src):
        bot.answer_callback_query(call.id, "❌ Pending file is missing on disk.", show_alert=True); return
    user_folder = get_user_folder(uid)
    dest = os.path.join(user_folder, fname)
    try:
        shutil.move(src, dest)
        bot.answer_callback_query(call.id, "✅ Approved")
        bot.edit_message_text(_apv_result_card(True, aid, uid, fname, by),
                              call.message.chat.id, call.message.message_id, parse_mode='HTML')
        try: bot.send_message(uid, f"✅ <b>FILE APPROVED</b>\n{UI_LINE}\n📁 <code>{_html.escape(fname)}</code>\n📌 <b>Approval ID</b> › <code>{aid}</code>\n\n🚀 <i>Your file is starting now.</i>", parse_mode='HTML')
        except Exception as e: logger.error(f"Failed to notify user {uid}: {e}")
        if req['ext'] == '.js': handle_js_file(dest, uid, user_folder, fname, call.message)
        else: handle_py_file(dest, uid, user_folder, fname, call.message)
    except Exception as e:
        logger.error(f"Error approving upload {aid}: {e}", exc_info=True)
        bot.answer_callback_query(call.id, "❌ Error processing file.", show_alert=True)

# --- Security Approval Callbacks ---
def process_approve_file(call):
    """Process admin approval for file"""
    data_parts = call.data.split('_')
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True)
        return
        
    user_id = int(data_parts[2])
    file_name = '_'.join(data_parts[3:])
    
    user_folder = get_user_folder(user_id)
    file_path = os.path.join(user_folder, file_name)
    
    if not os.path.exists(file_path):
        bot.answer_callback_query(call.id, "❌ File not found.", show_alert=True)
        return
    
    file_ext = os.path.splitext(file_name)[1].lower()
    
    try:
        # Process the approved file
        if file_ext == '.js':
            handle_js_file(file_path, user_id, user_folder, file_name, call.message)
        elif file_ext == '.py':
            handle_py_file(file_path, user_id, user_folder, file_name, call.message)
        
        bot.answer_callback_query(call.id, "✅ File approved!")
        bot.edit_message_text(_sec_result_card(True, 'File', user_id, file_name, _sec_by(call)),
                              call.message.chat.id, call.message.message_id, parse_mode='HTML')
        
        # Notify user
        try:
            bot.send_message(user_id, _sec_user_notice(True, 'File', file_name), parse_mode='HTML')
        except Exception as e:
            logger.error(f"Failed to notify user {user_id}: {e}")
            
    except Exception as e:
        logger.error(f"Error processing approved file: {e}")
        bot.answer_callback_query(call.id, "❌ Error processing file.", show_alert=True)

def process_reject_file(call):
    """Process admin rejection for file"""
    data_parts = call.data.split('_')
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True)
        return
        
    user_id = int(data_parts[2])
    file_name = '_'.join(data_parts[3:])
    
    user_folder = get_user_folder(user_id)
    file_path = os.path.join(user_folder, file_name)
    
    # Delete the file
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            logger.error(f"Error deleting rejected file: {e}")
    
    bot.answer_callback_query(call.id, "❌ File rejected!")
    bot.edit_message_text(_sec_result_card(False, 'File', user_id, file_name, _sec_by(call)),
                          call.message.chat.id, call.message.message_id, parse_mode='HTML')
    
    # Notify user
    try:
        bot.send_message(user_id, _sec_user_notice(False, 'File', file_name), parse_mode='HTML')
    except Exception as e:
        logger.error(f"Failed to notify user {user_id}: {e}")

def process_approve_zip(call):
    """Process admin approval for ZIP file"""
    data_parts = call.data.split('_')
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True)
        return
        
    user_id = int(data_parts[2])
    file_name = '_'.join(data_parts[3:])
    
    # Check if we have stored file content
    if user_id in pending_zip_files and file_name in pending_zip_files[user_id]:
        file_content = pending_zip_files[user_id][file_name]
        user_folder = get_user_folder(user_id)
        temp_dir = None
        
        try:
            temp_dir = tempfile.mkdtemp(prefix=f"user_{user_id}_zip_approve_")
            zip_path = os.path.join(temp_dir, file_name)
            
            # Save the file content
            with open(zip_path, 'wb') as f:
                f.write(file_content)
            
            # Process the ZIP file
            process_zip_file(zip_path, user_id, user_folder, file_name, call.message, temp_dir)
            
            # Clean up pending files
            if user_id in pending_zip_files and file_name in pending_zip_files[user_id]:
                del pending_zip_files[user_id][file_name]
                if not pending_zip_files[user_id]:
                    del pending_zip_files[user_id]
            
            bot.answer_callback_query(call.id, "✅ Archive approved!")
            bot.edit_message_text(_sec_result_card(True, 'Archive', user_id, file_name, _sec_by(call)),
                                  call.message.chat.id, call.message.message_id, parse_mode='HTML')
            
            # Notify user
            try:
                bot.send_message(user_id, _sec_user_notice(True, 'Archive', file_name), parse_mode='HTML')
            except Exception as e:
                logger.error(f"Failed to notify user {user_id}: {e}")
                
        except Exception as e:
            logger.error(f"Error processing approved zip: {e}", exc_info=True)
            bot.answer_callback_query(call.id, "❌ Error processing archive.", show_alert=True)
        finally:
            if temp_dir and os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                except Exception as e:
                    logger.error(f"Error cleaning temp dir: {e}")
    else:
        bot.answer_callback_query(call.id, "❌ File content not found. Ask user to re-upload.", show_alert=True)

def process_reject_zip(call):
    """Process admin rejection for ZIP file"""
    data_parts = call.data.split('_')
    if len(data_parts) < 4:
        bot.answer_callback_query(call.id, "❌ Invalid data.", show_alert=True)
        return
        
    user_id = int(data_parts[2])
    file_name = '_'.join(data_parts[3:])
    
    # Clean up pending files
    if user_id in pending_zip_files and file_name in pending_zip_files[user_id]:
        del pending_zip_files[user_id][file_name]
        if not pending_zip_files[user_id]:
            del pending_zip_files[user_id]
    
    bot.answer_callback_query(call.id, "❌ Archive rejected!")
    bot.edit_message_text(_sec_result_card(False, 'Archive', user_id, file_name, _sec_by(call)),
                          call.message.chat.id, call.message.message_id, parse_mode='HTML')
    
    try:
        bot.send_message(user_id, _sec_user_notice(False, 'Archive', file_name), parse_mode='HTML')
    except Exception as e:
        logger.error(f"Failed to notify user {user_id}: {e}")

# --- 🚨 Security Breach Notification (Admin Panel) ---
_db("""CREATE TABLE IF NOT EXISTS security_breaches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER, username TEXT, first_name TEXT,
    file_name TEXT, kind TEXT, reason TEXT, created_at TEXT)""", commit=True)

def send_admin_card(chat_id, text, markup=None, parse_mode='HTML'):
    """Send a card to an admin. If Telegram rejects a tg://user?id= button (user has no @username /
    privacy settings), retry without it so Approve / Reject buttons are never lost."""
    try:
        return bot.send_message(chat_id, text, reply_markup=markup, parse_mode=parse_mode)
    except Exception as e:
        if markup is None: raise
        logger.warning(f"Admin card send failed ({e}); retrying without user-link buttons")
        safe = types.InlineKeyboardMarkup(row_width=2)
        for row in markup.keyboard:
            keep = [b for b in row if not (getattr(b, 'url', None) or '').startswith('tg://')]
            if keep: safe.row(*keep)
        return bot.send_message(chat_id, text, reply_markup=safe, parse_mode=parse_mode)

def clean_reason(text):
    """Turn raw regex patterns saved by older versions (e.g. \\bshutdown\\b) into readable labels."""
    t = str(text or '')
    for pat, label in sorted(DANGEROUS_PATTERNS, key=lambda x: -len(x[0])):
        t = t.replace(pat, label)
    return t

def _migrate_breach_reasons():
    """One-time cleanup of old breach rows that stored regex text."""
    try:
        rows = _db("SELECT id, reason FROM security_breaches", fetch='all') or []
        for bid, rs in rows:
            new = clean_reason(rs)
            if new != (rs or ''):
                _db("UPDATE security_breaches SET reason=? WHERE id=?", (new, bid), commit=True)
    except Exception as e:
        logger.error(f"Breach reason migration failed: {e}")
_migrate_breach_reasons()

def breach_count():
    r = _db("SELECT COUNT(*) FROM security_breaches", fetch='one')
    return r[0] if r else 0

def report_security_breach(user, file_name, reason, kind='file'):
    """Log a breach and push an alert card to every admin."""
    uid = user.id
    uname = user.username or ''
    fname = user.first_name or ''
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try:
        bid = _db("INSERT INTO security_breaches (user_id, username, first_name, file_name, kind, reason, created_at) "
                  "VALUES (?,?,?,?,?,?,?)", (uid, uname, fname, file_name, kind, reason, now), fetch='lastid', commit=True)
    except Exception as e:
        logger.error(f"Could not log breach: {e}"); bid = 0
    prior = _db("SELECT COUNT(*) FROM security_breaches WHERE user_id=?", (uid,), fetch='one')[0]
    card = "\n".join([
        "🚨 <b>SECURITY BREACH DETECTED</b>", UI_LINE,
        "<blockquote>"
        f"📁 <b>File</b> › <code>{_html.escape(file_name)}</code>\n"
        f"📦 <b>Type</b> › {_html.escape(kind)}\n"
        f"⚠️ <b>Reason</b> › {_html.escape(clean_reason(reason))[:600]}</blockquote>",
        f"👤 <b>User</b> › {_html.escape(fname)} ({_html.escape('@'+uname if uname else 'no username')})",
        f"🆔 <b>User ID</b> › <code>{uid}</code>",
        f"🔁 <b>Total breaches by user</b> › {prior}",
        f"🕒 <b>Time</b> › {now}", UI_LINE,
        "👇 <i>Review the upload, or take action on the user.</i>"])
    m = types.InlineKeyboardMarkup(row_width=2)
    m.row(ColorButton('🚫 Ban User', 'danger', callback_data=f'brc_ban_{uid}'),
          ColorButton('📋 Breach Log', 'primary', callback_data='brc_log_0'))
    m.row(ColorButton('👤 Open User', 'primary', url=(f"https://t.me/{uname}" if uname else f"tg://user?id={uid}")))
    for aid in admin_ids:
        try: send_admin_card(aid, card, m)
        except Exception as e: logger.error(f"Breach alert to admin {aid} failed: {e}")

def _short_fn(fn, n=34):
    fn = str(fn or '')
    return fn if len(fn) <= n else fn[:n - 1] + '…'

def breach_log_callback(call):
    page = int(call.data.split('_')[2]); per = 5
    total = breach_count()
    pages = max(1, (total + per - 1) // per)
    page = max(0, min(page, pages - 1))
    rows = _db("SELECT id,user_id,username,file_name,reason,created_at FROM security_breaches "
               "ORDER BY id DESC LIMIT ? OFFSET ?", (per, page * per), fetch='all') or []
    pend = [(aid, r) for aid, r in list(pending_approvals.items())]
    BR = "🟤"   # brown accent
    BAR = "🟫" * 10
    def _sev(n):  # severity by number of flagged patterns
        return ("🔴 High" if n >= 4 else "🟠 Medium" if n >= 2 else "🟡 Low")
    lines = [f"🚨 <b>SECURITY BREACH LOG</b>", BAR,
             "<blockquote>"
             f"🟫 <b>Total breaches</b> › <b>{total}</b>\n"
             f"⏳ <b>Pending uploads</b> › <b>{len(pend)}</b>\n"
             f"📄 <b>Page</b> › {page + 1} / {pages}</blockquote>"]
    if not rows:
        lines.append("\n✅ <i>No breaches recorded.</i>")
    for bid, uid, un, fn, rs, ts in rows:
        who = f"@{un}" if un else "no username"
        reason = clean_reason(rs)
        reason = reason.split(': ', 1)[1] if ': ' in reason else reason
        m_more = re.search(r'\(\+(\d+) more\)', reason)
        n_flags = reason.count(',') + 1 + (int(m_more.group(1)) if m_more else 0)
        flags = reason
        lines.append(
            f"\n{BR} <b>#{bid}</b>  ·  {_sev(n_flags)}  ·  🕒 <code>{_html.escape(str(ts)[5:16])}</code>\n"
            "<blockquote>"
            f"👤 {_html.escape(who)}  ·  <code>{uid}</code>\n"
            f"📁 <code>{_html.escape(_short_fn(fn))}</code>\n"
            f"⚠️ <i>{_html.escape(flags[:140])}</i></blockquote>")
    lines.append("\n" + BAR)
    text = "\n".join(lines)
    if len(text) > 3900: text = text[:3900] + "…"
    m = types.InlineKeyboardMarkup(row_width=2)
    # one ban button per distinct user on this page
    seen = []
    for _bid, uid, un, *_r in rows:
        if uid not in seen and uid not in admin_ids and uid not in banned_users: seen.append(uid)
    for i in range(0, len(seen), 2):
        m.row(*[ColorButton(f"🚫 Ban {u}", 'danger', callback_data=f'brc_ban_{u}') for u in seen[i:i + 2]])
    # pending uploads: Approve / Reject right here
    for aid, r in pend[:4]:
        m.row(ColorButton(f"📄 {_short_fn(r['file_name'], 28)}", 'primary', callback_data='noop'))
        m.row(ColorButton('✅ Approve', 'success', callback_data=f'apv_{aid}'),
              ColorButton('❌ Reject', 'danger', callback_data=f'rej_{aid}'))
    nav = []
    if page > 0: nav.append(ColorButton('⬅️ Prev', 'primary', callback_data=f'brc_log_{page - 1}'))
    nav.append(ColorButton(f'{page + 1}/{pages}', 'primary', callback_data='noop'))
    if page + 1 < pages: nav.append(ColorButton('Next ➡️', 'primary', callback_data=f'brc_log_{page + 1}'))
    m.row(*nav)
    m.row(ColorButton('🔄 Refresh', 'success', callback_data=f'brc_log_{page}'),
          ColorButton('🗑️ Clear Log', 'danger', callback_data='brc_clear'))
    m.row(ColorButton('🔙 Back to Admin', 'primary', callback_data='admin_panel'))
    bot.answer_callback_query(call.id)
    try: bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=m, parse_mode='HTML')
    except Exception as e:
        if 'not modified' not in str(e).lower(): logger.error(f"Breach log edit failed: {e}")

def breach_ban_callback(call):
    uid = int(call.data.split('_')[2])
    if uid in admin_ids:
        bot.answer_callback_query(call.id, "⚠️ Can't ban an admin.", show_alert=True); return
    ok = ban_user_db(uid, "Security breach (malicious upload)", call.from_user.id)
    bot.answer_callback_query(call.id, "🚫 User banned." if ok else "❌ Ban failed.", show_alert=True)
    if ok:
        try: bot.send_message(uid, "🚫 <b>You have been banned</b> for violating the security rules.", parse_mode='HTML')
        except Exception: pass

def breach_clear_callback(call):
    _db("DELETE FROM security_breaches", commit=True)
    bot.answer_callback_query(call.id, "🗑️ Breach log cleared.")
    call.data = 'brc_log_0'; breach_log_callback(call)
# --- End Security Breach Notification ---

# --- Auto-Run / Keep-Alive for hosted user bots -----------------------------------
# Hosted scripts used to die whenever this host restarted (atexit cleanup kills them)
# and nothing ever started them again. Now: every started script is saved in the DB
# (wanted=1). A manual Stop/Delete sets wanted=0. On startup and every 30s a watchdog
# restarts any wanted script that is not running (crash, host restart, etc).
_shutting_down = False
_autorun_lock = threading.Lock()
_restart_history = {}          # script_key -> [timestamps]
_AR_MAX_RESTARTS = 6           # give up if it crashes more than this many times...
_AR_WINDOW = 600               # ...within this many seconds (crash-loop protection)

def _ar_db(sql, params=(), fetch=None):
    with _autorun_lock:
        conn = sqlite3.connect(DATABASE_PATH, timeout=15)
        try:
            c = conn.cursor(); c.execute(sql, params)
            r = c.fetchall() if fetch == 'all' else None
            conn.commit(); return r
        finally: conn.close()

try:
    _ar_db("CREATE TABLE IF NOT EXISTS autorun (script_key TEXT PRIMARY KEY, owner_id INTEGER, "
           "file_name TEXT, file_type TEXT, wanted INTEGER DEFAULT 1)")
except Exception as _e: logger.error(f"autorun table error: {_e}")

def _autorun_mark(key, owner_id, file_name, file_type, wanted):
    if not key: return
    _ar_db("INSERT INTO autorun (script_key, owner_id, file_name, file_type, wanted) VALUES (?,?,?,?,?) "
           "ON CONFLICT(script_key) DO UPDATE SET wanted=excluded.wanted",
           (key, owner_id, file_name, file_type or 'py', wanted))

_orig_kill_process_tree = kill_process_tree
def kill_process_tree(process_info):
    # A kill that is not part of host shutdown = the user/admin stopped it on purpose.
    try:
        if not _shutting_down and process_info.get('script_key'):
            _autorun_mark(process_info['script_key'], process_info.get('script_owner_id'),
                          process_info.get('file_name'), process_info.get('type'), 0)
    except Exception: pass
    return _orig_kill_process_tree(process_info)

def _autorun_restore_one(key, owner_id, file_name, file_type, notify):
    if owner_id in banned_users: return
    if not any(f[0] == file_name for f in user_files.get(owner_id, [])): 
        _autorun_mark(key, owner_id, file_name, file_type, 0); return
    folder = get_user_folder(owner_id); path = os.path.join(folder, file_name)
    if not os.path.exists(path): _autorun_mark(key, owner_id, file_name, file_type, 0); return
    now = time.time()
    hist = [t for t in _restart_history.get(key, []) if now - t < _AR_WINDOW]
    if len(hist) >= _AR_MAX_RESTARTS:
        _autorun_mark(key, owner_id, file_name, file_type, 0); _restart_history.pop(key, None)
        try: bot.send_message(owner_id, f"⚠️ `{file_name}` keeps crashing, auto-restart stopped. Check logs and start it manually.", parse_mode='Markdown')
        except Exception: pass
        return
    hist.append(now); _restart_history[key] = hist
    try:
        msg = bot.send_message(owner_id, f"🔄 Auto-restarting `{file_name}`...", parse_mode='Markdown')
    except Exception as e:
        logger.warning(f"autorun: cannot message {owner_id} ({e}); starting without notice")
        class _C: id = owner_id
        class _M: chat = _C(); message_id = None
        msg = _M()
    target = run_js_script if file_type == 'js' else run_script
    target(path, owner_id, folder, file_name, msg)

def _autorun_watchdog():
    time.sleep(8)   # let the bot finish starting
    while True:
        try:
            if not _shutting_down:
                rows = _ar_db("SELECT script_key, owner_id, file_name, file_type FROM autorun WHERE wanted=1", fetch='all') or []
                for key, oid, fn, ft in rows:
                    if not is_bot_running(oid, fn):
                        logger.warning(f"Watchdog: {key} not running -> restarting")
                        try: _autorun_restore_one(key, oid, fn, ft, True)
                        except Exception as e: logger.error(f"Watchdog restart {key} failed: {e}", exc_info=True)
                        time.sleep(2)
        except Exception as e:
            logger.error(f"Watchdog loop error: {e}", exc_info=True)
        time.sleep(30)
# --- End Auto-Run ---

# --- Cleanup Function ---
def cleanup():
    global _shutting_down
    _shutting_down = True   # keep wanted=1 so scripts come back after restart
    logger.warning("Shutdown. Cleaning up processes...")
    script_keys_to_stop = list(bot_scripts.keys()) 
    if not script_keys_to_stop: logger.info("No scripts running. Exiting."); return
    logger.info(f"Stopping {len(script_keys_to_stop)} scripts...")
    for key in script_keys_to_stop:
        if key in bot_scripts: logger.info(f"Stopping: {key}"); kill_process_tree(bot_scripts[key])
        else: logger.info(f"Script {key} already removed.")
    logger.warning("Cleanup finished.")
atexit.register(cleanup)


# --- Anti-Wipe: auto-backup to Telegram + auto-restore after host wipes files ------
# Hosts with an ephemeral disk delete upload_bots/ and the DB on restart. Every
# AUTO_BACKUP_HOURS the bot sends a backup ZIP to the owner and pins it. On startup,
# if hosted files are missing, the newest pinned backup is restored automatically.
AUTO_BACKUP_HOURS = float(os.environ.get('AUTO_BACKUP_HOURS', '6'))
_PIN_MARK = '#autobackup'

def _hosted_files_missing():
    miss = 0
    for uid, files in list(user_files.items()):
        for fn, _ft in files:
            if not os.path.exists(os.path.join(UPLOAD_BOTS_DIR, str(uid), fn)): miss += 1
    return miss

def _auto_backup_once():
    tmp = None
    try:
        zpath, tmp, _ = _bk_make_zip(True)
        full = True
        if os.path.getsize(zpath) > BK_MAX_SEND:
            os.remove(zpath); zpath, tmp2, _ = _bk_make_zip(False)
            shutil.rmtree(tmp, ignore_errors=True); tmp = tmp2; full = False
        cap = f"{_PIN_MARK} {datetime.now().strftime('%Y-%m-%d %H:%M')} " + ("(db+files)" if full else "(db only)")
        with open(zpath, 'rb') as f:
            m = bot.send_document(OWNER_ID, f, caption=cap, visible_file_name=os.path.basename(zpath),
                                  disable_notification=True)
        try: bot.pin_chat_message(OWNER_ID, m.message_id, disable_notification=True)
        except Exception as e: logger.warning(f"auto-backup pin failed: {e}")
        logger.info(f"Auto-backup sent ({_bk_fmt_size(os.path.getsize(zpath))}).")
    except Exception as e:
        logger.error(f"Auto-backup failed: {e}", exc_info=True)
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)

def _auto_backup_loop():
    time.sleep(120)
    while True:
        try:
            if user_files: _auto_backup_once()
        except Exception as e: logger.error(f"auto-backup loop: {e}")
        time.sleep(max(0.25, AUTO_BACKUP_HOURS) * 3600)

def _auto_restore_if_wiped():
    """If hosted files (or the whole DB) vanished, restore from the pinned backup."""
    missing = _hosted_files_missing()
    db_empty = not user_files and not active_users
    if not missing and not db_empty: return
    logger.warning(f"Wipe detected (missing files: {missing}, db_empty: {db_empty}). Looking for pinned backup...")
    tmp = None
    try:
        pm = bot.get_chat(OWNER_ID).pinned_message
        doc = getattr(pm, 'document', None)
        if not doc or _PIN_MARK not in (pm.caption or ''):
            logger.warning("No pinned auto-backup found; nothing to restore."); return
        if doc.file_size and doc.file_size > 20 * 1024 * 1024:
            logger.warning("Pinned backup >20MB; Telegram bots cannot download it. Restore manually."); return
        tmp = tempfile.mkdtemp(prefix='autorestore_')
        raw = os.path.join(tmp, 'b.zip')
        with open(raw, 'wb') as f: f.write(bot.download_file(bot.get_file(doc.file_id).file_path))
        ex = os.path.join(tmp, 'x'); os.makedirs(ex)
        with zipfile.ZipFile(raw) as z:
            base = os.path.realpath(ex)
            for info in z.infolist():
                if not os.path.realpath(os.path.join(ex, info.filename)).startswith(base + os.sep) and info.filename.rstrip('/'):
                    raise ValueError("Unsafe path in ZIP")
            z.extractall(ex)
        restored = 0
        files_dir = os.path.join(ex, 'upload_bots')
        if os.path.isdir(files_dir):
            for root, _d, files in os.walk(files_dir):
                for f in files:
                    full = os.path.join(root, f)
                    dest = os.path.join(UPLOAD_BOTS_DIR, os.path.relpath(full, files_dir))
                    if os.path.exists(dest): continue      # never overwrite newer files
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.copy2(full, dest); restored += 1
        if db_empty:                                      # DB was wiped too -> restore it
            dbf = os.path.join(ex, os.path.basename(DATABASE_PATH))
            if os.path.exists(dbf) and _bk_valid_db(dbf):
                with DB_LOCK: shutil.copy2(dbf, DATABASE_PATH)
                init_db(); _bk_reload_memory()
        logger.warning(f"Auto-restore done: {restored} files restored.")
        try: bot.send_message(OWNER_ID, f"♻️ Host wiped the disk. Auto-restored {restored} file(s) from the last backup.")
        except Exception: pass
    except Exception as e:
        logger.error(f"Auto-restore failed: {e}", exc_info=True)
    finally:
        if tmp: shutil.rmtree(tmp, ignore_errors=True)
# --- End Anti-Wipe ---

# --- Main Execution ---
if __name__ == '__main__':
    logger.info("="*50 + "\n🤖 DEMON Hosting Bot Starting Up...\n" + f"🐍 Python: {sys.version.split()[0]}\n" +
                f"🔧 Base Dir: {BASE_DIR}\n📁 Upload Dir: {UPLOAD_BOTS_DIR}\n" +
                f"📊 Data Dir: {IROTECH_DIR}\n🔑 Owner ID: {OWNER_ID}\n🛡️ Admins: {len(admin_ids)}\n" +
                f"🚫 Banned Users: {len(banned_users)}\n📢 Mandatory Channels: {len(mandatory_channels)}\n" + "="*50)
    keep_alive()
    # Remove the bottom "Menu" button (Telegram's command-list button) for everyone
    def _clear_menu_button():
        scopes = [None, types.BotCommandScopeAllPrivateChats(),
                  types.BotCommandScopeAllGroupChats(), types.BotCommandScopeAllChatAdministrators()]
        langs = [None, 'en', 'bn', 'hi', 'ar', 'ur', 'id', 'ru', 'es', 'pt', 'tr', 'fa', 'fr', 'de']
        for sc in scopes:
            for lg in langs:
                try:
                    kw = {}
                    if sc is not None: kw['scope'] = sc
                    if lg is not None: kw['language_code'] = lg
                    bot.delete_my_commands(**kw)
                except Exception as e:
                    logger.debug(f"delete_my_commands failed ({sc}, {lg}): {e}")
        try: bot.set_chat_menu_button(menu_button=types.MenuButtonDefault())
        except Exception as e: logger.debug(f"set_chat_menu_button default failed: {e}")
        # Per-user (chat-scoped) commands + menu button
        for uid in list(active_users) + list(admin_ids):
            try:
                bot.delete_my_commands(scope=types.BotCommandScopeChat(uid))
                bot.set_chat_menu_button(chat_id=uid, menu_button=types.MenuButtonDefault())
            except Exception:
                pass
            time.sleep(0.05)
        logger.info("Bottom Menu button cleared for all users.")
    threading.Thread(target=_clear_menu_button, daemon=True).start()
    # --- Startup diagnostics: make failures visible instead of silent ---
    try:
        _me = bot.get_me()
        logger.info(f"✅ Token OK. Running as @{_me.username} (id {_me.id})")
    except Exception as _e:
        logger.critical(f"❌ TOKEN REJECTED / NO INTERNET: {_e}\n"
                        "   -> Token wrong or revoked? Get a fresh token from @BotFather and paste it into TOKEN at the top of this file.")
        raise SystemExit(1)
    try:
        bot.remove_webhook()   # a leftover webhook makes polling receive nothing
    except Exception as _e:
        logger.warning(f"remove_webhook failed: {_e}")
    _auto_restore_if_wiped()   # bring back files if the host wiped the disk
    threading.Thread(target=_auto_backup_loop, daemon=True).start()
    threading.Thread(target=_autorun_watchdog, daemon=True).start()
    threading.Thread(target=_xr_poller, daemon=True).start()
    logger.info("🔄 Auto-run watchdog started.")
    logger.info("🚀 Starting polling...")
    while True:
        try:
            bot.infinity_polling(logger_level=logging.INFO, timeout=60, long_polling_timeout=30)
        except requests.exceptions.ReadTimeout: 
            logger.warning("Polling ReadTimeout. Restarting in 5s...")
            time.sleep(5)
        except requests.exceptions.ConnectionError as ce: 
            logger.error(f"Polling ConnectionError: {ce}. Retrying in 15s...")
            time.sleep(15)
        except Exception as e:
            logger.critical(f"💥 Unrecoverable polling error: {e}", exc_info=True)
            logger.info("Restarting polling in 30s due to critical error...")
            time.sleep(30)
        finally: 
            logger.warning("Polling attempt finished. Will restart if in loop.")
            time.sleep(1)
