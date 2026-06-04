# War Window Pack

This profile freezes the shared evaluation windows for symbol-by-symbol review.

## Reference File
- `config/profiles/war_window_pack.yaml`

## UTC Anchor
- War shock anchor: `2026-02-28T00:00:00Z`
- All windows are interpreted in `UTC`.

## Windows
- `PRE_WAR_2M`: `2025-12-28` to `2026-02-27`
- `SHOCK_16D`: `2026-02-28` to `2026-03-15`

## Usage
```bash
python tools/render_baseline_commands.py --profile config/profiles/war_window_pack.yaml
```

## Rules
- Use the same profile for every symbol.
- Do not change dates per symbol.
- Keep the anchor date stable unless the project explicitly re-baselines.
