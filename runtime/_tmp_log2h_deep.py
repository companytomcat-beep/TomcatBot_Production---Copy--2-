import re, json
from datetime import datetime, timedelta
from collections import Counter, defaultdict

path = r"c:\Users\Administrator\Desktop\vs code projects\TomcatBot_Production - Copy (2)\logs\bot_log.txt"
cut = datetime.now().astimezone() - timedelta(hours=2)

re_ts = re.compile(r'^\[(?P<ts>[^\]]+)\]')
re_ready = re.compile(r'\[(?P<sym>[^\]]+)\]\s+\[SIGNAL READY\].*AI Score=(?P<score>[0-9]+(?:\.[0-9]+)?)', re.I)
re_thr = re.compile(r'\[SCORE\] Local threshold base=(\d+) effective=(\d+) regime=([A-Z]+)', re.I)
re_rej = re.compile(r'\[(?P<sym>[^\]]+)\]\s+\[SCORE\] Score\s+(\d+)\s*<\s*threshold\s*(\d+);\s*rejecting', re.I)
re_sel = re.compile(r'\[(?P<sym>[^\]]+)\]\s+\[SCORING_V2_SELECT\]\s+candidates=(\d+)\s+post_min=(\d+)\s+selected=(\d+)', re.I)
re_drop = re.compile(r'\[(?P<sym>[^\]]+)\]\s+\[SCORING_V2_SELECT\]\s+dropped=(\d+)\s+sample_reasons=(.*)$', re.I)

ai_scores=[]
ready_by_symbol=Counter()
rej_by_symbol=Counter()
rej_pairs=Counter()
sel_by_symbol=Counter()
cand_by_symbol=Counter()
post_by_symbol=Counter()
th_effective=Counter()
regime_cnt=Counter()
drop_reason=Counter()

with open(path,'r',encoding='utf-8',errors='ignore') as f:
    for ln in f:
        m=re_ts.match(ln)
        if not m: continue
        try:
            ts=datetime.strptime(m.group('ts').strip(), '%Y-%m-%d %H:%M:%S %z')
        except Exception:
            continue
        if ts < cut.astimezone(ts.tzinfo):
            continue

        m1=re_ready.search(ln)
        if m1:
            s=m1.group('sym').upper(); v=float(m1.group('score'))
            ai_scores.append(v); ready_by_symbol[s]+=1

        m2=re_thr.search(ln)
        if m2:
            th_effective[int(m2.group(2))]+=1
            regime_cnt[m2.group(3).upper()]+=1

        m3=re_rej.search(ln)
        if m3:
            s=m3.group('sym').upper(); sc=int(m3.group(2)); th=int(m3.group(3))
            rej_by_symbol[s]+=1
            rej_pairs[(sc,th)]+=1

        m4=re_sel.search(ln)
        if m4:
            s=m4.group('sym').upper(); cand=int(m4.group(2)); post=int(m4.group(3)); sel=int(m4.group(4))
            cand_by_symbol[s]+=cand
            post_by_symbol[s]+=post
            sel_by_symbol[s]+=sel

        m5=re_drop.search(ln)
        if m5:
            reasons=[x.strip() for x in m5.group(3).split(',') if x.strip()]
            for r in reasons:
                drop_reason[r]+=1

if ai_scores:
    ai_stats={'min':min(ai_scores),'avg':sum(ai_scores)/len(ai_scores),'max':max(ai_scores)}
else:
    ai_stats={'min':None,'avg':None,'max':None}

out={
    'ai_score_stats': ai_stats,
    'signal_ready_count': len(ai_scores),
    'signal_ready_top_symbols': ready_by_symbol.most_common(8),
    'score_reject_top_symbols': rej_by_symbol.most_common(8),
    'score_reject_top_pairs': [([k[0],k[1]],v) for k,v in rej_pairs.most_common(8)],
    'effective_threshold_counts': th_effective,
    'regime_counts': regime_cnt,
    'selection_top_symbols': {
        s:{'candidates':cand_by_symbol[s],'post_min':post_by_symbol[s],'selected':sel_by_symbol[s]} for s in list(dict(cand_by_symbol.most_common(10)).keys())
    },
    'drop_reasons': drop_reason.most_common(8),
}

def conv(x):
    if isinstance(x, Counter):
        return dict(x)
    return x

out={k:conv(v) for k,v in out.items()}
print(json.dumps(out,ensure_ascii=False,indent=2))
