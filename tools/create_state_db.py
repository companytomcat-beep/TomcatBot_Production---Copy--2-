import sqlite3, os, yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, '..'))
# resolve DB path from config file if present, else default
cfg_path = os.path.join(PROJECT_ROOT, 'config', 'config.yaml')
state_db_cfg = None
try:
    if os.path.exists(cfg_path):
        with open(cfg_path, 'r', encoding='utf-8') as f:
            cfg_raw = yaml.safe_load(f) or {}
            state_db_cfg = cfg_raw.get('state_db')
except Exception:
    state_db_cfg = None

if state_db_cfg:
    if not os.path.isabs(state_db_cfg):
        DB_PATH = os.path.abspath(os.path.join(PROJECT_ROOT, state_db_cfg))
    else:
        DB_PATH = state_db_cfg
else:
    DB_PATH = os.path.join(PROJECT_ROOT, 'bot_state.db')

if os.path.exists(DB_PATH):
    print('Removing existing', DB_PATH)
    os.remove(DB_PATH)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.executescript('''
CREATE TABLE IF NOT EXISTS open_trades (
    ticket TEXT PRIMARY KEY,
    symbol TEXT,
    entry REAL,
    sl REAL,
    tp REAL,
    volume REAL,
    reason TEXT,
    status TEXT,
    metadata TEXT,
    partial_taken INTEGER DEFAULT 0,
    opened_at TEXT
);
''')
# insert a sample open trade
cur.execute('REPLACE INTO open_trades(ticket,symbol,entry,sl,tp,volume,reason,status,metadata,partial_taken,opened_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)', (
    '9999', 'EURUSD', 1.1000, 1.0950, 1.1100, 0.1, 'simulated', 'open', '{"sim":true}', 0, '2026-02-10T00:00:00+00:00'
))
conn.commit()
conn.close()
print('Created sample state DB at', DB_PATH)
