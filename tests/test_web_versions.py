"""La web se sirve sin build: todos los ficheros llevan el mismo ?v=N (ver CLAUDE.md) y cada import existe."""

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
SOURCES = [DOCS / "index.html", DOCS / "app.js", DOCS / "i18n.js", *sorted((DOCS / "js").glob("*.js"))]
REF = re.compile(r"""(?:src|href|from)\s*=?\s*["']([^"']+\.(?:js|css))\?v=(\d+)["']""")


def refs():
    for f in SOURCES:
        for path, v in REF.findall(f.read_text(encoding="utf-8")):
            yield f, path, int(v)


def test_same_version_everywhere():
    versions = {(f.name, p): v for f, p, v in refs()}
    assert versions, "no se encuentran referencias con ?v="
    assert len(set(versions.values())) == 1, f"versiones distintas: {versions}"


def test_every_import_exists():
    for f, path, _ in refs():
        if path.startswith("http"):
            continue
        assert (f.parent / path).resolve().is_file(), f"{f.name} importa {path}, que no existe"


def test_every_module_is_loaded():
    loaded = {(f.parent / p).resolve() for f, p, _ in refs() if p.endswith(".js")}
    for f in SOURCES[1:]:
        assert f.resolve() in loaded, f"{f.name} no se importa desde ningún sitio"


def test_service_worker_precaches_every_module():
    sw = (DOCS / "sw.js").read_text(encoding="utf-8")
    modules = set(re.search(r"const MODULES = \[([^\]]+)\]", sw).group(1).replace("\n", " ").split(","))
    names = {m.strip().strip('"') for m in modules}
    missing = [f.stem for f in (DOCS / "js").glob("*.js") if f.stem not in names]
    assert missing == [], f"añadir a MODULES en sw.js: {missing}"


def test_manifest_is_valid():
    import json
    m = json.loads((DOCS / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["display"] == "standalone" and m["start_url"]
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in m["icons"]:
        assert (DOCS / icon["src"]).is_file()
