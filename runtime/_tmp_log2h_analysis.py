import re, json
from datetime import datetime, timedelta
from collections import Counter

path = r"c:\Users\Administrator\Desktop\vs code projects\TomcatBot_Production - Copy (2)\logs\bot_log.txt"
cut = datetime.now().astimezone() - timedelta(hours=2)

re_ts = re.compile(r'^\[(?P<ts>[^\]]+)\]')
re_score_reject = re.compile(r'\[SCORE\] Score\s+([0-9]+)\s*<\s*threshold\s*([0-9]+);\s*rejecting', re.I)
re_signal_ready_ai = re.compile(r'\[SIGNAL READY\].*AI Score=([0-9]+(?:\.[0-9]+)?)', re.I)
re_signal_ready_tech = re.compile(r'\[SIGNAL READY\].*Technical Score=([0-9]+(?:\.[0-9]+)?)', re.I)
re_scoring_line = re.compile(r'\[SCORING_V2\].*quality=([0-9]+(?:\.[0-9]+)?)\s+confidence=([0-9]+(?:\.[0-9]+)?)\s+final_rank=([0-9]+(?:\.[0-9]+)?).*reasons=(.*)$', re.I)
re_select = re.compile(r'\[SCORING_V2_SELECT\]\s+candidates=([0-9]+)\s+post_min=([0-9]+)\s+selected=([0-9]+)', re.I)
re_dropped = re.compile(r'\[SCORING_V2_SELECT\]\s+dropped=([0-9]+)\s+sample_reasons=(.*)$', re.I)
re_exec = re.compile(r'\[EXEC\]\[(LIVE|DRY)\]', re.I)
re_detected = re.compile(r'\[SIGNAL DETECTED\]', re.I)

counts = Counter()
reject_reasons = Counter()
v2_reason_codes = Counter()
quality_vals = []
conf_vals = []
rank_vals = []
ai_scores = []
tech_scores = []
score_reject_pairs = []

with open(path, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        m = re_ts.match(line)
        if not m:
            continue
        raw_ts = m.group('ts').strip()
        try:
            ts = datetime.strptime(raw_ts, '%Y-%m-%d %H:%M:%S %z')
        except Exception:
            continue
        if ts < cut.astimezone(ts.tzinfo):
            continue

        counts['lines'] += 1
        if re_detected.search(line):
            counts['signal_detected'] += 1
        if '[SIGNAL READY]' in line:
            counts['signal_ready'] += 1
            m_ai = re_signal_ready_ai.search(line)
            if m_ai:
                ai_scores.append(float(m_ai.group(1)))
            m_t = re_signal_ready_tech.search(line)
            if m_t:
                tech_scores.append(float(m_t.group(1)))

        m_rej = re_score_reject.search(line)
        if m_rej:
            counts['score_reject'] += 1
            score_reject_pairs.append((int(m_rej.group(1)), int(m_rej.group(2))))

        m_exec = re_exec.search(line)
        if m_exec:
            counts['exec_total'] += 1
            counts[f"exec_{m_exec.group(1).upper()}"] += 1

        m_sc = re_scoring_line.search(line)
        if m_sc:
            counts['scoring_v2_lines'] += 1
            q = float(m_sc.group(1)); c = float(m_sc.group(2)); r = float(m_sc.group(3))
            quality_vals.append(q); conf_vals.append(c); rank_vals.append(r)
            reasons = [x.strip() for x in m_sc.group(4).split(',') if x.strip()]
            for rc in reasons:
                v2_reason_codes[rc] += 1

        m_sel = re_select.search(line)
        if m_sel:
            cand, post, sel = map(int, m_sel.groups())
            counts['select_rows'] += 1
            counts['selected_sum'] += sel
            counts['candidates_sum'] += cand
            counts['post_min_sum'] += post

        m_drop = re_dropped.search(line)
        if m_drop:
            counts['drop_rows'] += 1
            drop_n = int(m_drop.group(1))
            counts['dropped_sum'] += drop_n
            reasons = [x.strip() for x in m_drop.group(2).split(',') if x.strip()]
            for r in reasons:
                reject_reasons[r] += 1

out = {
    'window_hours': 2,
    'counts': dict(counts),
    'max_ai_score': max(ai_scores) if ai_scores else None,
    'max_technical_score': max(tech_scores) if tech_scores else None,
    'max_quality': max(quality_vals) if quality_vals else None,
    'max_confidence': max(conf_vals) if conf_vals else None,
    'max_final_rank': max(rank_vals) if rank_vals else None,
    'avg_quality': (sum(quality_vals)/len(quality_vals)) if quality_vals else None,
    'avg_confidence': (sum(conf_vals)/len(conf_vals)) if conf_vals else None,
    'avg_final_rank': (sum(rank_vals)/len(rank_vals)) if rank_vals else None,
    'score_reject_examples': score_reject_pairs[:30],
    'top_drop_reasons_from_select': reject_reasons.most_common(10),
    'top_v2_reason_codes': v2_reason_codes.most_common(12),
}
print(json.dumps(out, ensure_ascii=False, indent=2))
