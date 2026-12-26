import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { criarApp } from '../../../src/config/app.config';
import {
  sanitizarConsultaFts,
  VagaRepository,
  type D1DatabaseLike,
} from '../../../src/repository/vaga/vaga.repository';
import { criarBancoD1EmMemoria } from '../../factory/vaga/vaga.factory';

describe('VagaRepository (SQLite em memória + FTS5)', () => {
  let db: D1DatabaseLike;
  let sqlite: ReturnType<typeof criarBancoD1EmMemoria>['sqlite'];
  let repository: VagaRepository;

  beforeEach(() => {
    const ambiente = criarBancoD1EmMemoria();
    db = ambiente.db;
    sqlite = ambiente.sqlite;
    repository = new VagaRepository(db);

    sqlite.exec(`
      INSERT INTO vagas (
        id, source, external_id, title, company, area, area_slug,
        seniority, seniority_slug, location, regiao, polo,
        workplace_type, workplace_slug, workplace_declared,
        published_date, url, skills_json, skills_text, updated_at
      ) VALUES
        (1, 'gupy', 'g1', 'Desenvolvedor Backend Python Júnior', 'Acme Tech',
         'Backend', 'backend', 'Júnior', 'junior', 'São Paulo, SP', 'Sudeste', 'São Paulo',
         'Remoto', 'remoto', 1, '2026-12-20', 'https://empresa.gupy.io/jobs/1',
         '["Python","SQL","Docker"]', 'Python SQL Docker', '2026-12-26 10:00:00'),
        (2, 'linkedin', 'l2', 'Estágio em Ciência de Dados', 'Beta Dados',
         'Data', 'data', 'Estágio', 'estagio', 'Curitiba, PR', 'Sul', 'Curitiba',
         'Híbrido', 'hibrido', 1, '2026-12-22', 'https://linkedin.com/jobs/view/2',
         '["Python","Power BI"]', 'Python Power BI', '2026-12-26 12:00:00'),
        (3, 'trampos', 't3', 'Pessoa Desenvolvedora Front-end React', 'Gamma Studio',
         'Frontend', 'frontend', 'Pleno', 'pleno', 'Recife, PE', 'Nordeste', 'Recife',
         'Presencial', 'presencial', 0, '2026-11-15', 'https://trampos.co/oportunidades/3',
         '["React","TypeScript"]', 'React TypeScript', '2026-12-20 09:00:00');

      INSERT INTO vaga_skill (vaga_id, skill, skill_slug) VALUES
        (1, 'Python', 'python'),
        (1, 'SQL', 'sql'),
        (1, 'Docker', 'docker'),
        (2, 'Python', 'python'),
        (2, 'Power BI', 'power-bi'),
        (3, 'React', 'react'),
        (3, 'TypeScript', 'typescript');

      INSERT INTO vagas_fts (rowid, title, company, location, skills_text) VALUES
        (1, 'Desenvolvedor Backend Python Júnior', 'Acme Tech', 'São Paulo, SP', 'Python SQL Docker'),
        (2, 'Estágio em Ciência de Dados', 'Beta Dados', 'Curitiba, PR', 'Python Power BI'),
        (3, 'Pessoa Desenvolvedora Front-end React', 'Gamma Studio', 'Recife, PE', 'React TypeScript');

      INSERT INTO sync_meta (chave, valor, atualizado_em) VALUES
        ('last_synced_at', '2026-12-26T18:59:14Z', '2026-12-26T18:59:14Z'),
        ('snapshot_sha256', 'sha256-exemplo', '2026-12-26T18:59:14Z');
    `);
  });

  afterEach(() => {
    sqlite.close();
  });

  it('deve sanitizar consultas FTS5 com pontuação e caracteres especiais sem quebrar SQL', () => {
    expect(sanitizarConsultaFts('python "remoto" * (sp)')).toBe('"python"* "remoto"* "sp"*');
    expect(sanitizarConsultaFts('   *** ""  ')).toBe('');
  });

  it('deve listar vagas ordenadas por data de publicação decrescente com paginação', async () => {
    const pagina1 = await repository.listar({ page: 1, limit: 2 });
    const pagina2 = await repository.listar({ page: 2, limit: 2 });

    expect(pagina1.total).toBe(3);
    expect(pagina1.itens.map((v) => v.id)).toEqual([2, 1]);
    expect(pagina2.itens.map((v) => v.id)).toEqual([3]);
  });

  it('deve combinar busca FTS5 sem acento com filtros de skill, área, modalidade, senioridade, fonte, região, polo e datas', async () => {
    const porFtsSemAcento = await repository.listar({ q: 'ciencia dados', page: 1, limit: 20 });
    const porSkill = await repository.listar({ skill: 'Power BI', page: 1, limit: 20 });
    const combinados = await repository.listar({
      q: 'python',
      skill: 'docker',
      area: 'Backend',
      modalidade: 'remoto',
      senioridade: 'Júnior',
      fonte: 'gupy',
      regiao: 'Sudeste',
      polo: 'São Paulo',
      de: '2026-12-01',
      ate: '2026-12-31',
      page: 1,
      limit: 20,
    });
    const semResultados = await repository.listar({ q: 'rust cobol', page: 1, limit: 20 });

    expect(porFtsSemAcento.itens.map((v) => v.id)).toEqual([2]);
    expect(porSkill.itens.map((v) => v.id)).toEqual([2]);
    expect(combinados.total).toBe(1);
    expect(combinados.itens[0]?.id).toBe(1);
    expect(semResultados).toEqual({ itens: [], total: 0 });
  });

  it('deve buscar vaga por id existente e retornar null quando inexistente', async () => {
    const encontrada = await repository.buscarPorId(1);
    const ausente = await repository.buscarPorId(9999);

    expect(encontrada?.title).toBe('Desenvolvedor Backend Python Júnior');
    expect(encontrada?.skills).toEqual(['Python', 'SQL', 'Docker']);
    expect(ausente).toBeNull();
  });

  it('deve listar facetas agregadas e health com metadados de sync_meta', async () => {
    const filtros = await repository.listarFiltros();
    const health = await repository.consultarHealth();

    expect(filtros.areas).toHaveLength(3);
    expect(filtros.topSkills[0]).toEqual({ valor: 'Python', slug: 'python', vagas: 2 });
    expect(health).toEqual({
      status: 'ok',
      totalVagas: 3,
      ultimoSync: '2026-12-26T18:59:14Z',
      snapshotSha256: 'sha256-exemplo',
    });
  });

  it('deve servir endpoints HTTP da API v2, OpenAPI, Swagger UI, CORS, Cache-Control e erros 400/404', async () => {
    const app = criarApp(db);

    const resVagas = await app.request(
      '/api/v2/vagas?skill=python&modalidade=remoto&page=1&limit=10',
    );
    const bodyVagas = (await resVagas.json()) as {
      dados: Array<{ id: number; data_publicacao: string }>;
      paginacao: { total: number };
    };

    const resDetalhe = await app.request('/api/v2/vagas/1');
    const res404 = await app.request('/api/v2/vagas/9999');
    const res400 = await app.request('/api/v2/vagas?de=2026-12-31&ate=2026-12-01');
    const resZod400 = await app.request('/api/v2/vagas?limit=999');
    const resFiltros = await app.request('/api/v2/filtros');
    const resHealth = await app.request('/api/v2/health');
    const resOpenApi = await app.request('/api/v2/openapi.json');
    const resDocs = await app.request('/api/v2/docs');

    expect(resVagas.status).toBe(200);
    expect(resVagas.headers.get('access-control-allow-origin')).toBe('*');
    expect(resVagas.headers.get('cache-control')).toBe('public, max-age=300, s-maxage=300');
    expect(bodyVagas.paginacao.total).toBe(1);
    expect(bodyVagas.dados[0]).toMatchObject({ id: 1, data_publicacao: '20/12/2026' });

    expect(resDetalhe.status).toBe(200);
    expect(res404.status).toBe(404);
    expect(res400.status).toBe(400);
    expect(resZod400.status).toBe(400);
    expect(resFiltros.status).toBe(200);
    expect(resHealth.status).toBe(200);
    expect(resHealth.headers.get('cache-control')).toBe('public, max-age=60, s-maxage=60');
    expect(resOpenApi.status).toBe(200);
    expect(resDocs.status).toBe(200);
  });
});
