"""Extract stated thresholds, keeping preferences separate from requirements."""
import re

YEARS = re.compile(
    r'(?<![\d.,])(?P<lo>\d{1,2})\s*\+?\s*(?:(?:-|–|—|to|bis|a|à)\s*(?P<hi>\d{1,2})\s*)?'
    r'(?:years?|yrs?|jahre?n?|anni|ans|års?|jaar)\b',re.I)
CONTEXT = re.compile(r'experien|expérien|esperienza|erfahrung|erfarenhet|ervaring|at least|minimum|mindestens|minst|graduate with',re.I)


def classify(title, text, limit):
    options = []
    for m in YEARS.finditer(text):
        left = re.split(r'[.!?;\n]', text[:m.start()])[-1][-58:]
        right = re.split(r'[.!?;\n]', text[m.end():])[0][:50]
        if not CONTEXT.search(left+' '+right) and not re.search(r'with\s*$',left,re.I):
            continue
        if re.search(r'we have|company has|company with|wir haben|seit |founded|history|our team has',left,re.I):
            continue
        lo, hi = int(m['lo']), int(m['hi'] or m['lo'])
        if re.search(r'up to|maximal|fino a|jusqu’à',left,re.I):
            lo = 0
        if re.search(r'more than|über |oltre ',left[-15:],re.I):
            lo += 1
            hi = max(hi,lo)
        preferred = bool(re.search(r'preferred|ideally|idealerweise|preferibil|wünschenswert|nice to have',
                                   left[-30:]+' '+right[:28],re.I))
        options.append((not preferred,lo,hi,(left+m[0]+right).strip()))
    if options:
        required, lo, hi, quote = max(options)
        if not required:
            return 'preferred only',None,None,quote
        if lo > limit:
            status = 'experience above limit'
        elif hi > limit:
            status = 'borderline'
        else:
            status = 'check fit'
        if any(v[0] and v[2]<lo for v in options):
            return 'multiple thresholds',None,None,quote
        return status,lo,hi,quote
    if re.search(r'\b(junior|early career|recent graduate|berufseinsteiger|neolaureato)\b',title,re.I):
        return 'check fit',None,None,title
    return 'experience unclear',None,None,None
