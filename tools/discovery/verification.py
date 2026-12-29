"""Reconcile evidence locally. No network calls, including application links."""
import hashlib
from html import unescape
import re
from urllib.parse import urlsplit, parse_qsl, urlencode

from .filtering import day, identity


def canonical(url):
    p = urlsplit(url)
    query = sorted((k,v) for k,v in parse_qsl(p.query, keep_blank_values=True)
                   if not k.lower().startswith('utm_') and k.lower() not in ('gclid','fbclid'))
    return p.netloc.lower()+p.path.rstrip('/')+'?'+urlencode(query)


def employer(j, src):
    """Require both an approved host and a matching hiring organization."""
    host = urlsplit(j['url']).hostname
    expected = src.get('employer_names', [])
    return (src['kind']=='employer' and host == urlsplit(src['url']).hostname
            and j['company'].casefold() in {v.casefold() for v in expected}
            and bool(j.get('req')))


def job_page(url):
    path, query = canonical(url).split('?', 1)
    return path.removesuffix('/apply')+'?'+query


def reconcile(items, authoritative, rejected, today, days):
    result = {}
    groups = {}
    applications = {}
    for row in sorted(items, key=lambda x: not x['direct']):
        url = canonical(row['listing'])
        ref = authoritative.get(job_page(row['application'])) if row['application'] else None
        row['verification'] = 'employer record' if row['direct'] else 'unconfirmed'
        row['employer_url'] = row['listing'] if row['direct'] else None
        if ref and ref['country']==row['country'] and unescape(ref['title']).strip().casefold()==row['title'].casefold():
            posted = day(ref.get('posted'))
            expiry = day(ref.get('expires'))
            if ref.get('closed') or (posted and not 0 <= (today-posted).days < days) or (expiry and expiry < today):
                rejected.append(dict(url=row['listing'],reason='employer date or deadline outside window',
                                     employer_url=ref['url'],employer_date=str(posted)))
                continue
            row.update(verification='linked employer record',employer_url=ref['url'])
            url = canonical(ref['url'])
            row['req'] = ref['req']
            if posted:
                row['published']=str(posted)
        req = row['req']
        host = urlsplit(row['employer_url'] or row['listing']).hostname
        key = (host+'#'+req if req else url)+'|'+row['country']
        bucket = identity(row)
        group = groups.setdefault(bucket, [])
        duplicate = next((other for other in group if
                          other['fingerprint']==row['fingerprint'] and
                          not (other['req'] and req and other['req']!=req and
                               urlsplit(other['listing']).hostname==host)),None)
        app = (job_page(row['application']),row['country']) if row['application'] else None
        if app and '.myworkdayjobs.com/' in app[0] and '/job/' in app[0]:
            duplicate = applications.get(app) or duplicate
        if key in result or duplicate:
            kept = result.get(key) or duplicate
            rejected.append(dict(url=row['listing'],reason='duplicate',kept=kept['listing']))
            continue
        row['id']=hashlib.sha256(key.encode()).hexdigest()[:24]
        row['possible_duplicate']=False
        for other in group:
            if not (req and other['req'] and urlsplit(other['listing']).hostname==host):
                row['possible_duplicate']=other['possible_duplicate']=True
        if app:
            applications[app]=row
        group.append(row)
        result[key]=row
    for row in result.values():
        del row['fingerprint']
    return list(result.values())
