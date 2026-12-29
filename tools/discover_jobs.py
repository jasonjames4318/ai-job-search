"""Run from the root with python3 -m tools.discover_jobs."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.parse import urlsplit

from tools.discovery.sources import links, postings
from tools.discovery.filtering import evaluate, day
from tools.discovery.verification import canonical, employer, reconcile
from tools.discovery.web import Public
from tools.discovery.report import summary

CACHE = Path('.job-private/phase2')


def write(path, obj):
    tmp = path.with_suffix('.tmp')
    if tmp.is_symlink():
        raise ValueError('Unsafe temporary file')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n', encoding='utf8')
    tmp.replace(path)


def main(argv=None, *, cache_root=None, reports=None):
    cache_root = CACHE if cache_root is None else cache_root
    reports = Path("reports") if reports is None else reports
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',default='config/search/international.json')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--country',nargs='+')
    group.add_argument('--priority',nargs='+',type=int)
    group.add_argument('--due',action='store_true')
    group.add_argument('--all',action='store_true')
    parser.add_argument('--output',default='discovery')
    parser.add_argument('--as-of',type=datetime.fromisoformat)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--region')
    parser.add_argument('--sector')
    parser.add_argument('--days',type=int)
    args = parser.parse_args(argv)
    if not args.output.isidentifier() or (args.live and args.as_of):
        parser.error('Use a simple output name. --as-of is offline only.')
    OUT=reports/args.output
    if OUT.is_symlink() or OUT.parent.is_symlink():
        parser.error('Unsafe output directory')
    if not args.live and not (cache_root/'dis').is_dir():
        parser.error('Missing offline archive; no network fallback')
    cfg=json.loads(Path(args.config).read_text())
    if args.days is not None:
        if args.days < 1:
            parser.error('Window must be positive')
        cfg['days']=args.days
    OUT.mkdir(parents=True,exist_ok=True)
    if any(p.is_symlink() for p in OUT.iterdir()):
        parser.error('Unsafe output link')
    statefile=OUT/'search-state.json'
    state=json.loads(statefile.read_text()) if statefile.exists() else {'dates':{},'seen':[]}
    today=(args.as_of or datetime.now(timezone.utc)).date()
    countries={c:g for g in cfg['groups'] for c in g['countries']
               if (not args.priority or g['priority'] in args.priority)
               and (not args.country or c in args.country)
               and (not args.due or c not in state['dates'] or
                    (today-day(state['dates'][c])).days>=g['frequency_days'])}
    if not countries:
        print('No selected countries due')
        return
    cache={}
    if not args.live:
        for path in (cache_root/'detaildata').glob('*'):
            with path.open() as f:
                cache[f.readline().strip()]=path
    clients, candidates, rejected, coverage = {}, [], [], []
    authoritative = {}
    visited=set()
    for name,src in cfg['sources'].items():
        if not name.isidentifier():
            parser.error('Invalid source ID')
        scope=sorted(set(src['countries']) & countries.keys())
        if not scope:
            continue
        url=src['url']
        host=urlsplit(url).netloc
        web=clients.setdefault(host,Public(host))
        audit=dict(source=name,url=url,countries=scope,mode='live' if args.live else 'replay',
                   pages=0,records=0,errors=[],countries_found=[])
        coverage.append(audit)
        try:
            raw=web.get(url) if args.live else (cache_root/'dis'/name).read_text()
            targets=links(raw,url,cfg['link_pattern'],cfg.get('limit',30))
            audit['links']=len(targets)
        except Exception as e:
            audit['errors'].append(type(e).__name__ + (' '+str(e.code) if hasattr(e,'code') else ''))
            continue
        for u in [url]+targets:
            if u in visited:
                continue
            visited.add(u)
            try:
                if u==url:
                    page=raw
                elif args.live:
                    page=web.get(u)
                elif u in cache:
                    page=cache[u].read_text().split('\n',1)[1]
                else:
                    audit['errors'].append('uncached link')
                    continue
                audit['pages']+=1
                for j in postings(page,u):
                    audit['records']+=1
                    if j['country'] in scope and j['country'] not in audit['countries_found']:
                        audit['countries_found'].append(j['country'])
                    direct=employer(j,src)
                    row=evaluate(j,cfg,countries,today)
                    if direct and (isinstance(row,dict) or row in ('outside date window','closed')):
                        authoritative[canonical(u)]=dict(j,closed=row=='closed')
                    if isinstance(row,str):
                        rejected.append(dict(url=j['url'],reason=row))
                        continue
                    if args.region and not (args.region.lower() in (row['location'] or '').lower()
                        or args.region.lower()=='lombardy' and row['lombardy']):
                        continue
                    if args.sector and args.sector not in row['sectors']:
                        continue
                    row.update(source=name,kind=src['kind'],direct=direct)
                    candidates.append(row)
            except Exception as e:
                audit['errors'].append(type(e).__name__ + (' '+str(e.code) if hasattr(e,'code') else ''))
    found=reconcile(candidates,authoritative,rejected,today,cfg['days'])
    for row in found:
        row['previously_seen']=row['id'] in state['seen']
    rows=sorted(found,key=lambda r:(r['priority'],not r['lombardy'],r['country'],r['title']))
    for filename,data in [('jobs',rows),('excluded',rejected),('source-coverage',coverage)]:
        write(OUT/(filename+'.json'),data)
    with (OUT/'jobs.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.writer(f)
        writer.writerow(list(rows[0]) if rows else ['title','listing'])
        for row in rows:
            values=[json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else str(v if v is not None else '') for v in row.values()]
            writer.writerow(["'"+v if v.lstrip().startswith(('=','+','-','@')) else v for v in values])
    if args.live:
        for c in countries:
            if not (args.region or args.sector) and any(c in a['countries_found'] and not a['errors'] for a in coverage):
                state['dates'][c]=str(today)
        state['seen']=sorted(set(state['seen'])|{r['id'] for r in rows})
        write(statefile,state)
    (OUT/'report.md').write_text(summary(rows,coverage,countries,today,cfg,args.live),encoding='utf8')
    print(len(rows),'review leads',len(rejected),'screened out',len(coverage),'sources')


if __name__=='__main__':
    main()
