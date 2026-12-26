-- Migration 0001: tabelas derivadas publicas da API v2 (15 colunas, SEM description)

CREATE TABLE IF NOT EXISTS sync_meta (
  chave TEXT PRIMARY KEY,
  valor TEXT NOT NULL,
  atualizado_em TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vagas (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  external_id TEXT NOT NULL,
  title TEXT NOT NULL,
  company TEXT NOT NULL DEFAULT '',
  area TEXT NOT NULL DEFAULT '',
  area_slug TEXT NOT NULL DEFAULT '',
  seniority TEXT NOT NULL DEFAULT '',
  seniority_slug TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  regiao TEXT NOT NULL DEFAULT '',
  polo TEXT NOT NULL DEFAULT '',
  workplace_type TEXT NOT NULL DEFAULT '',
  workplace_slug TEXT NOT NULL DEFAULT '',
  workplace_declared INTEGER NOT NULL DEFAULT 0,
  published_date TEXT NOT NULL DEFAULT '',
  url TEXT NOT NULL DEFAULT '',
  skills_json TEXT NOT NULL DEFAULT '[]',
  skills_text TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL DEFAULT '',
  UNIQUE(source, external_id)
);

CREATE TABLE IF NOT EXISTS vaga_skill (
  vaga_id INTEGER NOT NULL,
  skill TEXT NOT NULL,
  skill_slug TEXT NOT NULL,
  PRIMARY KEY (vaga_id, skill_slug),
  FOREIGN KEY (vaga_id) REFERENCES vagas(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_vagas_pub_id ON vagas(published_date DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_vagas_area ON vagas(area_slug, published_date DESC);
CREATE INDEX IF NOT EXISTS idx_vagas_workplace ON vagas(workplace_slug, published_date DESC);
CREATE INDEX IF NOT EXISTS idx_vagas_seniority ON vagas(seniority_slug, published_date DESC);
CREATE INDEX IF NOT EXISTS idx_vagas_source ON vagas(source, published_date DESC);
CREATE INDEX IF NOT EXISTS idx_vagas_regiao ON vagas(regiao, published_date DESC);
CREATE INDEX IF NOT EXISTS idx_vaga_skill_slug ON vaga_skill(skill_slug, vaga_id);

CREATE VIRTUAL TABLE IF NOT EXISTS vagas_fts USING fts5(
  title,
  company,
  location,
  skills_text,
  tokenize='unicode61 remove_diacritics 2'
);
