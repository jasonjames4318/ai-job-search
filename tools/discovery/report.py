"""Summarize discovery evidence without claiming current availability."""


def plain(value):
    import html
    import re
    return re.sub(r'([\\[\]()!#*_~' + chr(96) + r'])',r'\\\1',html.escape(' '.join(str(value).split())))


def summary(rows, coverage, countries, today, cfg, live):
    picks = [r for r in rows if r['status']=='check fit']
    direct = sum(r['direct'] for r in rows)
    lines = ['# Power electronics discovery', '',
             f'{today} UTC · {cfg["days"]} calendar days · '+('live retrieval' if live else 'offline replay'),
             '', f'{len(rows)} screening leads, including {len(picks)} with early-career indicators. '
             f'Target: {cfg["target"]} verified vacancies. No automatic verification or applications.',
             f'{direct} records match configured employer origins and requisitions. '
             'Record provenance alone cannot establish open status or eligibility.',
             '', '## Early-career indicators', '',
             'These are published listing records. Confirm the original date, open status, requirements and authorization directly. Recruiters may represent unnamed employers.']
    for r in picks:
        lines.extend(['',f'### {r["country"]} · {r["location"]} · {r["title"]}',
                      f'{r["company"]} · {r["published"]} · [Listing]({r["listing"]})','',
                      'Experience excerpt — '+plain(r['experience'] or 'See title'),
                      '', 'Compensation excerpt — '+plain(r['compensation'] or 'Not identified'),
                      '', 'Language excerpt — '+plain(r['language'] or 'Not identified')])
    lines.extend(['','## Coverage','',
                  '| Country | Priority | Indexes read | Leads | Early-career indicators |',
                  '|---|---:|---:|---:|---:|'])
    for c,g in countries.items():
        n=sum(c in a['countries'] and a['pages']>0 for a in coverage)
        lines.append(f'|{c}|{g["priority"]}|{n}|{sum(r["country"]==c for r in rows)}|{sum(r["country"]==c for r in picks)}|')
    lines.extend(['','Indexes can serve several markets. A read does not guarantee country-specific results. '
                  'Missing pages, inaccessible sites, redirects, stale dates and unsupported formats limit coverage. '
                  'See source-coverage.json for errors. The review queue may include false positives and duplicate ads.',
                  '', '## Strong technical signals across all priorities','',
                  'At least three skill or three sector matches. Experience and eligibility still need review.', ''])
    lines.extend(f'- {r["country"]} · [{r["title"]}]({r["listing"]}) — {r["status"]}' for r in rows if r['highlight'])
    return '\n'.join(lines)+'\n'
