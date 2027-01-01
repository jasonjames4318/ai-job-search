"""Offline synthetic matching. No executable expressions in settings or source data."""
import re
import unicodedata
from apps.transfer.contracts import MODE, require

PARTS = {"skills", "experience", "role", "industry", "development", "compensation"}
FIELDS = {"titles", "keywords", "skills", "industries", "responsibilities", "qualifications", "exclusions"}
QUALIFIERS = {"mandatory", "preferred", "negative", "optional", "prohibited", "ambiguous", "absence"}
TERMS = QUALIFIERS | {"join", "links", "contrast", "years", "growth", "exclusions"}


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def labels(items, empty=False):
    require(type(items) is list and (empty or items) and len(items) <= 64)
    require(all(type(s) is str and s.isprintable() and s.strip() and len(s) <= 100 for s in items))
    result = {norm(s) for s in items}
    require(len(result) == len(items))
    return result


def pattern(words):
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(s) for s in sorted(words, key=lambda x: (-len(x), x))) + r")(?!\w)")


def check(config, profile, priorities):
    require(type(config) is dict and set(config) == {"schema","snapshot_sha256","weights","domains","terms","experience"}
            and config["schema"] == "synthetic.match.v1")
    pin = config["snapshot_sha256"]
    require(pin is None or type(pin) is str and re.fullmatch("[a-f0-9]{64}", pin))
    rule = config["experience"]
    require(type(rule) is dict and set(rule) == {"max_shortfall_years", "partial_credit"}
            and all(type(n) is int for n in rule.values())
            and 0 <= rule["max_shortfall_years"] <= 10 and 0 <= rule["partial_credit"] < 100)
    weights, terms = config["weights"], config["terms"]
    require(type(weights) is dict and set(weights) == PARTS and
            all(type(n) is int and 0 <= n <= 100 for n in weights.values()) and sum(weights.values()) == 100)
    require(type(terms) is dict and set(terms) == TERMS)
    vocabulary = set()
    for field in sorted(QUALIFIERS | {"join", "links", "contrast"}):
        words = labels(terms[field])
        require(not vocabulary.intersection(words))
        vocabulary.update(words)
    for field in ("years", "growth", "exclusions"):
        labels(terms[field])
    require(type(config["domains"]) is dict and 1 <= len(config["domains"]) <= 32)
    for key, d in config["domains"].items():
        require(re.fullmatch("[a-z][a-z0-9_-]{0,31}", key) and type(d) is dict
                and set(d) == FIELDS | {"aliases","transferable"})
        for field in FIELDS:
            labels(d[field], field == "exclusions")
        known = labels(list(dict.fromkeys(d["skills"] + d["keywords"])))
        for field in ("aliases","transferable"):
            require(type(d[field]) is dict)
            for name, values in d[field].items():
                require(name in d["skills"] or name in d["keywords"])
                alternatives = labels(values)
                if field == "aliases":
                    require(not known.intersection(alternatives))
                    known.update(alternatives)
                else:
                    require(name in d["skills"] and norm(name) not in alternatives)
    require(type(profile) is dict and set(profile) == {"synthetic","domain","skills","years","qualifications",
            "languages","authorized","denied","salary"} and profile["synthetic"] is True)
    require(type(profile["domain"]) is str and profile["domain"] in config["domains"])
    for field in ("skills","qualifications","languages","authorized","denied"):
        labels(profile[field], True)
    yes, no = set(profile["authorized"]), set(profile["denied"])
    require(not yes & no and (yes | no) <= priorities.keys())
    years, salary = profile["years"], profile["salary"]
    require(years is None or type(years) is int and 0 <= years <= 80)
    require(salary is None or type(salary) is dict and set(salary) == {"currency","annual"}
            and type(salary["currency"]) is str and re.fullmatch("[A-Z]{3}", salary["currency"])
            and type(salary["annual"]) is int and 0 < salary["annual"] <= 999999)


def eligibility(job, profile):
    # Only explicit synthetic statements can establish the modeled constraints.
    country = job["country"]
    work = "confirmed" if country in profile["authorized"] else "ineligible" if country in profile["denied"] else "unknown"
    def statement(key):
        return norm(job[key] or "").removesuffix(".")
    language = statement("language")
    spoken = {norm(v) for v in profile["languages"]}
    language_ok = language == "no language requirement" or any(language == s+" required" for s in spoken)
    unrestricted = statement("nationality") == "no nationality restrictions"
    auth = statement("authorization") == "right to work required"
    status = "unknown"
    if work == "ineligible" and auth and statement("sponsorship") == "no sponsorship":
        status = "ineligible"
    elif work == "confirmed" and auth and language_ok and unrestricted:
        status = "confirmed"
    return dict(status=status, work_authorization=work, **{k:job[k] for k in
                ("authorization","sponsorship","nationality","language","relocation")})


