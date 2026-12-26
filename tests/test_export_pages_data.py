"""Testes para o gerador de dados estáticos e endpoints da API (scripts/export_pages_data.py)."""

from contextlib import closing
import json
from datetime import date, datetime, UTC
from pathlib import Path

from storage.database import connect_sqlite, init_db
from scripts.export_pages_data import PAGES_API_DIR, export_all_pages_data
from scripts.import_csv import importar


def test_exportacao_padrao_grava_na_pasta_publica_do_site_angular():
    assert PAGES_API_DIR == Path(__file__).resolve().parents[1] / "site" / "public" / "api"


def _add_tech(conn, nome: str, grupo: str) -> int:
    return conn.execute(
        "INSERT INTO tecnologias (nome, grupo) VALUES (?, ?)",
        (nome, grupo),
    ).lastrowid


def _add_vaga(
    conn,
    *,
    source: str,
    external_id: str,
    title: str,
    area: str,
    location: str | None = None,
    published_date: date | None = None,
    url: str | None = None,
    tech_ids: tuple[int, ...] | list[int] = (),
) -> int:
    vaga_id = conn.execute(
        """
        INSERT INTO vagas (source, external_id, title, area, location, published_date, url)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source,
            external_id,
            title,
            area,
            location,
            published_date.isoformat() if isinstance(published_date, date) else published_date,
            url,
        ),
    ).lastrowid
    if tech_ids:
        conn.executemany(
            "INSERT INTO vaga_tecnologia (vaga_id, tecnologia_id) VALUES (?, ?)",
            [(vaga_id, tid) for tid in tech_ids],
        )
    return vaga_id


def test_export_all_pages_data_cria_endpoints_validos(tmp_path: Path, csv_vagas_minimo):
    db_file = tmp_path / "teste_pages.db"
    out_dir = tmp_path / "api_out"
    importar(csv_vagas_minimo, db_path=db_file)

    arquivos = export_all_pages_data(output_dir=out_dir, db_path=db_file)
    conteudos = {
        chave: json.loads(path.read_text(encoding="utf-8"))
        for chave, path in arquivos.items()
    }
    resumo = conteudos["resumo"]
    vagas = conteudos["vagas"]

    assert {
        "resumo",
        "areas",
        "tecnologias",
        "vagas",
        "vagas_recentes",
        "fontes_index",
        "areas_index",
        "modalidades_index",
        "senioridades_index",
    } == set(arquivos)
    assert all(path.is_file() for path in arquivos.values())
    assert all(dados is not None for dados in conteudos.values())
    assert resumo["metadados"]["total_vagas"] > 0
    assert len(resumo["areas"]) > 0
    assert isinstance(vagas, list)
    assert len(vagas) > 0
    assert "titulo" in vagas[0]


def test_exportacao_preserva_zero_e_campos_nao_informados(tmp_path):
    db_path = tmp_path / "zero.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        _add_vaga(conn, source="teste", external_id="001", title="Vaga", area="Backend")
        _add_tech(conn, "Python", "linguagens")
    generated_at = datetime(2026, 9, 13, 2, 30, tzinfo=UTC)

    files = export_all_pages_data(tmp_path / "json", db_path, generated_at=generated_at)
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    vagas = json.loads(files["vagas"].read_text(encoding="utf-8"))
    techs = json.loads(files["tecnologias"].read_text(encoding="utf-8"))

    assert resumo["skills_by_area"]["Backend"] == {
        "total_vagas": 1, "vagas_com_tech": 0, "skills": []
    }
    assert resumo["habilidade_entre_areas"] is None
    assert techs[0]["vagas"] == 0
    assert techs[0]["percentual_total"] == 0
    assert techs[0]["percentual_base_tech"] == 0
    assert vagas[0]["senioridade"] == "Não informado"
    assert vagas[0]["modalidade"] == "Não informado"
    assert vagas[0]["localidade"] == "Não informado"
    assert vagas[0]["data_publicacao"] is None
    assert resumo["metadados"]["periodo"] == "Não informado"
    assert resumo["metadados"]["data_atualizacao"] == "13/09/2026"
    assert resumo["metadados"]["gerado_em"] == "2026-09-13T02:30:00+00:00"


def test_exportacao_reduz_aviso_de_cidades_proximas(tmp_path):
    db_path = tmp_path / "localidade.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        _add_vaga(
            conn,
            source="vagas",
            external_id="1",
            title="Assistente de Marketing",
            area="Suporte Técnico",
            location=(
                "Praia Grande / SP A empresa aceita candidaturas de "
                "Praia Grande e cidades próximas"
            ),
        )

    files = export_all_pages_data(tmp_path / "json", db_path)
    vagas = json.loads(files["vagas"].read_text(encoding="utf-8"))

    assert vagas[0]["localidade"] == "Praia Grande, SP e Região"


def test_exportacao_calcula_bases_e_nao_confunde_publicacao_com_geracao(tmp_path):
    db_path = tmp_path / "percentuais.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        python_id = _add_tech(conn, "Python", "linguagens")
        _add_vaga(
            conn,
            source="teste",
            external_id="1",
            title="Python",
            area="Backend",
            published_date=date(2026, 1, 2),
            tech_ids=(python_id,),
        )
        _add_vaga(conn, source="teste", external_id="2", title="Outra", area="Backend")

    files = export_all_pages_data(
        tmp_path / "json", db_path,
        generated_at=datetime(2026, 9, 13, tzinfo=UTC),
    )
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    tech = json.loads(files["tecnologias"].read_text(encoding="utf-8"))[0]

    assert resumo["metadados"]["periodo"] == "02/01/2026 a 02/01/2026"
    assert resumo["metadados"]["data_atualizacao"] == "13/09/2026"
    assert tech["percentual_total"] == 50.0
    assert tech["percentual_base_tech"] == 100.0
    assert resumo["skills_by_area"]["Backend"]["vagas_com_tech"] == 1
    assert resumo["skills_by_area"]["Backend"]["skills"][0]["percentual"] == 100.0


def test_exportacao_vazia_substitui_arquivos_sem_dados_obsoletos(tmp_path):
    db_path = tmp_path / "empty.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        _add_tech(conn, "Python", "linguagens")
    out_dir = tmp_path / "json"
    out_dir.mkdir()
    (out_dir / "vagas.json").write_text('[{"id": 123}]', encoding="utf-8")
    (out_dir / "vagas-recentes.json").write_text('[{"id": 123}]', encoding="utf-8")

    files = export_all_pages_data(out_dir, db_path)
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    tech = json.loads(files["tecnologias"].read_text(encoding="utf-8"))[0]

    assert len(files) == 9
    assert resumo["metadados"]["total_vagas"] == 0
    assert resumo["skills_by_area"] == {}
    assert resumo["habilidade_entre_areas"] is None
    assert json.loads(files["vagas"].read_text(encoding="utf-8")) == []
    assert json.loads(files["vagas_recentes"].read_text(encoding="utf-8")) == []
    assert json.loads(files["areas"].read_text(encoding="utf-8")) == []
    assert json.loads(files["fontes_index"].read_text(encoding="utf-8")) == []
    assert json.loads(files["areas_index"].read_text(encoding="utf-8")) == []
    assert json.loads(files["modalidades_index"].read_text(encoding="utf-8")) == []
    assert json.loads(files["senioridades_index"].read_text(encoding="utf-8")) == []
    assert tech["percentual_total"] == 0
    assert tech["percentual_base_tech"] == 0


def test_vagas_recentes_recorta_30_datas_em_brasilia_sem_alterar_base_completa(tmp_path):
    db_path = tmp_path / "recencia.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        python_id = _add_tech(conn, "Python", "linguagens")
        for index, (title, published) in enumerate([
            ("Sem data", None),
            ("Antiga", date(2026, 10, 4)),
            ("Primeiro dia", date(2026, 10, 5)),
            ("Ultimo dia", date(2026, 11, 3)),
            ("Futura", date(2026, 11, 4)),
        ]):
            _add_vaga(
                conn,
                source="teste",
                external_id=str(index),
                title=title,
                area="Backend",
                published_date=published,
                tech_ids=(python_id,),
                url="https://example.test/vaga",
            )

    files = export_all_pages_data(
        tmp_path / "json", db_path,
        generated_at=datetime(2026, 11, 4, 2, 30, tzinfo=UTC),
    )
    recentes = json.loads(files["vagas_recentes"].read_text(encoding="utf-8"))
    todas = json.loads(files["vagas"].read_text(encoding="utf-8"))
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))

    assert [v["titulo"] for v in recentes] == ["Ultimo dia", "Primeiro dia"]
    assert [v["titulo"] for v in todas] == ["Futura", "Ultimo dia", "Primeiro dia", "Antiga", "Sem data"]
    assert recentes == [v for v in todas if v["titulo"] in ("Primeiro dia", "Ultimo dia")]
    assert recentes[0]["tecnologias"] == ["Python"]
    assert recentes[0]["url"] == "https://example.test/vaga"
    assert resumo["metadados"]["total_vagas"] == 5
    assert "/api/vagas-recentes.json" in resumo["metadados"]["endpoints_disponiveis"]


def test_presenca_entre_areas_nao_confunde_volume_com_media(tmp_path):
    db_path = tmp_path / "presenca.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        hardware_id = _add_tech(conn, "Hardware", "suporte")
        ingles_id = _add_tech(conn, "Inglês", "idiomas")
        for index in range(4):
            _add_vaga(
                conn,
                source="teste",
                external_id=str(index),
                title="Suporte",
                area="Suporte Técnico",
                tech_ids=(hardware_id, ingles_id) if index < 2 else (hardware_id,),
            )
        _add_vaga(conn, source="teste", external_id="4", title="Dev", area="Backend", tech_ids=(ingles_id,))
        _add_vaga(conn, source="teste", external_id="5", title="Sem skill", area="Frontend")

    files = export_all_pages_data(tmp_path / "json", db_path)
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    techs = json.loads(files["tecnologias"].read_text(encoding="utf-8"))

    assert techs[0]["nome"] == "Hardware"
    assert resumo["habilidade_entre_areas"] == {
        "nome": "Inglês", "areas": 2, "total_areas": 3, "media_percentual": 50.0,
    }


def test_presenca_desempata_por_cobertura_e_nome(tmp_path):
    db_path = tmp_path / "empate.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        concentrada_id = _add_tech(conn, "A concentrada", "teste")
        espalhada_id = _add_tech(conn, "B espalhada", "teste")
        empate_id = _add_tech(conn, "C espalhada", "teste")
        for area in ("Backend", "Frontend"):
            for index in range(4):
                tech_ids = ([espalhada_id, empate_id] if index == 0 else []) + (
                    [concentrada_id] if area == "Backend" and index < 2 else []
                )
                _add_vaga(
                    conn,
                    source="teste",
                    external_id=f"{area}-{index}",
                    title="Vaga",
                    area=area,
                    tech_ids=tech_ids,
                )

    files = export_all_pages_data(tmp_path / "json", db_path)
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))

    assert resumo["habilidade_entre_areas"] == {
        "nome": "B espalhada", "areas": 2, "total_areas": 2, "media_percentual": 25.0,
    }


def test_frescor_do_site_acompanha_coleta_parcial_com_outras_fontes_saudaveis(tmp_path):
    db_path = tmp_path / "frescor_parcial.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        _add_vaga(conn, source="gupy", external_id="1", title="Dev Python Jr", area="Backend")
        conn.executemany(
            """
            INSERT INTO coleta_execucoes (
                run_key, coletada_em, status, escopo_completo,
                vagas_brutas, vagas_elegiveis, requisicoes, fontes_json, alertas_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "completa-antiga",
                    "2026-12-03 17:16:00",
                    "ok",
                    1,
                    4000,
                    800,
                    120,
                    json.dumps([{"source": "gupy", "raw_jobs": 1000, "errors": []}]),
                    "[]",
                ),
                (
                    "parcial-com-outras-ok",
                    "2026-12-04 22:16:00",
                    "warning",
                    0,
                    4200,
                    820,
                    110,
                    json.dumps([
                        {"source": "gupy", "raw_jobs": 1000, "errors": []},
                        {"source": "linkedin", "raw_jobs": 0, "errors": ["HTTP 429"]},
                    ]),
                    json.dumps([{"rule": "partial_collection"}]),
                ),
                (
                    "manual-so-linkedin-falho",
                    "2026-12-04 23:50:00",
                    "warning",
                    0,
                    20,
                    5,
                    3,
                    json.dumps([
                        {"source": "linkedin", "raw_jobs": 20, "errors": ["HTTP 429"]},
                    ]),
                    json.dumps([{"rule": "partial_collection"}]),
                ),
            ],
        )

    files = export_all_pages_data(
        tmp_path / "json", db_path,
        generated_at=datetime(2026, 12, 5, 0, 15, tzinfo=UTC),
    )
    meta = json.loads(files["resumo"].read_text(encoding="utf-8"))["metadados"]

    assert meta["ultima_coleta"] == "2026-12-04T22:16:00+00:00"
    assert meta["ultima_coleta_completa"] == "2026-12-03T17:16:00+00:00"
    assert meta["coleta_parcial"] is True
    assert meta["estado_frescor"] == "em_dia"


