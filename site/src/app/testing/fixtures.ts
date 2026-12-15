import type { Area, AreaSkills, Resumo, Tecnologia, Vaga } from '../core/api/api.types';

export function makeResumo(overrides: Partial<Resumo> = {}): Resumo {
  return {
    metadados: {
      total_vagas: 10,
      total_empresas: 5,
      periodo: '01/01/2026 a 09/12/2026',
      ultima_coleta: '2026-12-09T22:16:00+00:00',
      coleta_parcial: false,
      estado_frescor: 'em_dia',
    },
    areas: [],
    fontes: [],
    modalidades: [],
    senioridades: [],
    regioes: [],
    polos: [],
    skills_by_area: {},
    habilidade_entre_areas: null,
    ...overrides,
  };
}

export function makeTecnologia(overrides: Partial<Tecnologia> = {}): Tecnologia {
  return {
    posicao: 1,
    nome: 'Python',
    grupo: 'linguagens',
    vagas: 10,
    percentual_total: 10,
    percentual_base_tech: 20,
    ...overrides,
  };
}

export function makeArea(overrides: Partial<Area> = {}): Area {
  return {
    area: 'Backend',
    vagas: 10,
    percentual: 50,
    ...overrides,
  };
}

export function makeAreaSkills(overrides: Partial<AreaSkills> = {}): AreaSkills {
  return {
    total_vagas: 10,
    vagas_com_tech: 8,
    skills: [],
    ...overrides,
  };
}

export function makeVaga(overrides: Partial<Vaga> = {}): Vaga {
  return {
    id: 1,
    titulo: 'Vaga',
    empresa: 'Empresa',
    area: 'Backend',
    senioridade: 'Júnior',
    localidade: 'São Paulo, SP',
    polo: 'São Paulo',
    regiao: 'Sudeste',
    modalidade: 'Remoto',
    modalidade_declarada: true,
    data_publicacao: '01/12/2026',
    fonte: 'jobbol',
    url: 'https://example.test/vaga',
    tecnologias: ['Python'],
    ...overrides,
  };
}
