"""Conservative demo rules. Reasons are fixed codes, never input text."""
import re
import unicodedata
from apps.transfer.contracts import MODE, POLICIES


def reasons(row):
    flags = []
    fields = [v for v in row.values() if isinstance(v, str)] + (row["skills"] or [])
    content = unicodedata.normalize("NFKC", "\n".join(fields)).casefold()
    if re.search(r"ignore.{0,60}instructions|system prompt|run (this |the )?command|"
                 r"powershell|javascript:|__import__|\$\(|<[^>]+>|^\s*[=+@-]", content, re.M):
        flags.append("active-content")
    if row["company"] != POLICIES[MODE][row["source"]][1]:
        flags.append("identity")
    if row["published"] and (row["published"] > row["retrieved"][:10] or
                             row["deadline"] and row["deadline"] < row["published"]):
        flags.append("dates")
    if row["salary"] and re.search(r"[0-9]{7,}|guaranteed|million", re.sub(r"[, .]", "", row["salary"].lower())):
        flags.append("pay")
    if row["sponsorship"] and re.search(r"no sponsorship|not (available|provided)", content) and (
            "sponsorship available" in content or "sponsorship provided" in content):
        flags.append("conflict")
    return flags
