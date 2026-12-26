from pathlib import Path

from bs4 import BeautifulSoup

from scripts.build_pages import API_FILES, API_FILES_HIBRIDO, API_SUBDIRS, build_pages


def _make_dist(dist: Path) -> None:
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text(
        '<!doctype html><html><head><base href="/tech-skills-br/">'
        '<link rel="stylesheet" href="styles.css"></head>'
        '<body><app-root></app-root><script src="main.js" type="module"></script></body></html>',
        encoding="utf-8",
    )
    (dist / "styles.css").write_text("", encoding="utf-8")
    (dist / "main.js").write_text("", encoding="utf-8")
    api = dist / "api"
    api.mkdir()
    for name in API_FILES:
        (api / name).write_text("{}", encoding="utf-8")
    for sub in API_SUBDIRS:
        (api / sub).mkdir()
        (api / sub / "index.json").write_text("[]", encoding="utf-8")


def test_artefato_contem_recursos_referenciados_e_preserva_graficos(tmp_path):
    dist = tmp_path / "dist"
    _make_dist(dist)
    output = tmp_path / "site"
    (output / "assets").mkdir(parents=True)
    (output / "assets" / "grafico.svg").write_text("<svg/>", encoding="utf-8")

    build_pages(output, dist_dir=dist)
    page = BeautifulSoup((output / "index.html").read_text(encoding="utf-8"), "html.parser")

    for tag in page.select("link[href], script[src]"):
        relative = tag.get("href") or tag.get("src")
        assert not Path(relative).is_absolute()
        assert (output / relative).is_file()
    assert (output / "assets" / "grafico.svg").is_file()
    assert (output / "api" / "vagas-recentes.json").is_file()
    assert set(path.name for path in (output / "api").iterdir()) == (
        set(API_FILES) | set(API_SUBDIRS)
    )


def test_build_pages_copia_subpastas_da_api_e_remove_obsoletos(tmp_path):
    dist = tmp_path / "dist"
    _make_dist(dist)
    (dist / "api" / "fontes" / "jobbol.json").write_text("[]", encoding="utf-8")

    output = tmp_path / "site"
    (output / "api" / "fontes").mkdir(parents=True)
    (output / "api" / "fontes" / "antigo.json").write_text("[]", encoding="utf-8")
    (output / "main-OLDHASH.js").write_text("", encoding="utf-8")

    build_pages(output, dist_dir=dist)

    for sub in API_SUBDIRS:
        assert (output / "api" / sub / "index.json").is_file()
    assert (output / "api" / "fontes" / "jobbol.json").is_file()
    assert not (output / "api" / "fontes" / "antigo.json").exists()
    assert not (output / "main-OLDHASH.js").exists()


def test_build_pages_perfil_hibrido_aceita_4_jsons_e_remove_vagas_json_obsoleto(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html></html>", encoding="utf-8")
    api = dist / "api"
    api.mkdir()
    for name in API_FILES_HIBRIDO:
        (api / name).write_text("{}", encoding="utf-8")

    output = tmp_path / "site"
    (output / "api").mkdir(parents=True)
    (output / "api" / "vagas.json").write_text("[]", encoding="utf-8")

    build_pages(output, dist_dir=dist, perfil="hibrido")

    assert not (output / "api" / "vagas.json").exists()
    assert set(path.name for path in (output / "api").iterdir()) == set(API_FILES_HIBRIDO)

