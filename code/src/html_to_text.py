"""Turn a saved HTML page into plain text and print passages around keywords. Standard library only."""
import html
import re
import sys


def to_text(raw):
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", "", raw, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


if __name__ == "__main__":
    path, kws = sys.argv[1], sys.argv[2:]
    t = to_text(open(path, encoding="utf-8", errors="ignore").read())
    print("=====", path, len(t))
    if not kws:
        print(t)
    for kw in kws:
        for m in list(re.finditer(kw, t, flags=re.I))[:4]:
            print("  [%s] ...%s..." % (kw, t[max(0, m.start() - 250):m.end() + 400]))
