"""Patch an offline standalone export: swap inline script blocks and insert rural.js right after pipeline.js.
Usage: python3 -I patch_export.py <in.html> <out.html> <name=path> [<name=path> ...]
A name already inlined is replaced; rural.js is inserted after pipeline.js when absent."""
import sys
src, out, *pairs = sys.argv[1:]
s = open(src, encoding="utf-8").read()
def block(name):
    i = s.find(f'<script data-inlined="{name}">')
    if i < 0: return None
    j = s.find("</script>", i) + len("</script>")
    return i, j
for p in pairs:
    name, path = p.split("=", 1)
    body = open(path, encoding="utf-8").read()
    assert "</script" not in body.lower(), name
    new = f'<script data-inlined="{name}">\n{body}\n</script>'
    b = block(name)
    if b:
        s = s[:b[0]] + new + s[b[1]:]
    else:
        pb = block("pipeline.js"); assert pb, "no pipeline.js block"
        s = s[:pb[1]] + "\n" + new + s[pb[1]:]
    print("patched", name, "replaced" if b else "inserted")
open(out, "w", encoding="utf-8").write(s)
