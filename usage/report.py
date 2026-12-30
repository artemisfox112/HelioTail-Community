"""Private offline report. Read D1 aggregates and optional local release dates."""
from pathlib import Path
import argparse, datetime as dt, html, json, sys
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import usage_stats as u

def report(rows,github=None,ru=False):
    def tr(a,b):return b if ru else a
    series=defaultdict(lambda:defaultdict(int))
    marks=defaultdict(list)
    for row in rows:
        if 'results' in row:
            nested=row['results']
        else:nested=[row]
        for x in nested:
            k=x['metric']
            if k not in u.FLAGS+u.TOTALS or x['version']!=u.VERSION:raise ValueError('unknown metric/version')
            d=dt.date.fromisoformat(x['day'])
            if type(x['total'])!=int or x['total']<0:raise ValueError('invalid total')
            if k=='week':d-=dt.timedelta(days=d.weekday())
            if k=='month':d=d.replace(day=1)
            series[k][d]+=x['total']
    if github:
        read=lambda f:json.loads((github/f).read_text('utf-8-sig'))
        for label,date in read('history.json')['releases'].items():
            marks[dt.date.fromisoformat(date[:10])].append(label)
        for day,label in read('events.json'):
            marks[dt.date.fromisoformat(day)].append(label)
    title=tr('Voluntary activity','Добровольная статистика')
    note=tr('Participating profiles only. UTC calendar periods. Missing reports are unknown.','Только участвующие профили. Календарные периоды UTC. Пропуски не означают нулевую активность.')
    out=['<!doctype html><meta charset=utf-8><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\'">',
         '<style>body{font:16px/1.5 system-ui;color:#201946;background:#f4f3fc;max-width:900px;margin:auto;padding:3vw}details{background:white;border-radius:16px;margin:12px 0;padding:16px}summary{cursor:pointer;font-weight:700}div{display:grid;grid-template-columns:6em 1fr auto;align-items:center;gap:12px;margin:7px 0}i{height:16px;background:linear-gradient(90deg,#624be6,#38bdb1);border-radius:8px}small{color:#5845ac;overflow-wrap:anywhere}</style>',
         f'<title>HelioTail · {title}</title><h1>{title}</h1><p>{u.VERSION} · {note}</p>']
    names=tr('First activity|Daily|Weekly|Monthly|Returned on day 7|Returned on day 30|Teams|Connect|Codex|Gemini|Claude Code|Claude Desktop|Successful commands|Internal errors',
             'Первая активность|За день|За неделю|За месяц|Возврат на 7-й день|Возврат на 30-й день|Команды агентов|Connect|Codex|Gemini|Claude Code|Claude Desktop|Успешные команды|Внутренние ошибки')
    for key,label in zip(u.FLAGS+u.TOTALS,names.split('|'),strict=True):
        points=series[key]
        if not points:continue
        dates=set(points)
        if key=='day':dates.update(d for d in marks if min(points)<=d<=max(points))
        out.append('<details'+(' open' if key=='day' else '')+'><summary>'+label+'</summary>')
        peak=max(1,max(points.values()))
        for d in sorted(dates):
            count=points.get(d,'—')
            out.append(f'<div>{d}<i style="width:{100*points.get(d,0)/peak:.2f}%"></i><strong>{count}</strong></div>')
            if key=='day' and d in marks:out.append('<small>'+html.escape(' · '.join(marks[d]))+'</small>')
        out.append('</details>')
    if not any(series.values()):out.append(tr('No data','Нет данных'))
    return '\n'.join(out)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--github',type=Path)
    p.add_argument('--ru',action='store_true')
    a=p.parse_args()
    with a.output.open('x',encoding='utf8') as f:f.write(report(json.loads(a.source.read_text('utf-8-sig')),a.github,a.ru))
