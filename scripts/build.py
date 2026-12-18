"""Validate the data and write the tables of the guide.

Usage:
    python scripts/build.py           # validate and write
    python scripts/build.py --check   # validate and fail if anything is out of date

Reads data/sites.json (layout, written by hand) and data/seo.json (values read
from the HTML), writes data/sites.csv, data/seo.csv and the blocks between
<!-- BEGIN:name --> and <!-- END:name --> in the READMEs. Also checks that
internal anchors exist. Standard library only. MIT license (see LICENSE-CODE).
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READMES = {"en": "README.md", "pt": "README.pt-BR.md", "es": "README.es.md"}
GROUPS = ("health", "law", "building", "business", "consumer", "education", "portfolio")
KINDS = {"one": ("one page", "uma página", "una página"), "multi": ("several pages", "várias páginas", "varias páginas")}
HEAD = {
    "sites": ("| Site | Segment | What the layout solves | On the phone | Use it as a reference for |",
              "| Site | Segmento | O que o layout resolve | No celular | Quando usar como referência |",
              "| Sitio | Segmento | Qué resuelve el diseño | En el móvil | Cuándo usarlo como referencia |"),
    "seo": ("| Site | Title | Description | H1 | H2 to H6 | Canonical | lang | Words | JSON-LD types | robots.txt | Sitemap |",
            "| Site | Title | Description | H1 | H2 a H6 | Canonical | lang | Palavras | Tipos de JSON-LD | robots.txt | Sitemap |",
            "| Sitio | Title | Description | H1 | H2 a H6 | Canonical | lang | Palabras | Tipos de JSON-LD | robots.txt | Sitemap |"),
    "totals": ("| Check on the home | Sites |", "| Verificação na home | Sites |", "| Verificación en la home | Sitios |"),
    "out": ("| Site | Reason |", "| Site | Motivo |", "| Sitio | Motivo |"),
}
YES = {True: ("yes", "sim", "sí"), False: ("no", "não", "no")}
# Each check is (id, test, label in en, pt and es).
CHECKS = (
    ("title_over_60", lambda s: s["title_chars"] > 60, "`<title>` with more than 60 characters",
     "`<title>` com mais de 60 caracteres", "`<title>` con más de 60 caracteres"),
    ("no_description", lambda s: s["description_chars"] == 0, "No meta description", "Sem meta description", "Sin meta description"),
    ("no_h1", lambda s: s["h1"] == 0, "No H1 in the HTML", "Sem H1 no HTML", "Sin H1 en el HTML"),
    ("many_h1", lambda s: s["h1"] > 1, "More than one H1", "Mais de um H1", "Más de un H1"),
    ("heading_jump", lambda s: s["heading_jumps"] > 0, "Headings that skip a level, such as H2 to H5",
     "Headings que pulam nível, como de H2 para H5", "Encabezados que saltan un nivel, como de H2 a H5"),
    ("no_canonical", lambda s: not s["canonical"], "No canonical", "Sem canonical", "Sin canonical"),
    ("no_lang", lambda s: not s["lang"], "No `lang` on `<html>`", "Sem `lang` no `<html>`", "Sin `lang` en `<html>`"),
    ("few_words", lambda s: s["words"] < 100, "Fewer than 100 words of text in the HTML without JavaScript",
     "Menos de 100 palavras de texto no HTML sem JavaScript", "Menos de 100 palabras de texto en el HTML sin JavaScript"),
    ("no_jsonld", lambda s: not s["jsonld"], "No JSON-LD", "Sem JSON-LD", "Sin JSON-LD"),
    ("no_business_type", lambda s: s["jsonld"] and not s["main_types"],
     "With JSON-LD, but no type that describes the organization or the person",
     "Com JSON-LD, mas sem tipo que descreva a organização ou a pessoa",
     "Con JSON-LD, pero sin un tipo que describa la organización o la persona"),
    ("no_robots", lambda s: not s["robots_txt"], "No robots.txt", "Sem robots.txt", "Sin robots.txt"),
    ("no_sitemap", lambda s: not s["sitemap"], "No XML sitemap found", "Sem sitemap XML localizado", "Sin sitemap XML localizado"),
)


def fail(msg: str) -> None:
    sys.exit(f"error: {msg}")


def table(name: str, i: int, rows: list[list[str]]) -> str:
    head = HEAD[name][i]
    return "\n".join([head, "|" + "---|" * (head.count("|") - 1), *("| " + " | ".join(r) + " |" for r in rows)])


def to_csv(rows: list[list]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def slug(text: str) -> str:
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def main() -> None:
    data = json.loads((ROOT / "data/sites.json").read_text(encoding="utf-8"))
    seo = json.loads((ROOT / "data/seo.json").read_text(encoding="utf-8"))["sites"]
    sites, ids = data["sites"], [s["id"] for s in data["sites"]]
    if len(ids) != len(set(ids)):
        fail("duplicate site id")
    if set(ids) != set(seo):
        fail(f"sites.json and seo.json do not match: {sorted(set(ids) ^ set(seo))}")
    for s in sites:
        if s["group"] not in GROUPS or s["kind"] not in KINDS or not s["url"].startswith("https://"):
            fail(f"{s['id']}: invalid group, kind or url")
    for s in sites + data["not_listed"]:
        for v in s.values():
            if isinstance(v, dict) and (set(v) != set(READMES) or any("|" in t or not t for t in v.values())):
                fail(f"{s['name']}: text must exist in en, pt and es, without pipe")

    files = {
        "data/sites.csv": to_csv([["id", "name", "url", "group", "kind", "segment", "layout", "mobile", "use_for"]]
                                 + [[s["id"], s["name"], s["url"], s["group"], KINDS[s["kind"]][0], s["segment"]["en"],
                                     s["layout"]["en"], s["mobile"]["en"], s["use"]["en"]] for s in sites]),
        "data/seo.csv": to_csv([["id", *seo[ids[0]]]]
                               + [[i, *(" ".join(v) if isinstance(v, list) else v for v in seo[i].values())] for i in ids]),
    }
    for i, (lang, name) in enumerate(READMES.items()):
        text = (ROOT / name).read_text(encoding="utf-8")
        blocks = {f"sites-{g}": table("sites", i, [[f"[{s['name']}]({s['url']}), {KINDS[s['kind']][i]}", s["segment"][lang],
                                                    s["layout"][lang], s["mobile"][lang], s["use"][lang]]
                                                   for s in sites if s["group"] == g]) for g in GROUPS}
        blocks["seo"] = table("seo", i, [[s["name"], str(m["title_chars"]), str(m["description_chars"]), str(m["h1"]),
                                          str(m["other_headings"]), YES[m["canonical"]][i],
                                          f"`{m['lang']}`" if m["lang"] else YES[False][i], str(m["words"]),
                                          ", ".join(m["main_types"] or [t for t in m["jsonld"] if t in ("WebPage", "WebSite")]) or YES[False][i],
                                          YES[m["robots_txt"]][i], YES[m["sitemap"]][i]]
                                         for s in sites for m in [seo[s["id"]]]])
        of = ("of", "de", "de")[i]
        blocks["totals"] = table("totals", i, [[c[2 + i], f"{sum(bool(c[1](seo[k])) for k in ids)} {of} {len(ids)}"] for c in CHECKS])
        blocks["out"] = table("out", i, [[s["name"], s["reason"][lang]] for s in data["not_listed"]])
        for key, body in blocks.items():
            text, n = re.subn(rf"(<!-- BEGIN:{key} -->\n).*?(<!-- END:{key} -->)",
                              lambda m: m[1] + body + "\n" + m[2], text, flags=re.S)
            if n != 1:
                fail(f"{name}: block {key} found {n} times")
        for n in re.findall(r"(\d+) (?:institutional websites|sites institucionais|sitios institucionales)", text):
            if int(n) != len(ids):
                fail(f"{name}: text says {n} sites, the data has {len(ids)}")
        plain = re.sub(r"```.*?```", "", text, flags=re.S)
        anchors = {slug(h) for h in re.findall(r"^#+ (.+)$", plain, flags=re.M)}
        for a in re.findall(r"\]\(#([^)]+)\)", plain):
            if a not in anchors:
                fail(f"{name}: broken anchor #{a}")
        files[name] = text

    stale = []
    for name, body in files.items():
        path = ROOT / name
        if not path.exists() or path.read_text(encoding="utf-8") != body:
            stale.append(name)
            if "--check" not in sys.argv:
                path.write_text(body, encoding="utf-8", newline="\n")
    if "--check" in sys.argv and stale:
        fail("out of date, run python scripts/build.py: " + ", ".join(stale))
    print(f"ok: {len(ids)} sites, {'updated ' + ', '.join(stale) if stale else 'nothing to update'}")


if __name__ == "__main__":
    main()