def test_exportacao_gera_pastas_compactas_indices_e_modalidade_declarada(tmp_path):
    db_path = tmp_path / "recortes.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        conn.execute(
            """
            INSERT INTO vagas (
                source, external_id, title, area, seniority,
                workplace_type, workplace_declared, published_date
            ) VALUES
                ('linkedin', '1', 'Dev Backend Jr', 'Backend', 'Júnior', 'Remoto', 1, '2026-12-08'),
                ('jobbol', '2', 'Estágio Suporte', 'Suporte Técnico', 'Estágio', 'Presencial', 0, '2026-12-08')
            """
        )

    out_dir = tmp_path / "api"
    (out_dir / "fontes").mkdir(parents=True)
    stale_file = out_dir / "fontes" / "obsoleto.json"
    stale_file.write_text("[]", encoding="utf-8")

    files = export_all_pages_data(out_dir, db_path)

    # Todos os JSONs sao compactos (sem quebras de linha) e sem arquivos obsoletos.
    assert not stale_file.exists()
    for path in files.values():
        assert "\n" not in path.read_text(encoding="utf-8")

    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    areas = json.loads(files["areas"].read_text(encoding="utf-8"))
    vagas = json.loads(files["vagas"].read_text(encoding="utf-8"))

    assert {v["fonte"]: v["modalidade_declarada"] for v in vagas} == {
        "linkedin": True,
        "jobbol": False,
    }
    assert {a["slug"]: a["endpoint"] for a in areas} == {
        "backend": "/api/areas/backend.json",
        "suporte-tecnico": "/api/areas/suporte-tecnico.json",
    }
    assert {f["slug"] for f in resumo["fontes"]} == {"linkedin", "jobbol"}
    assert {s["slug"] for s in resumo["senioridades"]} == {"junior", "estagio"}

    fontes_idx = json.loads((out_dir / "fontes" / "index.json").read_text(encoding="utf-8"))
    assert {item["slug"] for item in fontes_idx} == {"linkedin", "jobbol"}
    jobbol_vagas = json.loads((out_dir / "fontes" / "jobbol.json").read_text(encoding="utf-8"))
    assert [v["titulo"] for v in jobbol_vagas] == ["Estágio Suporte"]

    remoto_vagas = json.loads((out_dir / "modalidades" / "remoto.json").read_text(encoding="utf-8"))
    assert [v["titulo"] for v in remoto_vagas] == ["Dev Backend Jr"]

    estagio_vagas = json.loads((out_dir / "senioridades" / "estagio.json").read_text(encoding="utf-8"))
    assert [v["titulo"] for v in estagio_vagas] == ["Estágio Suporte"]

    suporte_vagas = json.loads((out_dir / "areas" / "suporte-tecnico.json").read_text(encoding="utf-8"))
    assert [v["titulo"] for v in suporte_vagas] == ["Estágio Suporte"]


