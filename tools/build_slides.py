"""Build multi-harness slide decks and portal page (Python 3.10+ standard library).

    python3 tools/build_slides.py                 # build all available decks + portal
    python3 tools/build_slides.py --deck pi       # build one deck + portal
    python3 tools/build_slides.py --check         # build and validate links/placeholders/markup
    python3 tools/build_slides.py --fonts DIR     # also subset fonts across all built HTML

Source conventions (slides/src/):
  portal/index.html           landing portal page -> slides/index.html
  <deck>/_template.html       page shell containing <!-- SLIDES --> and {{TOTAL}}
  <deck>/_diagram.svg         wiring SVG diagram (optional per deck)
  <deck>/NN-name.html         slide partials, concatenated in filename order
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = ROOT / "slides" / "src"
SLIDES_DIR = ROOT / "slides"
FONT_DIR = SLIDES_DIR / "assets" / "fonts"
DECKS = ["opencode-v1", "opencode-v2", "pi", "omp"]

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

CODE_RE = re.compile(r'<script type="text/x-code"([^>]*)>\n?(.*?)\n?[ \t]*</script>', re.S)
ATTR_RE = re.compile(r'([\w-]+)="([^"]*)"')
DIAGRAM_RE = re.compile(r'<x-diagram(?: focus="([^"]*)")?(?: class="([^"]*)")?\s*></x-diagram>')

# ---------------------------------------------------------------- highlighting
TOKEN_RULES: dict[str, list[tuple[str, str]]] = {
    "json": [
        (r'"(?:\\.|[^"\\])*"(?=\s*:)', "key"),
        (r'"(?:\\.|[^"\\])*"', "str"),
        (r"//[^\n]*", "com"),
        (r"\b(?:true|false|null)\b", "kw"),
        (r"-?\b\d+(?:\.\d+)?\b", "num"),
    ],
    "js": [
        (r"//[^\n]*|(?s:/\*.*?\*/)", "com"),
        (r"`(?:\\.|[^`\\])*`|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", "str"),
        (r"\b(?:import|from|export|default|const|let|var|async|await|function|return|if|else|for|of|in|throw|new|try|catch|typeof|type|interface|as|true|false|null|undefined)\b", "kw"),
        (r"\b\d+(?:\.\d+)?\b", "num"),
    ],
    "python": [
        (r"#[^\n]*", "com"),
        (r'"""(?:.|\n)*?"""|\'\'\'(?:.|\n)*?\'\'\'|f?"(?:\\.|[^"\\])*"|f?\'(?:\\.|[^\'\\])*\'', "str"),
        (r"\b(?:def|class|import|from|return|if|elif|else|for|while|in|not|and|or|with|as|try|except|raise|None|True|False|lambda|yield|async|await|pass|break|continue)\b", "kw"),
        (r"\b\d+(?:\.\d+)?\b", "num"),
    ],
    "shell": [
        (r"(?m:^\s*#[^\n]*)", "com"),
        (r'"(?:\\.|[^"\\])*"|\'[^\']*\'', "str"),
        (r"(?m:^(?:PS [^>]*>|\$|>)(?= ))", "prompt"),
        (r"\$env:\w+|\$\w+|%\w+%", "var"),
        (r"(?<![\w-])--?[a-zA-Z][\w-]*", "flag"),
    ],
    "md": [
        (r"(?m:^---$)", "com"),
        (r"(?m:^#{1,6} [^\n]*)", "kw"),
        (r"(?m:^[\w-]+(?=:))", "key"),
        (r"`[^`\n]+`", "str"),
    ],
    "yaml": [
        (r"#[^\n]*", "com"),
        (r"(?m:^\s*[\w.-]+(?=:))", "key"),
        (r'"(?:\\.|[^"\\])*"|\'[^\']*\'', "str"),
        (r"\b(?:true|false|null)\b", "kw"),
    ],
    "toml": [
        (r"#[^\n]*", "com"),
        (r'"(?:\\.|[^"\\])*"', "str"),
        (r"(?m:^\[[^\]\n]+\])", "kw"),
        (r"(?m:^[\w.-]+(?=\s*=))", "key"),
    ],
    "text": [],
}
TOKEN_RULES["jsonc"] = TOKEN_RULES["json"]
TOKEN_RULES["ts"] = TOKEN_RULES["js"]
TOKEN_RULES["powershell"] = TOKEN_RULES["shell"]
TOKEN_RULES["bash"] = TOKEN_RULES["shell"]
TOKEN_RULES["yml"] = TOKEN_RULES["yaml"]


def highlight(code: str, lang: str) -> str:
    rules = TOKEN_RULES.get(lang, [])
    if not rules:
        return html.escape(code, quote=False)
    pattern = re.compile("|".join(f"(?P<g{i}>{rx})" for i, (rx, _) in enumerate(rules)))
    out, pos = [], 0
    for m in pattern.finditer(code):
        out.append(html.escape(code[pos:m.start()], quote=False))
        cls = rules[int(m.lastgroup[1:])][1]
        out.append(f'<span class="t-{cls}">{html.escape(m.group(0), quote=False)}</span>')
        pos = m.end()
    out.append(html.escape(code[pos:], quote=False))
    return "".join(out)


def mark_lines(highlighted: str, spec: str) -> str:
    marked: set[int] = set()
    for part in filter(None, (p.strip() for p in spec.split(","))):
        a, _, b = part.partition("-")
        marked.update(range(int(a), int(b or a) + 1))
    lines = highlighted.split("\n")
    return "\n".join(f'<span class="hl">{ln}</span>' if i + 1 in marked else ln for i, ln in enumerate(lines))


def dedent(code: str) -> str:
    lines = code.split("\n")
    indents = [len(l) - len(l.lstrip(" ")) for l in lines if l.strip()]
    cut = min(indents, default=0)
    return "\n".join(l[cut:] for l in lines).strip("\n")


def render_code(match: re.Match) -> str:
    attrs = dict(ATTR_RE.findall(match.group(1)))
    lang = attrs.get("data-lang", "text")
    code = dedent(match.group(2))
    body = highlight(code, lang)
    if attrs.get("data-mark"):
        body = mark_lines(body, attrs["data-mark"])
    extra = attrs.get("class", "")
    title = attrs.get("data-title")
    cap = f"<figcaption>{html.escape(title)}</figcaption>" if title else ""
    return f'<figure class="code {extra}" data-lang="{lang}">{cap}<pre><code>{body}</code></pre></figure>'


def make_diagram_renderer(src_dir: Path):
    def render_diagram(match: re.Match) -> str:
        svg_path = src_dir / "_diagram.svg"
        if not svg_path.exists():
            return ""
        svg = svg_path.read_text(encoding="utf-8").strip()
        focus = set((match.group(1) or "").split())
        if focus:
            def dim(m: re.Match) -> str:
                part = m.group(1)
                keep = part in focus or part in ("core", "model")
                return m.group(0) if keep else f'<g data-part="{part}" class="dim">'
            svg = re.sub(r'<g data-part="(\w+)">', dim, svg)
        if match.group(2):
            svg = svg.replace('class="diagram wiring"', f'class="diagram wiring {match.group(2)}"', 1)
        return svg
    return render_diagram


def count_examples(deck: str) -> int:
    ex_root = ROOT / "examples" / deck
    if not ex_root.exists():
        return 0
    return len(list(ex_root.rglob("check.py")))


def build_deck(deck: str) -> tuple[str, dict[str, int]] | None:
    src_dir = SRC_ROOT / deck
    tpl_path = src_dir / "_template.html"
    if not tpl_path.exists():
        return None
    template = tpl_path.read_text(encoding="utf-8")
    parts = [p.read_text(encoding="utf-8") for p in sorted(src_dir.glob("[0-9]*.html"))]
    slides = DIAGRAM_RE.sub(make_diagram_renderer(src_dir), "\n".join(parts))
    slides = CODE_RE.sub(render_code, slides)
    section_tags = re.findall(r'<section class="slide[^"]*"[^>]*>', slides)
    total = len(section_tags)
    optional = sum(1 for tag in section_tags if "data-optional" in tag)
    core = total - optional
    page = template.replace("<!-- SLIDES -->", slides).replace("{{TOTAL}}", str(total))
    out_path = SLIDES_DIR / deck / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print(f"wrote {out_path.relative_to(ROOT)} ({total} slides: {core} core + {optional} optional)")
    return page, {"total": total, "core": core, "optional": optional, "examples": count_examples(deck)}


def build_portal(stats: dict[str, dict[str, int]]) -> str | None:
    portal_src = SRC_ROOT / "portal" / "index.html"
    if not portal_src.exists():
        return None
    page = portal_src.read_text(encoding="utf-8")
    for deck in DECKS:
        st = stats.get(deck, {"total": 0, "core": 0, "optional": 0, "examples": count_examples(deck)})
        key = deck.upper().replace("-", "_")
        page = page.replace(f"{{{{SLIDES_{key}_TOTAL}}}}", str(st["total"]))
        page = page.replace(f"{{{{SLIDES_{key}_CORE}}}}", str(st["core"]))
        page = page.replace(f"{{{{EXAMPLES_{key}_COUNT}}}}", str(st["examples"]))
    out_path = SLIDES_DIR / "index.html"
    out_path.write_text(page, encoding="utf-8")
    print(f"wrote {out_path.relative_to(ROOT)} (portal)")
    return page


def validate_outputs(built_pages: dict[Path, str]) -> list[str]:
    errors: list[str] = []
    for path, page in built_pages.items():
        rel = path.relative_to(ROOT).as_posix()
        for m in re.finditer(r"\{\{[A-Z0-9_]+\}\}", page):
            errors.append(f"{rel}: unresolved placeholder {m.group(0)}")
        if 'type="text/x-code"' in page:
            errors.append(f"{rel}: unrendered <script type='text/x-code'> block found")
        if "<x-diagram" in page:
            errors.append(f"{rel}: unrendered <x-diagram> tag found")
        if path.parent != SLIDES_DIR:  # slide deck
            for tag in re.findall(r'<section class="slide[^"]*"[^>]*>', page):
                if "data-title=" not in tag:
                    errors.append(f"{rel}: slide missing data-title: {tag[:80]}")
        for attr in re.findall(r'(?:href|src)="([^"]+)"', page):
            if attr.startswith(("http://", "https://", "data:", "#", "mailto:")):
                continue
            target = (path.parent / attr).resolve()
            if not target.exists():
                errors.append(f"{rel}: missing asset/link target '{attr}'")
    return errors


# ---------------------------------------------------------------- fonts
FONTS = [
    ("ibmplexsanskr-IBMPlexSansKR-Regular.ttf", "seminar-sans-400", "Seminar Sans KR", 400),
    ("ibmplexsanskr-IBMPlexSansKR-SemiBold.ttf", "seminar-sans-600", "Seminar Sans KR", 600),
    ("ibmplexsanskr-IBMPlexSansKR-Bold.ttf", "seminar-sans-700", "Seminar Sans KR", 700),
    ("ibmplexmono-IBMPlexMono-Regular.ttf", "seminar-mono-400", "Seminar Mono", 400),
    ("ibmplexmono-IBMPlexMono-SemiBold.ttf", "seminar-mono-600", "Seminar Mono", 600),
]


def subset_fonts(combined_html: str, src_dir: Path) -> None:
    """Subset to characters used across all decks and portal, renaming the family (OFL RFN)."""
    from fontTools import subset
    from fontTools.ttLib import TTFont

    text = html.unescape(re.sub(r"<[^>]+>", " ", combined_html))
    chars = set(text) | set(chr(c) for c in range(0x20, 0x7F)) | set("·…“”‘’→←↑↓✓✗⚙•—–")
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    for src, stem, family, weight in FONTS:
        path = src_dir / src
        if not path.exists():
            path = src_dir / src.split("-", 1)[1]
        font = TTFont(path)
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["*"]
        opts.name_IDs = ["*"]
        sub = subset.Subsetter(opts)
        sub.populate(text="".join(chars))
        sub.subset(font)
        style = {400: "Regular", 600: "SemiBold", 700: "Bold"}[weight]
        for rec in font["name"].names:
            if rec.nameID in (1, 16):
                rec.string = family
            elif rec.nameID == 4:
                rec.string = f"{family} {style}"
            elif rec.nameID == 6:
                rec.string = f"{family.replace(' ', '')}-{style}"
            elif rec.nameID == 3:
                rec.string = f"{family.replace(' ', '')}-{style};subset"
        font.flavor = "woff2"
        out = FONT_DIR / f"{stem}.woff2"
        font.save(out)
        print(f"font {out.relative_to(ROOT)} {out.stat().st_size // 1024} KiB")


def main() -> int:
    selected = DECKS
    if "--deck" in sys.argv:
        deck_arg = sys.argv[sys.argv.index("--deck") + 1]
        if deck_arg not in DECKS:
            print(f"unknown deck: {deck_arg} (choices: {', '.join(DECKS)})", file=sys.stderr)
            return 2
        selected = [deck_arg]

    stats: dict[str, dict[str, int]] = {}
    built_pages: dict[Path, str] = {}
    for deck in DECKS:
        if deck in selected:
            res = build_deck(deck)
            if res:
                page, st = res
                stats[deck] = st
                built_pages[SLIDES_DIR / deck / "index.html"] = page
        else:
            existing = SLIDES_DIR / deck / "index.html"
            if existing.exists():
                page = existing.read_text(encoding="utf-8")
                tags = re.findall(r'<section class="slide[^"]*"[^>]*>', page)
                opt = sum(1 for t in tags if "data-optional" in t)
                stats[deck] = {"total": len(tags), "core": len(tags) - opt, "optional": opt, "examples": count_examples(deck)}
                built_pages[existing] = page

    portal_page = build_portal(stats)
    if portal_page is not None:
        built_pages[SLIDES_DIR / "index.html"] = portal_page

    if "--fonts" in sys.argv:
        font_src = Path(sys.argv[sys.argv.index("--fonts") + 1])
        subset_fonts("\n".join(built_pages.values()), font_src)

    if "--check" in sys.argv:
        errors = validate_outputs(built_pages)
        if errors:
            for e in errors:
                print(f"[FAIL] {e}", file=sys.stderr)
            return 1
        print(f"[PASS] validated {len(built_pages)} HTML outputs (0 errors)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
