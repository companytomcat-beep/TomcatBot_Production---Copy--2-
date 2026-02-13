import os, sys, shutil, yaml

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ENV_PATH = os.path.join(PROJECT_ROOT, '.env')
CFG_PATH = os.path.join(PROJECT_ROOT, 'config', 'config.yaml')

if not os.path.exists(ENV_PATH):
    print('.env not found; nothing to merge')
    sys.exit(0)

# naive .env parser
env = {}
with open(ENV_PATH, 'r', encoding='utf-8') as f:
    for ln in f:
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        if '=' in ln:
            k, v = ln.split('=', 1)
            env[k.strip()] = v.strip().strip('\"').strip("\'")

if not env:
    print('.env empty; nothing to merge')
    sys.exit(0)

# load existing config
if os.path.exists(CFG_PATH):
    with open(CFG_PATH, 'r', encoding='utf-8') as f:
        cfg = yaml.safe_load(f) or {}
else:
    cfg = {}

# inject under 'secrets' key to avoid colliding with structured keys
secrets = cfg.get('secrets', {}) or {}
for k, v in env.items():
    # only add if not present
    if k not in secrets:
        secrets[k] = v

cfg['secrets'] = secrets

with open(CFG_PATH, 'w', encoding='utf-8') as f:
    yaml.safe_dump(cfg, f, sort_keys=False)

print('Merged .env into', CFG_PATH)
print('Back up .env to .env.bak')
shutil.copy2(ENV_PATH, ENV_PATH + '.bak')

# optional removal: keep for now but provide deletion on confirmation
print('\nNOTE: .env has been backed up to .env.bak. If you want to delete the original .env run:')
print('    python tools/merge_env_to_config.py --delete')

if len(sys.argv) > 1 and sys.argv[1] == '--delete':
    os.remove(ENV_PATH)
    print('.env deleted')