def test_exportacao_perfil_hibrido_gera_apenas_4_jsons_e_remove_obsoletos(tmp_path):
    db_path = tmp_path / "hibrido.db"
    init_db(db_path)
    with closing(connect_sqlite(db_path)) as conn, conn:
        _add_vaga(
            conn,
            source="gupy",
            external_id="1",
            title="Dev Python Jr",
            area="Backend",
            published_date=date(2026, 12, 20),
        )

    out_dir = tmp_path / "api_hibrido"
    (out_dir / "fontes").mkdir(parents=True)
    (out_dir / "vagas.json").write_text("[]", encoding="utf-8")
    (out_dir / "fontes" / "gupy.json").write_text("[]", encoding="utf-8")

    files = export_all_pages_data(
        out_dir,
        db_path,
        generated_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
        perfil="hibrido",
    )

    assert set(files) == {"resumo", "areas", "tecnologias", "vagas_recentes"}
    assert not (out_dir / "vagas.json").exists()
    assert not (out_dir / "fontes" / "gupy.json").exists()
    resumo = json.loads(files["resumo"].read_text(encoding="utf-8"))
    areas = json.loads(files["areas"].read_text(encoding="utf-8"))
    assert "/api/v2/vagas" in resumo["metadados"]["endpoints_disponiveis"]
    assert "/api/vagas.json" not in resumo["metadados"]["endpoints_disponiveis"]
    assert areas[0]["endpoint"] == "/api/v2/vagas?area=backend"