class Matcher:
    def __init__(self, config, profile, geography):
        groups = geography["groups"]
        self.priority = {c:g["priority"] for g in groups for c in g["countries"]}
        require(len(self.priority) == sum(len(g["countries"]) for g in groups) == 14
                and all(type(v) is int and 1 <= v <= 4 for v in self.priority.values()))
        check(config, profile, self.priority)
        self.experience = config["experience"]
        self.profile, self.weights = profile, config["weights"]
        d = config["domains"][profile["domain"]]
        self.alias = {norm(a):norm(k) for k, values in d["aliases"].items() for a in values}
        self.have = {self.alias.get(norm(s), norm(s)) for s in profile["skills"]}
        self.related = {norm(k):{self.alias.get(norm(s), norm(s)) for s in v}
                        for k,v in d["transferable"].items()}
        self.rules = {}
        for field, values in {**config["terms"], **{f:d[f] for f in FIELDS}}.items():
            words = labels(values, True)
            if field == "exclusions":
                words |= labels(config["terms"][field])
            self.rules[field] = pattern(words | {a for a,k in self.alias.items() if k in words})
        self.years = re.compile(r"(?<![\d.,-])(\d{1,2})\+?(?:\s*[-–]\s*\d{1,2})?\s+" + self.rules["years"].pattern)

        # Longest literal wins, so "not required" never also emits "required".
        self.kind = {word:k for k in QUALIFIERS for word in labels(config["terms"][k])}
        skill_words = labels(d["skills"])
        skill_words |= {a for a,k in self.alias.items() if k in skill_words}
        require(not skill_words.intersection(self.kind))
        require(not skill_words.intersection(labels(config["terms"]["contrast"]) | labels(config["terms"]["join"]) | labels(config["terms"]["links"])))
        self.tokens = pattern(skill_words | self.kind.keys())

    def attach(self, part, groups, markers):
        """Read only contiguous qualifier chains from each edge of a skill list."""
        for i, (start, end, skills, tags) in enumerate(groups):
            sides = []
            for prefix in (True, False):
                edge = start if prefix else end
                bucket = markers[i if prefix else i+1]
                chain = []
                for token in reversed(bucket) if prefix else bucket:
                    gap = (part[token.end():edge] if prefix else part[edge:token.start()]).strip()
                    if "," in gap or self.rules["join"].search(gap):
                        # Keep a trailing qualifier-only correction ("required
                        # and not required"), never a separate subject.
                        if (not prefix and chain and not part[token.end():].strip()
                                and (gap == "," or self.rules["join"].fullmatch(gap))):
                            chain.append(self.kind[token[0]])
                        break
                    # An unknown intervening noun is never a bridge. Retain
                    # the uncertainty without assigning its qualifier.
                    if gap.strip(": ") and not self.rules["links"].fullmatch(gap):
                        tags.add("ambiguous")
                        break
                    chain.append(self.kind[token[0]])
                    edge = token.start() if prefix else token.end()
                sides.append(chain)
            before, after = sides
            if (before == ["absence"] and after == ["mandatory"] and not tags
                    and not part[markers[i][-1].end():start].strip()):
                tags.add("negative")
            else:
                tags.update(before + after)
                if "absence" in tags or {"negative", "prohibited"} <= tags:
                    tags.add("ambiguous")
            # A marker between two lists without a separator can bind either.
            for j in (i, i+1):
                if 0 < j < len(groups) and markers[j]:
                    gap = part[groups[j-1][1]:groups[j][0]]
                    if "," not in gap and not self.rules["join"].search(gap):
                        tags.add("ambiguous")

    def demands(self, job):
        """Associate prefix/suffix terms with a single skill or a coordinated list."""
        observations = {}
        def add(skill, tags, excerpt):
            seen, quotes = observations.setdefault(skill, (set(), []))
            seen.update(tags)
            if len(quotes) < 6 and excerpt not in quotes:
                quotes.append(excerpt)

        for label in job["skills"] or []:
            for word in self.rules["skills"].findall(norm(label)):
                add(self.alias.get(word, word), set(), label)
        for raw in (job["title"], job["description"]):
            for sentence in re.split(r"[.;!?\n]", raw):
                parts = []
                for fragment in self.rules["contrast"].split(norm(sentence)):
                    # A qualifier-only contrast ("required but optional") still
                    # refers to the preceding skill. Never discard the conflict.
                    if parts and fragment.strip(" ,:") in self.kind:
                        parts[-1] += " " + fragment
                    else:
                        parts.append(fragment)
                for part in parts:
                    groups = []
                    markers = [[]]
                    # Only explicit conjunctions and commas coordinate adjacent skills.
                    for token in self.tokens.finditer(part):
                        word = token[0]
                        if word in self.kind:
                            markers[-1].append(token)
                            continue
                        skill = self.alias.get(word, word)
                        if groups:
                            previous = groups[-1]
                            gap = part[previous[1]:token.start()].strip()
                            if gap == "," or self.rules["join"].fullmatch(gap.lstrip(", ")):
                                previous[1] = token.end()
                                previous[2].add(skill)
                                continue
                        groups.append([token.start(), token.end(), {skill}, set()])
                        markers.append([])
                    if not groups:
                        continue
                    self.attach(part, groups, markers)
                    for start, end, skills, tags in groups:
                        for skill in skills:
                            add(skill, tags, part[max(0,start-80):end+80][:240])
        return observations

    def score(self, job):
        p = self.profile
        title, body = norm(job["title"]), norm(job["description"])
        text = title + " " + body
        def hits(field, value=text):
            return sorted({self.alias.get(v,v) for v in self.rules[field].findall(value)})

        evidence, weights = {}, {}
        conflicts, ambiguous, required = set(), set(), set()
        earned = 0
        for s, (tags, quotes) in sorted(self.demands(job).items()):
            if "mandatory" in tags:
                required.add(s)
            positive = tags & {"mandatory", "preferred", "optional"}
            if ("mandatory" in tags and len(tags - {"ambiguous"}) > 1
                    or "prohibited" in tags and positive):
                conflicts.add(s)
                demand = "contradictory"
            elif "ambiguous" in tags:
                ambiguous.add(s)
                demand = "ambiguous"
            else:
                demand = next((k for k in ("mandatory","prohibited","preferred","optional","negative")
                               if k in tags), "unknown")
            w = {"mandatory":3, "preferred":2}.get(demand, 0)
            related = sorted(self.related.get(s,set()) & self.have)
            match = "unscored"
            if w:
                weights[s] = w
                match = "direct" if s in self.have else "transferable" if related else "gap"
                earned += w * {"direct":100, "transferable":50, "gap":0}[match]
            evidence[s] = dict(match=match, via=related if match == "transferable" else [],
                               demand="not_required" if demand == "negative" else demand,
                               qualifiers=sorted(tags), weight=w, excerpts=quotes)
        experience_text = norm(job["experience"] or "")
        if MODE == "demo":
            experience_text = body+" "+experience_text
        years = sorted({int(n) for n in self.years.findall(experience_text)})
        issues = []
        if conflicts:
            issues.append("contradictory skills")
        if ambiguous:
            issues.append("ambiguous skills")
        if any(v["demand"] == "prohibited" for v in evidence.values()):
            issues.append("prohibition requires review")
        experience = None
        if len(years) > 1:
            issues.append("ambiguous or contradictory experience")
        elif years and p["years"] is not None:
            gap = years[0] - p["years"]
            experience = (100 if gap <= 0 else self.experience["partial_credit"]
                          if gap <= self.experience["max_shortfall_years"] else 0)
        pay = norm(job["salary"] or "")
        amount = re.fullmatch(r"([a-z]{3}) (\d{1,6}) (?:annually|per year)", pay.strip("."))
        target = p["salary"]
        comparable = amount and target and amount[1] == target["currency"].lower()
        if pay and not comparable:
            issues.append("compensation not comparable")
        titles, duties, keywords = hits("titles",title), hits("responsibilities",body), hits("keywords")
        keywords = [k for k in keywords if k not in evidence or evidence[k]["demand"] in
                    {"mandatory", "preferred", "unknown"}]
        industries, growth = hits("industries"), hits("growth",body)
        qualifications = hits("qualifications")
        excluded = hits("exclusions", title)
        parts = dict(skills=earned//sum(weights.values()) if weights and not conflicts and not ambiguous else None,
                     experience=experience,
                     role=(70 if titles else 35 if keywords else 0) + (30 if duties and (titles or keywords) else 0),
                     industry=100 if industries else None, development=100 if growth else None,
                     compensation=100*int(int(amount[2]) >= target["annual"]) if comparable else None)
        coverage = sum(self.weights[k] for k,v in parts.items() if v is not None)
        points = sum(self.weights[k]*(v or 0) for k,v in parts.items())/100
        return dict(source=job["source"], req=job["req"], title=job["title"], company=job["company"],
                    country=job["country"], priority=self.priority[job["country"]], eligibility=eligibility(job,p),
                    current_verification="unknown", exclusions=excluded, score=None if excluded else points,
                    components=parts, coverage=coverage, unknown=sorted(k for k,v in parts.items() if v is None),
                    uncertainty=issues, skills=evidence,
                    mandatory_gaps=sorted(s for s in required if s not in self.have),
                    conflicting_skills=sorted(conflicts), years=years,
                    titles=titles, responsibilities=duties, keywords=keywords, industries=industries, growth=growth,
                    qualifications=qualifications, qualification_gaps=sorted(set(qualifications)-labels(p["qualifications"],True)),
                    salary=job["salary"])

    def rank(self, jobs):
        results = [self.score(job) for job in jobs]
        return sorted(results, key=lambda r:(r["score"] is None, -(r["score"] or 0), -r["coverage"], r["source"], r["req"]))
