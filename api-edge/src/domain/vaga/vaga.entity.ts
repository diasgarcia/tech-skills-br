export interface VagaEntity {
  id: number;
  source: string;
  externalId: string;
  title: string;
  company: string;
  area: string;
  areaSlug: string;
  seniority: string;
  senioritySlug: string;
  location: string;
  regiao: string;
  polo: string;
  workplaceType: string;
  workplaceSlug: string;
  workplaceDeclared: boolean;
  publishedDate: string;
  url: string;
  skills: string[];
  updatedAt: string;
}

export interface FiltroBuscaVagas {
  q?: string;
  skill?: string;
  area?: string;
  modalidade?: string;
  senioridade?: string;
  fonte?: string;
  regiao?: string;
  polo?: string;
  de?: string;
  ate?: string;
  page: number;
  limit: number;
}

export interface ResultadoPaginadoVagas {
  itens: VagaEntity[];
  total: number;
}

export interface OpcaoFiltro {
  valor: string;
  slug?: string;
  vagas: number;
}

export interface FiltrosVagas {
  areas: OpcaoFiltro[];
  fontes: OpcaoFiltro[];
  modalidades: OpcaoFiltro[];
  senioridades: OpcaoFiltro[];
  regioes: OpcaoFiltro[];
  polos: OpcaoFiltro[];
  topSkills: OpcaoFiltro[];
}

export interface HealthStatus {
  status: 'ok';
  totalVagas: number;
  ultimoSync: string | null;
  snapshotSha256: string | null;
}

export function normalizarSlug(texto: string): string {
  return texto
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

export function parseTecnologiasJson(skillsJson: string | null | undefined): string[] {
  if (!skillsJson) {
    return [];
  }
  try {
    const parsed: unknown = JSON.parse(skillsJson);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter((item): item is string => typeof item === 'string' && item.trim() !== '');
  } catch {
    return [];
  }
}

export function formatarDataPublicacaoBr(dataIso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dataIso.trim());
  if (!match) {
    return dataIso.trim();
  }
  return `${match[3]}/${match[2]}/${match[1]}`;
}
