#!/usr/bin/env python3
"""Build the homepage and the PDF CV from cv.yaml.

    python3 build.py           # both sites + PDFs (public, and *_private.pdf with phone)
    python3 build.py --no-pdf  # HTML only

Needs: pyyaml, jinja2, and Google Chrome (for the PDF).
"""
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
import re

ROOT = Path(__file__).resolve().parent
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium",
]


def format_authors(authors: str, me: str, corresponding: bool) -> Markup:
    names = [a.strip() for a in authors.split(";") if a.strip()]
    out = []
    for n in names:
        if n == me:
            out.append(Markup('<span class="me">{}{}</span>').format(n, "*" if corresponding else ""))
        else:
            out.append(escape(n))
    if len(out) == 1:
        return out[0]
    return Markup(", ").join(out[:-1]) + Markup(", &amp; ") + out[-1]


def make_pub(me):
    def pub(p) -> Markup:
        parts = [format_authors(p["authors"], me, p.get("corresponding", False)),
                 Markup(" ({}). ").format(p.get("year_label", p["year"]))]
        title = escape(p["title"].rstrip("."))
        link = p.get("url") or (f"https://doi.org/{p['doi']}" if p.get("doi") else None)
        parts.append(Markup('<a href="{}">{}</a>').format(link, title) if link else title)
        parts.append(Markup(" ") if p["title"].rstrip().endswith(("?", "!")) else Markup(". "))
        if p.get("venue"):
            v = Markup('<span class="venue">{}</span>').format(p["venue"])
            if p.get("volume"):
                v += Markup(", <i>{}</i>").format(p["volume"])
            if p.get("pages"):
                v += Markup(", {}").format(p["pages"])
            parts.append(v + Markup("."))
        for t in (p.get("lang"), p.get("note")):
            if t:
                parts.append(Markup('<span class="tag">{}</span>').format(t))
        return Markup("<li>") + Markup("").join(parts) + Markup("</li>")
    return pub


# (template, output folder, path back to site root, PDF base name)
PAGES = [
    ("index.html.j2", ".", "", "Rong_Wang_CV"),                 # academic — rong4ivy.github.io/
    ("industry.html.j2", "industry", "../", "Rong_Wang_Resume"),  # industry — /industry/ (unlinked)
]


def asset_version(cv) -> str:
    """Short hash of stylesheet + photo: changes whenever they change, so browsers reload them."""
    import hashlib
    h = hashlib.sha1()
    for f in ("assets/style.css", cv["photo"]):
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:8]


def render(cv, template, base, print_mode: bool, with_phone: bool = False) -> str:
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "j2"]),
                      trim_blocks=True, lstrip_blocks=True)
    # **text** in cv.yaml -> <strong class="kw">text</strong> (rest stays escaped)
    env.filters["kw"] = lambda t: Markup(re.sub(r"\*\*(.+?)\*\*", r'<strong class="kw">\1</strong>', str(escape(t))))
    pubs = {}
    for p in cv["publications"]:
        pubs.setdefault(p["section"], []).append(p)
    me = cv["me"]

    def order(p):
        # newest year first; within a year, papers where I am first author come first;
        # otherwise keep the order of cv.yaml (sort is stable)
        first = p["authors"].split(";")[0].strip() == me
        return (-int(p["year"]), 0 if first else 1)

    for lst in pubs.values():
        lst.sort(key=order)
    for key in ("journal", "conference", "preprint", "earlier"):
        pubs.setdefault(key, [])
    # industry page: same papers, but review scores are dropped (industry_note overrides note)
    selected = sorted(({**p, "note": p.get("industry_note", p.get("note"))}
                       for p in cv["publications"] if p.get("industry")), key=order)
    return env.get_template(template).render(
        cv=cv, c=cv["contact"], pubs=pubs, selected=selected, n_pubs=len(cv["publications"]),
        pub=make_pub(cv["me"]), print=print_mode, with_phone=with_phone, base=base,
        updated=datetime.date.today().strftime("%B %Y"), asset_v=asset_version(cv))


def find_chrome():
    for c in CHROME_CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    return None


def main():
    cv = yaml.safe_load((ROOT / "cv.yaml").read_text(encoding="utf-8"))
    private = ROOT / "private.yaml"   # git-ignored: e.g.  phone: "+49 ..."
    if private.exists():
        cv["contact"].update(yaml.safe_load(private.read_text(encoding="utf-8")) or {})
    for template, folder, base, _ in PAGES:
        out = ROOT / folder
        out.mkdir(exist_ok=True)
        (out / "index.html").write_text(render(cv, template, base, False), encoding="utf-8")
        print(f"✓ {folder}/index.html")

    if "--no-pdf" in sys.argv:
        return
    chrome = find_chrome()
    if not chrome:
        sys.exit("Chrome not found — install Google Chrome or run with --no-pdf")
    # public PDFs (linked from the site) have no phone; *_private.pdf are for applications (git-ignored)
    for template, folder, base, stem in PAGES:
        for suffix, with_phone in (("", False), ("_private", True)):
            tmp = ROOT / folder / "_print.html"
            tmp.write_text(render(cv, template, base, True, with_phone), encoding="utf-8")
            pdf = ROOT / folder / f"{stem}{suffix}.pdf"
            subprocess.run([chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf}", tmp.as_uri()],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tmp.unlink()
            print(f"✓ {folder}/{pdf.name}" + ("  (with phone — not uploaded)" if with_phone else ""))


if __name__ == "__main__":
    main()
