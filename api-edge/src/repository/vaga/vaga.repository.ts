import {
  normalizarSlug,
  parseTecnologiasJson,
  type FiltroBuscaVagas,
  type FiltrosVagas,
  type HealthStatus,
  type OpcaoFiltro,
  type ResultadoPaginadoVagas,
  type VagaEntity,
} from '../../domain/vaga/vaga.entity';

export interface D1ResultLike<T = Record<string, unknown>> {
  results: T[];
}

export interface D1PreparedStatementLike {
  bind(...values: unknown[]): D1PreparedStatementLike;
  all<T = Record<string, unknown>>(): Promise<D1ResultLike<T>>;
  first<T = Record<string, unknown>>(): Promise<T | null>;
}

export interface D1DatabaseLike {
  prepare(query: string): D1PreparedStatementLike;
}

interface VagaRow {
  id: number;
  source: string;
  external_id: string;
  title: string;
  company: string;
  area: string;
  area_slug: string;
  seniority: string;
  seniority_slug: string;
  location: string;
  regiao: string;
  polo: string;
  workplace_type: string;
  workplace_slug: string;
  workplace_declared: number;
  published_date: string;
  url: string;
  skills_json: string;
  updated_at: string;
}

interface CountRow {
  total: number;
}

interface FacetRow {
  valor: string;
  slug?: string;
  vagas: number;
}

interface SyncMetaRow {
  chave: string;
  valor: string;
}

const VAGA_SELECT_COLUMNS = `
  v.id,
  v.source,
  v.external_id,
  v.title,
  v.company,
  v.area,
  v.area_slug,
  v.seniority,
  v.seniority_slug,
  v.location,
  v.regiao,
  v.polo,
  v.workplace_type,
  v.workplace_slug,
  v.workplace_declared,
  v.published_date,
  v.url,
  v.skills_json,
  v.updated_at
`;

