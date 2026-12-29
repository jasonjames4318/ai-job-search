"""Public index adapters. Never let a posting select a new origin."""
import html
import re
import json
from urllib.parse import urlsplit, unquote, urljoin


def links(raw, url, pattern, limit=30):
    host = urlsplit(url).netloc
    urls = re.findall(r'<(?:loc|link)>([^<>]+)</',raw,re.I)
    urls += re.findall(r'<a\b[^>]*?href=["\']([^"\']+)',raw,re.I)
    out = {}
    for value in urls:
        u = urljoin(url,html.unescape(value.strip())).split('#')[0]
        p = urlsplit(u)
        if p.netloc != host or p.scheme != 'https' or p.query or p.path == '/':
            continue
        slug = unquote(p.path)
        if re.search(r'/(?:news|products?|search|blog|professioni|applications|resources|events|press|media|documentation|apply)/|senior|manager|director|internship|apprentice|thesis|praktik|technician',slug,re.I):
            continue
        m = re.search(pattern,slug,re.I)
        if m:
            out[u] = 0 if re.search('power.elec|leistungselek|converter|inverter|puissance|potenza|kraftelektr|gate.driver',slug,re.I) else 1
    return sorted(out,key=out.get)[:limit]


def jobs_ld(raw):
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',raw,re.I|re.S):
        try:
            obj=json.loads(block)
        except ValueError:
            continue
        for row in obj if isinstance(obj,list) else [obj]:
            if isinstance(row,dict):
                for job in row.get('@graph',[]) or [row]:
                    if isinstance(job,dict) and 'JobPosting' in str(job.get('@type')):
                        yield job


def postings(raw, url):
    """Emit the same short record for JobTech, JSON-LD and SAP microdata."""
    if urlsplit(url).hostname == 'jobsearch.api.jobtechdev.se':
        for j in json.loads(raw)['hits']:
            yield dict(req=str(j["id"]), title=j['headline'], description=j['description']['text'],
                       company=j['employer']['name'], location=j['workplace_address'].get('municipality'),
                       country='SE', posted=j['publication_date'], expires=j.get('application_deadline'),
                       url=j['webpage_url'], apply=(j.get('application_details') or {}).get('url'))
        return
    for j in jobs_ld(raw):
        places = j.get('jobLocation') or []
        by_country = {}
        for place in places if isinstance(places,list) else [places]:
            a = place.get('address',{})
            country = a.get('addressCountry')
            if isinstance(country,dict):
                country = country.get('name')
            loc = a.get('addressLocality') or a.get('addressRegion')
            if isinstance(loc,str):
                by_country.setdefault(country,[]).append(loc)
        for country, cities in by_country.items():
            salary = j.get('baseSalary') or {}
            amount = salary.get('value') if isinstance(salary,dict) else None
            if country in ('Austria','Österreich'):
                country='AT'
            ident = j.get('identifier')
            req = str(ident.get('value') or '') if isinstance(ident,dict) else ''
            apps = set(re.findall(r'href="(https://[a-z0-9.-]+\.myworkdayjobs\.com/[A-Za-z0-9_/%.-]+/apply)"',raw))
            yield dict(req=req, apply=next(iter(apps)) if len(apps)==1 else None, title=j['title'], company=j['hiringOrganization']['name'],
                       description=j['description'], country=country, location=', '.join(cities),
                       posted=j.get('datePosted'), expires=j.get('validThrough'), url=url,
                       salary=salary if amount and (not isinstance(amount,dict) or
                       any(amount.get(k) for k in ('value','minValue','maxValue'))) else None)
    if 'itemprop="streetAddress"' in raw and 'itemprop="description"' in raw:
        addr = raw.split('itemprop="streetAddress" content="')[1].split('"')[0].split(', ')
        title, company = raw.split('<title>')[1].split('</title>')[0].split(' | ',1)
        date = re.search('itemprop="datePosted" content="([^"]+)',raw)
        yield dict(req=url.rstrip("/").split("/")[-1] if "/job/" in url else None, title=re.split(' Job Details| Stellendetails',title)[0],
                   company=company, location=addr[0], country=addr[1], url=url,
                   posted=date[1] if date else None,
                   description=raw.split('itemprop="description"')[-1].split('</span>\n')[0])
