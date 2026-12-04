"""Testes do enriquecedor de descricoes do LinkedIn."""

from contextlib import closing
import sqlite3

import pytest

from storage.database import init_db
from scraper.classifier import default_classifier
from scripts.enrich_descriptions import QUERY_PENDENTES, enrich_linkedin_jobs


def test_query_pendentes_ignora_a_janela_de_dias():
    # Vaga antiga e ainda viva no LinkedIn nao pode ficar sem descricao
    # para sempre: a janela de 30 dias foi removida (404 marca como
    # encerrada, entao retentar nao e infinito).
    with closing(sqlite3.connect(":memory:")) as conn:
        c = conn.cursor()
        c.execute(
            """CREATE TABLE vagas (
                id INTEGER PRIMARY KEY, source TEXT, external_id TEXT,
                title TEXT, url TEXT, location TEXT, workplace_type TEXT,
                workplace_declared INTEGER NOT NULL DEFAULT 0,
                description TEXT, enrich_encerrada INTEGER DEFAULT 0,
                published_date TEXT)"""
        )
        c.executemany(
            "INSERT INTO vagas (id, source, external_id, title, description, enrich_encerrada, published_date) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1, "linkedin", "e1", "t", None, 0, "2026-04-23"),   # antiga, sem desc -> pendente
                (2, "linkedin", "e2", "t", "x" * 500, 0, "2026-04-23"),  # 500 chars reais -> completa, fora
                (3, "linkedin", "e3", "t", "x" * 20, 0, "2026-04-23"),   # antiga, curta -> pendente
                (4, "linkedin", "e4", "t", "x" * 800, 0, "2026-08-01"),  # completa -> fora
                (5, "linkedin", "e5", "t", None, 1, "2026-04-23"),       # encerrada -> fora
                (6, "gupy", "e6", "t", None, 0, "2026-04-23"),           # outra fonte -> fora
            ],
        )

        ids = {r[0] for r in c.execute(QUERY_PENDENTES)}

        assert ids == {1, 3}


def test_descricao_enriquecida_confirma_contexto_fora_de_ti():
    classifier = default_classifier()

    result = classifier.is_tech(
        "Auxiliar de Tecnologia da Informação",
        "Oportunidade administrativa com conhecimento de legislação marítima.",
    )

    assert result is False


def test_enriquecimento_prioriza_nunca_tentadas_e_rotaciona_falhas_anteriores(tmp_path, monkeypatch):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.executemany(
            """
            INSERT INTO vagas (
                id, source, external_id, title, area, description,
                enrich_encerrada, enrichment_attempted_at
            ) VALUES (?, 'linkedin', ?, ?, 'Backend', '', 0, ?)
            """,
            [
                (1, "falha-recente", "Dev Jr 1", "2026-12-03 18:00:00"),
                (2, "falha-antiga", "Dev Jr 2", "2026-12-01 09:00:00"),
                (3, "nova-antiga", "Dev Jr 3", None),
                (4, "nova-mais-recente", "Dev Jr 4", None),
            ],
        )
        conn.commit()

    order: list[str] = []
    seen_delays: list[float] = []

    class FakeResponse:
        def __init__(self, text):
            self.text = text

    class FakeSession:
        def __init__(self, *args, delay_seconds=1.0, **kwargs):
            seen_delays.append(delay_seconds)
            self.last_status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            order.append(url.rsplit("/", 1)[-1])
            return FakeResponse(
                '<div class="show-more-less-html__markup">'
                "Vaga para Desenvolvedor Backend Junior com Python e SQL em equipe de tecnologia."
                "</div>"
            )

    monkeypatch.setattr("scripts.enrich_descriptions.PoliteSession", FakeSession)

    summary = enrich_linkedin_jobs(limit=3, max_workers=1, db_path=db_path, delay_seconds=2.5)

    assert summary.selected == 3
    assert summary.enriched == 3
    assert order == ["nova-mais-recente", "nova-antiga", "falha-antiga"]
    assert seen_delays == [2.5]

    with pytest.raises(ValueError, match="delay"):
        enrich_linkedin_jobs(db_path=db_path, delay_seconds=-1.0)
