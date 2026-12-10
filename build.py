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


# (template, output folder, path back to site root, PDF base name, language)
PAGES = [
    ("index.html.j2", ".", "", "Rong_Wang_CV", "en"),                     # academic — rong4ivy.github.io/
    ("industry.html.j2", "industry", "../", "Rong_Wang_Resume", "en"),     # industry — /industry/ (unlinked)
    ("industry.html.j2", "industry", "../", "Rong_Wang_Lebenslauf", "de"),     # German — same page, language toggle
]

# UI strings. English defaults; other languages come from cv.<lang>.yaml -> labels:
LABELS_EN = {
    "nav": ["Home", "Experience", "Projects", "Skills", "Publications", "Education"],
    "summary": "Summary", "experience": "Experience", "projects": "Selected Projects", "skills": "Skills",
    "publications": "Selected Publications", "education": "Education", "open_to": "Open to",
    "cross": "Academic CV &amp; all publications →",
    "pubs_full": "Full list of {n} publications, research grants and teaching:",
    "pubs_full_link": "academic CV &amp; publications →",
    "updated": "Last updated", "print_title": "Résumé", "download": "Download {t} (PDF)",
    "email": "Email", "photo_of": "Photo of", "lang_switch": "Deutsch", "lang_switch_to": "de",
    "pdf_name": "Rong_Wang_Resume.pdf",
    "site_path": "industry",
}
MONTHS_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
             "September", "Oktober", "November", "Dezember"]


def overlay(base, over, path="cv"):
    """Deep-merge a translation file into cv. Lists of dicts merge by position and must match in length."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = overlay(base[k], v, f"{path}.{k}") if k in base else v
        return out
    if isinstance(base, list) and isinstance(over, list) and base and isinstance(base[0], dict):
        if len(base) != len(over):
            sys.exit(f"translation mismatch at {path}: cv.yaml has {len(base)} items, translation has {len(over)}")
        return [overlay(b, o or {}, f"{path}[{i}]") for i, (b, o) in enumerate(zip(base, over))]
    return over


def asset_version(cv) -> str:
    """Short hash of stylesheet + photo: changes whenever they change, so browsers reload them."""
    import hashlib
    h = hashlib.sha1()
    for f in ("assets/style.css", cv["photo"]):
        h.update((ROOT / f).read_bytes())
    return h.hexdigest()[:8]


def render(cv, template, base, print_mode: bool, with_phone: bool = False, lang: str = "en") -> str:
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
    for old, new in cv.get("note_replace", {}).items():   # e.g. German: "under review at" -> "in Begutachtung bei"
        for p in selected:
            if p.get("note"):
                p["note"] = p["note"].replace(old, new)
    L = {**LABELS_EN, **cv.get("labels", {})}
    today = datetime.date.today()
    updated = f"{MONTHS_DE[today.month - 1]} {today.year}" if lang == "de" else today.strftime("%B %Y")
    return env.get_template(template).render(
        cv=cv, c=cv["contact"], pubs=pubs, selected=selected, n_pubs=len(cv["publications"]),
        pub=make_pub(cv["me"]), print=print_mode, with_phone=with_phone, base=base,
        updated=updated, asset_v=asset_version(cv), L=L, lang=lang,
        idp="" if lang == "en" else f"{lang}-")


LANG_SCRIPT = """<script>
  // language toggle: ?lang=xx  >  saved choice  >  browser language  >  first language
  (function () {
    var langs = %s, d = document.documentElement;
    function set(l, save) {
      d.lang = l; d.setAttribute('data-lang', l);
      var pane = document.querySelector('.lang-pane[data-pane="' + l + '"]');
      if (pane) document.title = pane.getAttribute('data-title');
      if (save) { try { localStorage.setItem('lang', l); } catch (e) {} }
    }
    var l = new URLSearchParams(location.search).get('lang');
    if (langs.indexOf(l) < 0) { try { l = localStorage.getItem('lang'); } catch (e) { l = null; } }
    if (langs.indexOf(l) < 0) l = (navigator.language || '').slice(0, 2).toLowerCase();
    if (langs.indexOf(l) < 0) l = langs[0];
    set(l, false);
    document.addEventListener('click', function (e) {
      var b = e.target.closest('[data-set-lang]');
      if (!b) return;
      e.preventDefault();
      set(b.getAttribute('data-set-lang'), true);
      history.replaceState(null, '', location.pathname + '?lang=' + b.getAttribute('data-set-lang'));
      window.scrollTo(0, 0);
    });
  })();
