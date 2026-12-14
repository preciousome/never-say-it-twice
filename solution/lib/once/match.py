"""Matching by words: which entries a prompt is about."""
import re

STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me my no not of on or our should so than that the their them then there these they this to too us use used using was we
were what when where which who why will with would you your about after all also any because before just make more need
now only out over please some such up via want yes let lets file files code project change changes add new""".split())


def words(text):
    """Lower-case words of a text, plurals and -ing/-ed folded: "Merging branches" -> ["merg", "branch"]."""
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        for end in ("ing", "ed", "es", "s"):
            if len(w) > len(end) + 3 and w.endswith(end):
                w = w[:-len(end)]
                break
        out.append(w)
    return out


def keywords(text):
    return {w for w in words(text) if len(w) >= 3 and w not in STOP}


def about(prompt_keys, entry):
    """How strongly a prompt is about an entry: the number of key words they share, 0 if too few."""
    keys = keywords(entry.get("text", "") + " " + entry.get("why", ""))
    shared = prompt_keys & keys
    if len(shared) >= 2 or any(len(w) >= 6 for w in shared):
        return len(shared)
    return 0
