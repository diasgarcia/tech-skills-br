import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { DatabaseSync, type SQLInputValue } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import type { ListarVagasRequest } from '../../../src/controller/vaga/dto/request/listar-vagas.request';
import { Modalidade } from '../../../src/domain/vaga/enums/modalidade.enum';
import { Senioridade } from '../../../src/domain/vaga/enums/senioridade.enum';
import type { FiltrosVagas, HealthStatus, VagaEntity } from '../../../src/domain/vaga/vaga.entity';
import type {
  D1DatabaseLike,
  D1PreparedStatementLike,
} from '../../../src/repository/vaga/vaga.repository';

const DIRETORIO_ATUAL = dirname(fileURLToPath(import.meta.url));
const MIGRATION_0001_PATH = resolve(
  DIRETORIO_ATUAL,
  '../../../../migrations/d1/0001_criar_tabelas_iniciais.sql',
);

export function criarVagaEntity(override: Partial<VagaEntity> = {}): VagaEntity {
  return {
    id: 1,
    source: 'gupy',
    externalId: 'gupy-1',
    title: 'Desenvolvedor Backend Python Júnior',
    company: 'Acme Tech',
    area: 'Backend',
    areaSlug: 'backend',
    seniority: Senioridade.JUNIOR,
    senioritySlug: 'junior',
    location: 'São Paulo, SP',
    regiao: 'Sudeste',
    polo: 'São Paulo',
    workplaceType: Modalidade.REMOTO,
    workplaceSlug: 'remoto',
    workplaceDeclared: true,
    publishedDate: '2026-12-20',
    url: 'https://empresa.gupy.io/jobs/1',
    skills: ['Python', 'SQL'],
    updatedAt: '2026-12-26 10:00:00',
    ...override,
  };
}

export function criarListarVagasRequest(
  override: Partial<ListarVagasRequest> = {},
): ListarVagasRequest {
  return {
    page: 1,
    limit: 20,
    ...override,
  };
}

export function criarFiltrosVagas(override: Partial<FiltrosVagas> = {}): FiltrosVagas {
  return {
    areas: [{ valor: 'Backend', slug: 'backend', vagas: 10 }],
    fontes: [{ valor: 'gupy', vagas: 10 }],
    modalidades: [{ valor: 'Remoto', slug: 'remoto', vagas: 6 }],
    senioridades: [{ valor: 'Júnior', slug: 'junior', vagas: 4 }],
    regioes: [{ valor: 'Sudeste', vagas: 8 }],
    polos: [{ valor: 'São Paulo', vagas: 7 }],
    topSkills: [{ valor: 'Python', slug: 'python', vagas: 5 }],
    ...override,
  };
}

export function criarHealthStatus(override: Partial<HealthStatus> = {}): HealthStatus {
  return {
    status: 'ok',
    totalVagas: 14901,
    ultimoSync: '2026-12-26T18:59:14Z',
    snapshotSha256: 'abc123',
    ...override,
  };
}

export function criarBancoD1EmMemoria(): { db: D1DatabaseLike; sqlite: DatabaseSync } {
  const sqlite = new DatabaseSync(':memory:');
  const migrationSql = readFileSync(MIGRATION_0001_PATH, 'utf-8');
  sqlite.exec(migrationSql);

  const criarStatement = (query: string, params: unknown[] = []): D1PreparedStatementLike => ({
    bind(...values: unknown[]) {
      return criarStatement(query, values);
    },
    async all<T = Record<string, unknown>>() {
      const stmt = sqlite.prepare(query);
      const results = stmt.all(...(params as SQLInputValue[])) as T[];
      return { results };
    },
    async first<T = Record<string, unknown>>() {
      const stmt = sqlite.prepare(query);
      const row = stmt.get(...(params as SQLInputValue[])) as T | undefined;
      return row ?? null;
    },
  });

  const db: D1DatabaseLike = {
    prepare(query: string) {
      return criarStatement(query);
    },
  };

  return { db, sqlite };
}