</script>"""


def combine_languages(versions):
    """Put several rendered language versions of one page into a single HTML file.
    Each version becomes a <div class="lang-pane">; CSS shows only the active one."""
    langs = [l for l, _ in versions]
    first = versions[0][1]
    head = first[:first.index("<body")]
    body_tag = re.search(r"<body[^>]*>", first).group(0)
    nav_script = re.search(r"<script>\s*// highlight the nav link.*?</script>", first, re.S).group(0)
    panes = []
    for lang, html in versions:
        inner = re.search(r"<body[^>]*>(.*)</body>", html, re.S).group(1)
        inner = re.sub(r"<script>\s*// highlight the nav link.*?</script>", "", inner, flags=re.S)
        title = re.search(r"<title>(.*?)</title>", html, re.S).group(1)
        panes.append(f'<div class="lang-pane" data-pane="{lang}" lang="{lang}" data-title="{title}">{inner}</div>')
    css = "<style>" + "".join(
        f'html[data-lang="{l}"] .lang-pane:not([data-pane="{l}"]) {{ display: none; }}' for l in langs) + \
        f'html:not([data-lang]) .lang-pane:not([data-pane="{langs[0]}"]) {{ display: none; }}</style>'
    head = head.replace("</head>", css + "\n</head>")
    return (head + body_tag + "\n" + LANG_SCRIPT % repr(langs).replace("'", '"') + "\n"
            + "\n".join(panes) + "\n" + nav_script + "\n</body>\n</html>\n")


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
    variants = {"en": cv}
    for lang in {p[4] for p in PAGES} - {"en"}:
        tr = yaml.safe_load((ROOT / f"cv.{lang}.yaml").read_text(encoding="utf-8"))
        variants[lang] = overlay(cv, tr)
    pages_html = {}
    for template, folder, base, _, lang in PAGES:
        pages_html.setdefault(folder, []).append((lang, render(variants[lang], template, base, False, lang=lang)))
    for folder, versions in pages_html.items():
        out = ROOT / folder
        out.mkdir(parents=True, exist_ok=True)
        html = versions[0][1] if len(versions) == 1 else combine_languages(versions)
        (out / "index.html").write_text(html, encoding="utf-8")
        print(f"✓ {folder}/index.html" + (f"  ({' + '.join(l for l, _ in versions)}, language toggle)" if len(versions) > 1 else ""))

    if "--no-pdf" in sys.argv:
        return
    chrome = find_chrome()
    if not chrome:
        sys.exit("Chrome not found — install Google Chrome or run with --no-pdf")
    # public PDFs (linked from the site) have no phone; *_private.pdf are for applications (git-ignored)
    for template, folder, base, stem, lang in PAGES:
        for suffix, with_phone in (("", False), ("_private", True)):
            tmp = ROOT / folder / "_print.html"
            tmp.write_text(render(variants[lang], template, base, True, with_phone, lang=lang), encoding="utf-8")
            pdf = ROOT / folder / f"{stem}{suffix}.pdf"
            subprocess.run([chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf}", tmp.as_uri()],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tmp.unlink()
            print(f"✓ {folder}/{pdf.name}" + ("  (with phone — not uploaded)" if with_phone else ""))


if __name__ == "__main__":
    main()
