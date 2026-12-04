-- Esquema unico do banco SQLite consolidado (versao 3).
-- Fonte da verdade compartilhada por init_db, import_csv e migrations.

CREATE TABLE IF NOT EXISTS tecnologias (
    id INTEGER PRIMARY KEY,
    nome VARCHAR(80) NOT NULL UNIQUE,
    grupo VARCHAR(40) NOT NULL
);

CREATE TABLE IF NOT EXISTS vagas (
    id INTEGER PRIMARY KEY,
    source VARCHAR(20) NOT NULL,
    external_id VARCHAR(40) NOT NULL,
    title VARCHAR(300) NOT NULL,
    company VARCHAR(200),
    area VARCHAR(40) NOT NULL,
    seniority VARCHAR(20),
    location VARCHAR(200),
    workplace_type VARCHAR(20),
    workplace_declared INTEGER NOT NULL DEFAULT 0,
    published_date DATE,
    url TEXT,
    description TEXT,
    regiao VARCHAR(40),
    polo VARCHAR(60),
    enrich_encerrada INTEGER NOT NULL DEFAULT 0,
    enrichment_status VARCHAR(24) DEFAULT 'pending',
    enrichment_reason TEXT,
    enrichment_attempted_at DATETIME,
    advertisement_status VARCHAR(24) DEFAULT 'unknown',
    area_score FLOAT,
    area_matches TEXT,
    search_term VARCHAR(100),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_vaga_source_external_id UNIQUE (source, external_id)
);

CREATE TABLE IF NOT EXISTS vaga_tecnologia (
    vaga_id INTEGER NOT NULL REFERENCES vagas(id) ON DELETE CASCADE,
    tecnologia_id INTEGER NOT NULL REFERENCES tecnologias(id) ON DELETE CASCADE,
    PRIMARY KEY (vaga_id, tecnologia_id)
);

CREATE TABLE IF NOT EXISTS coleta_execucoes (
    id INTEGER PRIMARY KEY,
    run_key VARCHAR(120) NOT NULL UNIQUE,
    coletada_em DATETIME NOT NULL,
    status VARCHAR(20) NOT NULL,
    escopo_completo BOOLEAN NOT NULL,
    vagas_brutas INTEGER NOT NULL,
    vagas_elegiveis INTEGER NOT NULL,
    requisicoes INTEGER NOT NULL,
    fontes_json TEXT NOT NULL,
    alertas_json TEXT NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS ix_vagas_area ON vagas (area);
CREATE INDEX IF NOT EXISTS ix_vagas_workplace_type ON vagas (workplace_type);
CREATE INDEX IF NOT EXISTS ix_vagas_source ON vagas (source);
CREATE INDEX IF NOT EXISTS ix_vagas_regiao ON vagas (regiao);
CREATE INDEX IF NOT EXISTS ix_vagas_polo ON vagas (polo);
CREATE INDEX IF NOT EXISTS ix_coleta_execucoes_coletada_em ON coleta_execucoes (coletada_em);
