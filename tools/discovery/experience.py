"""Extract stated thresholds, keeping preferences separate from requirements."""
import re

YEARS = re.compile(
    r'(?<![\d.,])(?P<lo>\d{1,2})\s*\+?\s*(?:(?:-|–|—|to|bis|a|à)\s*(?P<hi>\d{1,2})\s*)?'
    r'(?:years?|yrs?|jahre?n?|anni|ans|års?|jaar)\b',re.I)

# A complete vacancy requirement clause can stand alone. Never borrow a
# qualifier from the tail of an arbitrary subject ("the project requires").
SUBJECT = r"(?:(?:professional|work|relevant) )?(?:experience|expérience|esperienza|berufserfahrung|erfahrung|erfarenhet|ervaring)"
PREFIX = re.compile(
    rf"(?:{SUBJECT} *:? *)?"
    r"(?:(?:the role |this position )?requires?|required|with|graduate with|"
    r"candidates? must have|you must have|we require|does not require|not required|"
    r"preferred|ideally|preferibilmente|may require|might require)? *"
    r"(?:at least|minimum(?: of)?|more than|exactly|maximum(?: of)?|up to|at most|"
    r"mindestens|minst|über|maximal|oltre|fino a|almeno|au moins|jusqu[’']à)?")
SUFFIX = re.compile(
    rf"(?:(?:of |di |d[’']|[’'] *)?{SUBJECT})? *"
    r"(?:(?:is |are )?(?:required|mandatory|preferred|not required|not necessary|"
    r"nice to have|wünschenswert|erforderlich|preferibili|richiesti|minimum|maximum))?")
CONDITIONAL = re.compile(r"\b(?:if|unless|depending|conditional|subject to|may require|might require|provided that)\b",re.I)
MAXIMUM = re.compile(r"\b(?:up to|at most|maximum|maximal|fino a|jusqu[’']à)\b",re.I)
NEGATED = re.compile(r"\bnot (?:require|required|necessary)\b",re.I)
PREFERENCE = re.compile(r"\b(?:preferred|ideally|preferibilmente|preferibili|wünschenswert|nice to have)\b",re.I)


# Boundary markers only. Never convert these to years or use them as
# evidence of a candidate threshold. Keep detached qualifiers attached.
DURATION = re.compile(YEARS.pattern +
    r"|\b(?:\d+|[a-z]+)[ -]+(?:years?|months?|weeks?|days?)\b",re.I)
BOUNDARY = re.compile(r'[,;]\s*(?:(?:and|but|while)\s+)?|\b(?:and|but|while|und|et|e|ma)\s+',re.I)


def duration_clauses(sentence):
    start = end = 0
    for match in DURATION.finditer(sentence):
        if end:
            boundary = BOUNDARY.search(sentence,end,match.start())
            if boundary:
                yield sentence[start:boundary.start()].strip()
                start = boundary.end()
        end = match.end()
    if end:
        yield sentence[start:].strip()


def classify(title, text, limit):
    options = []
    uncertain = []
    review = []
    # Filtering supplies the title followed by the body. The title is not
    # the grammatical subject of the first duration.
    body = text.removeprefix(title+" ")
    # Some flattened postings omit punctuation before the next duty.
    body = re.sub(r'(?:(?<=years)|(?<=experience)) +(?=(?:Design|Develop|Build|Test|Implement|Maintain) [a-z])',
                  '. ',body)
    for sentence in re.split(r'[.!?\n]',body):
        # Shorthand is valid in a standalone job requirement or under a
        # supported experience subject. A new duration alone cannot reset it.
        shorthand = True
        for quote in duration_clauses(sentence):
            m = YEARS.search(quote)
            if not m:
                if re.search(SUBJECT,quote,re.I):
                    uncertain.append(('experience unclear',quote))
                else:
                    review.append(quote)
                shorthand = False
                continue
            left = quote[:m.start()].strip().casefold()
            right = quote[m.end():].strip().casefold()
            explicit = bool(re.search(SUBJECT,quote,re.I) or
                            re.search(r'\b(?:the role requires|this position requires|candidates? must have|you must have|we require)\b',left))
            if not explicit and not shorthand:
                review.append(quote)
                continue
            # A mention of "experience" in an employer history, for
            # example, does not make the employer a candidate.
            prefix_ok = PREFIX.fullmatch(left)
            conditional_role = CONDITIONAL.search(left) and re.search(
                r"\b(?:role requires|position requires|must have|we require)\b",left)
            # Validate the subject of the first duration before interpreting
            # any alternatives or conditions on that clause.
            head = re.split(r"\b(?:or|if|unless|depending|conditional|subject to|provided that)\b",
                            right, maxsplit=1)[0].strip(" ,")
            linked = SUFFIX.fullmatch(head) and ((prefix_ok and (left or explicit)) or conditional_role)
            if linked and CONDITIONAL.search(quote):
                uncertain.append(('conditional',quote))
                shorthand = False
                continue
            if linked and re.search(r'\bor\b',quote,re.I):
                uncertain.append(('multiple thresholds',quote))
                shorthand = False
                continue
            if not (left or right) or not prefix_ok or not SUFFIX.fullmatch(right):
                review.append(quote)
                shorthand = False
                continue
            shorthand = True
            lo, hi = int(m['lo']), int(m['hi'] or m['lo'])
            if NEGATED.search(quote):
                uncertain.append(('negated',quote))
                continue
            preferred = bool(PREFERENCE.search(quote))
            if (hi < lo or (preferred and re.search(r'\b(?:requires?|required|mandatory|must)\b',quote,re.I))
                    or (MAXIMUM.search(quote) and (m['hi'] or '+' in m[0] or re.search(r'minimum|at least|exactly',left)))):
                uncertain.append(('experience unclear',quote))
                continue
            if MAXIMUM.search(quote):
                lo = 0
            if re.search(r'more than|über|oltre',left):
                lo += 1
                hi = max(hi,lo)
            options.append((not preferred,lo,hi,quote))
    required = [o for o in options if o[0]]
    if uncertain:
        status,quote = uncertain[0]
        if required or len({s for s,_ in uncertain}) > 1:
            status = 'multiple thresholds'
        return status,None,None,quote
    if required:
        _,lo,hi,quote = max(required)
        if any(o[2] < lo for o in required):
            return 'multiple thresholds',None,None,quote
        status = 'experience above limit' if lo > limit else 'borderline' if hi > limit else 'check fit'
        return status,lo,hi,quote
    if options:
        return 'preferred only',None,None,max(options)[3]
    # A title alone remains an entry-level signal only when the posting
    # supplies no duration evidence. Never resolve a disputed threshold by title.
    if review:
        return 'experience unclear',None,None,review[0]
    if re.search(r'\b(junior|early career|recent graduate|berufseinsteiger|neolaureato)\b',title,re.I):
        return 'check fit',None,None,title
    return 'experience unclear',None,None,None


def interpretation(status, quote, lo, hi):
    """Describe the selected threshold without turning a preference into a minimum."""
    if status in ('conditional','negated'):
        return status
    if status == 'preferred only':
        return 'preferred'
    if status in ('multiple thresholds','experience unclear'):
        return 'ambiguous'
    if lo is None:
        return 'unknown'
    if MAXIMUM.search(quote):
        return 'maximum'
    if hi != lo:
        return 'range'
    if re.search(r'\bexactly\b',quote,re.I):
        return 'exact'
    if re.search(r'\b(?:minimum|at least|requires?|required|more than|mindestens|almeno|minst|au moins|must|mandatory)\b|\d\s*\+',quote,re.I):
        return 'minimum'
    return 'stated'