export function sanitizarConsultaFts(texto: string): string {
  const tokens = texto
    .trim()
    .split(/\s+/)
    .map((parte) => parte.replace(/["*^:(){}[\]\\]/g, '').trim())
    .filter((parte) => parte.length > 0 && /[a-zA-Z0-9\u00C0-\u024F]/.test(parte));

  return tokens.map((token) => `"${token}"*`).join(' ');
}

function mapearLinhaParaEntidade(row: VagaRow): VagaEntity {
  return {
    id: Number(row.id),
    source: row.source,
    externalId: row.external_id,
    title: row.title,
    company: row.company,
    area: row.area,
    areaSlug: row.area_slug,
    seniority: row.seniority,
    senioritySlug: row.seniority_slug,
    location: row.location,
    regiao: row.regiao,
    polo: row.polo,
    workplaceType: row.workplace_type,
    workplaceSlug: row.workplace_slug,
    workplaceDeclared: Boolean(row.workplace_declared),
    publishedDate: row.published_date,
    url: row.url,
    skills: parseTecnologiasJson(row.skills_json),
    updatedAt: row.updated_at,
  };
}

function mapearFacetas(rows: FacetRow[]): OpcaoFiltro[] {
  return rows
    .filter((row) => row.valor && row.valor.trim() !== '')
    .map((row) => ({
      valor: row.valor,
      ...(row.slug ? { slug: row.slug } : {}),
      vagas: Number(row.vagas),
    }));
}

export interface IVagaRepository {
  listar(filtros: FiltroBuscaVagas): Promise<ResultadoPaginadoVagas>;
  buscarPorId(id: number): Promise<VagaEntity | null>;
  listarFiltros(): Promise<FiltrosVagas>;
  consultarHealth(): Promise<HealthStatus>;
}

export class VagaRepository implements IVagaRepository {
  constructor(private readonly db: D1DatabaseLike) {}

  public async listar(filtros: FiltroBuscaVagas): Promise<ResultadoPaginadoVagas> {
    const clausulas: string[] = [];
    const params: unknown[] = [];

    if (filtros.q) {
      const ftsQuery = sanitizarConsultaFts(filtros.q);
      if (ftsQuery) {
        clausulas.push('v.id IN (SELECT rowid FROM vagas_fts WHERE vagas_fts MATCH ?)');
        params.push(ftsQuery);
      }
    }

    if (filtros.skill) {
      const skillSlug = normalizarSlug(filtros.skill);
      clausulas.push(
        'EXISTS (SELECT 1 FROM vaga_skill vs WHERE vs.vaga_id = v.id AND (vs.skill_slug = ? OR LOWER(vs.skill) = LOWER(?)))',
      );
      params.push(skillSlug, filtros.skill.trim());
    }

    if (filtros.area) {
      const areaSlug = normalizarSlug(filtros.area);
      clausulas.push('(v.area_slug = ? OR LOWER(v.area) = LOWER(?))');
      params.push(areaSlug, filtros.area.trim());
    }

    if (filtros.modalidade) {
      const modalidadeSlug = normalizarSlug(filtros.modalidade);
      clausulas.push('(v.workplace_slug = ? OR LOWER(v.workplace_type) = LOWER(?))');
      params.push(modalidadeSlug, filtros.modalidade.trim());
    }

    if (filtros.senioridade) {
      const senioridadeSlug = normalizarSlug(filtros.senioridade);
      clausulas.push('(v.seniority_slug = ? OR LOWER(v.seniority) = LOWER(?))');
      params.push(senioridadeSlug, filtros.senioridade.trim());
    }

    if (filtros.fonte) {
      clausulas.push('LOWER(v.source) = LOWER(?)');
      params.push(filtros.fonte.trim());
    }

    if (filtros.regiao) {
      clausulas.push('LOWER(v.regiao) = LOWER(?)');
      params.push(filtros.regiao.trim());
    }

    if (filtros.polo) {
      clausulas.push('LOWER(v.polo) = LOWER(?)');
      params.push(filtros.polo.trim());
    }

    if (filtros.de) {
      clausulas.push('v.published_date >= ?');
      params.push(filtros.de.trim());
    }

    if (filtros.ate) {
      clausulas.push('v.published_date <= ?');
      params.push(filtros.ate.trim());
    }

    const whereSql = clausulas.length > 0 ? `WHERE ${clausulas.join(' AND ')}` : '';
    const offset = (filtros.page - 1) * filtros.limit;

    const countRow = await this.db
      .prepare(`SELECT COUNT(*) AS total FROM vagas v ${whereSql}`)
      .bind(...params)
      .first<CountRow>();

    const total = Number(countRow?.total ?? 0);
    if (total === 0) {
      return { itens: [], total: 0 };
    }

    const { results } = await this.db
      .prepare(
        `SELECT ${VAGA_SELECT_COLUMNS}
         FROM vagas v
         ${whereSql}
         ORDER BY v.published_date DESC, v.id DESC
         LIMIT ? OFFSET ?`,
      )
      .bind(...params, filtros.limit, offset)
      .all<VagaRow>();

    return {
      itens: results.map(mapearLinhaParaEntidade),
      total,
    };
  }

  public async buscarPorId(id: number): Promise<VagaEntity | null> {
    const row = await this.db
      .prepare(`SELECT ${VAGA_SELECT_COLUMNS} FROM vagas v WHERE v.id = ?`)
      .bind(id)
      .first<VagaRow>();

    return row ? mapearLinhaParaEntidade(row) : null;
  }

  public async listarFiltros(): Promise<FiltrosVagas> {
    const [areasRes, fontesRes, modalidadesRes, senioridadesRes, regioesRes, polosRes, skillsRes] =
      await Promise.all([
        this.db
          .prepare(
            `SELECT area AS valor, area_slug AS slug, COUNT(*) AS vagas
             FROM vagas
             GROUP BY area, area_slug
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT source AS valor, COUNT(*) AS vagas
             FROM vagas
             GROUP BY source
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT workplace_type AS valor, workplace_slug AS slug, COUNT(*) AS vagas
             FROM vagas
             GROUP BY workplace_type, workplace_slug
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT seniority AS valor, seniority_slug AS slug, COUNT(*) AS vagas
             FROM vagas
             GROUP BY seniority, seniority_slug
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT regiao AS valor, COUNT(*) AS vagas
             FROM vagas
             GROUP BY regiao
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT polo AS valor, COUNT(*) AS vagas
             FROM vagas
             GROUP BY polo
             ORDER BY vagas DESC, valor ASC`,
          )
          .all<FacetRow>(),
        this.db
          .prepare(
            `SELECT skill AS valor, skill_slug AS slug, COUNT(*) AS vagas
             FROM vaga_skill
             GROUP BY skill, skill_slug
             ORDER BY vagas DESC, valor ASC
             LIMIT 50`,
          )
          .all<FacetRow>(),
      ]);

    return {
      areas: mapearFacetas(areasRes.results),
      fontes: mapearFacetas(fontesRes.results),
      modalidades: mapearFacetas(modalidadesRes.results),
      senioridades: mapearFacetas(senioridadesRes.results),
      regioes: mapearFacetas(regioesRes.results),
      polos: mapearFacetas(polosRes.results),
      topSkills: mapearFacetas(skillsRes.results),
    };
  }

  public async consultarHealth(): Promise<HealthStatus> {
    const [metaRes, countRow] = await Promise.all([
      this.db.prepare('SELECT chave, valor FROM sync_meta').all<SyncMetaRow>(),
      this.db.prepare('SELECT COUNT(*) AS total FROM vagas').first<CountRow>(),
    ]);

    const meta = new Map<string, string>();
    for (const row of metaRes.results) {
      meta.set(row.chave, row.valor);
    }

    return {
      status: 'ok',
      totalVagas: Number(countRow?.total ?? 0),
      ultimoSync: meta.get('last_synced_at') ?? null,
      snapshotSha256: meta.get('snapshot_sha256') ?? null,
    };
  }
}
