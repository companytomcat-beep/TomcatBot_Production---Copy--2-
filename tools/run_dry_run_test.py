import subprocess, sys, time, os, signal, sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, '..'))
PY = sys.executable
MAIN = os.path.join(PROJECT_ROOT, 'main.py')
LOG_PATH = os.path.join(PROJECT_ROOT, 'logs', 'bot_log.txt')
STATE_DB = os.path.join(PROJECT_ROOT, 'bot_state.db')

print('Launching dry-run main for 8s...')
# Windows specific flag for process group
CREATE_NEW_PROCESS_GROUP = 0x00000200
p = subprocess.Popen([PY, MAIN, '--dry-run'], cwd=PROJECT_ROOT, creationflags=CREATE_NEW_PROCESS_GROUP)
try:
    time.sleep(8)
    print('Sending CTRL_C to process', p.pid)
    try:
        os.kill(p.pid, signal.CTRL_C_EVENT)
    except Exception as e:
        print('Failed to send CTRL_C_EVENT:', e)
    # wait up to 10s for process to exit
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        print('Process did not exit in time, terminating...')
        p.terminate()
        p.wait(timeout=5)
finally:
    # inspect logs
    print('\n--- Last log lines ---')
    try:
        with open(LOG_PATH, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            for l in lines[-40:]:
                print(l.rstrip())
    except Exception as e:
        print('Failed reading log:', e)

    # inspect state DB
    print('\n--- State DB content (bot_state.db) ---')
    try:
        if os.path.exists(STATE_DB):
            conn = sqlite3.connect(STATE_DB)
            cur = conn.cursor()
            try:
                cur.execute('SELECT ticket,symbol,entry,sl,tp,volume,partial_taken,opened_at FROM open_trades')
                rows = cur.fetchall()
                for r in rows:
                    print(r)
            except Exception as e:
                print('DB query failed:', e)
            finally:
                conn.close()
        else:
            print('State DB not found at', STATE_DB)
    except Exception as e:
        print('Failed inspecting state DB:', e)

print('\nDry-run helper complete.')
