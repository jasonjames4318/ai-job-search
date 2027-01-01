import hashlib
from urllib.parse import urlsplit
from .experience import classify, interpretation
import re
from datetime import datetime
from html import unescape

from tools.job_key import make_key
from tools.posting_guard import guard, verdict


def day(value):
    if isinstance(value,str):
        for fmt in ('%Y-%m-%d','%Y%m%d','%a %b %d %H:%M:%S UTC %Y'):
            try:
                return datetime.strptime(value.split('T')[0] if fmt.startswith('%Y') else value,fmt).date()
            except ValueError:
                continue


def evidence(text, pattern):
    m = re.search(pattern,text,re.I)
    if m:
        return text[max(0,m.start()-37):m.end()+57].strip()


def safe_url(url):
    if not isinstance(url,str) or re.search(r'[\s<>\\()\[\]\x00-\x1f]',url):
        return False
    p=urlsplit(url)
    return p.scheme=='https' and bool(re.fullmatch(r'[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',p.netloc))


def evaluate(j, cfg, countries, today):
    country = j['country']
    if country not in countries:
        return 'outside scope'
    date = day(j.get('posted'))
    expiry = day(j.get('expires'))
    if expiry and expiry < today:
        return 'closed'
    if date and not 0 <= (today-date).days < cfg['days']:
        return 'outside date window'
    title = unescape(j['title']).strip()
    if re.search(r'\b(senior|lead|principal|staff|intern|manager|sales|thesis|internship|studentische|professor|director|architect|projektleiter|postdoc)\b',title,re.I):
        return 'role level'
    metadata = ' '.join((title,j['company'],j.get('location') or ''))
    if not verdict(guard(metadata,'text')[1]).startswith('posting_guard: clean'):
        return 'metadata integrity'
    body, flags = guard(unescape(j['description']), 'auto')
    if not verdict(flags).startswith('posting_guard: clean') or len(body)<150:
        return 'integrity or insufficient text'
    text = ' '.join((title+' '+body).split())
    if not any(t.lower() in text.lower() for t in cfg['titles']) and not re.search(cfg['domain'],text,re.I):
        return 'technical scope'
    if re.search('no longer accepting|position has been filled|job has expired',text,re.I):
        return 'closed'
    if not re.search(cfg['role_pattern'],title,re.I):
        return 'role outside engineering scope'
    if re.search(r'abschlussarbeit|qualitätsleiter|postdoktor|projektleiter|industrialization|service.und|software engineer',title,re.I):
        return 'other discipline'
    status,lo,hi,quote = classify(title,text,cfg['max_years'])
    if status=='experience above limit':
        return status
    if not date:
        status = 'undated'
    if not safe_url(j['url']):
        return 'invalid URL'
    skills = [s for s in cfg['skills'] if re.search(r'(?<!\w)'+re.escape(s)+r's?\b',text,re.I)]
    sectors = [s for s,p in cfg['sectors'].items() if re.search(p,text,re.I)]
    row = dict(country=country, req=j.get('req') or None, min_years=lo, range_end=hi,
               experience_kind=interpretation(status,quote,lo,hi),
               fingerprint=hashlib.sha256(' '.join(body.casefold().split()).encode()).hexdigest(),
               company=j['company'], title=title, location=j['location'],
               published=str(date) if date else None, deadline=str(expiry) if expiry else None,
               listing=j['url'], application=j.get('apply') if safe_url(j.get('apply')) else None,
               skills=skills, sectors=sectors, salary=j.get('salary'), status=status,
               priority=countries[country]['priority'],
               lombardy=bool(country=='IT' and re.search(cfg['preferred'],j['location'] or '',re.I)),
               highlight=len(skills)>=3 or len(sectors)>=3)
    for name,p in cfg['evidence'].items():
        row[name]=evidence(text,p)
    if quote:
        row['experience']=quote
    if re.search('ausgezeichnete deutsch',text,re.I):
        row['language']=evidence(text,'ausgezeichnete deutsch')
    return row


def identity(row):
    company = re.sub(r'\b(limited|ltd|gmbh|ag)\b','',row['company'].lower()).strip()
    if company in ('hitachi global','hitachi energy sweden ab'):
        company='hitachi energy'
    city=(row['location'] or '').split(',')[0].lower()
    return make_key(company,row['title'])+'_'+row['country']+'_'+re.sub(r'\W','',city)
