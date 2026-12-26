export interface ResumoMetadados {
  total_vagas?: number;
  total_empresas?: number;
  periodo?: string | null;
  data_atualizacao?: string;
  gerado_em?: string;
  ultima_coleta?: string | null;
  ultima_coleta_completa?: string | null;
  coleta_parcial?: boolean;
  estado_frescor?: string;
  endpoints_disponiveis?: string[];
}

export interface AreaResumo {
  area: string;
  slug?: string;
  vagas: number;
  percentual: number;
  endpoint?: string;
}

export interface FonteResumo {
  fonte: string;
  slug?: string;
  vagas: number;
  percentual: number;
  endpoint?: string;
}

export interface ModalidadeResumo {
  modalidade: string;
  slug?: string;
  vagas: number;
  percentual: number;
  endpoint?: string;
}

export interface SenioridadeResumo {
  senioridade: string;
  slug?: string;
  vagas: number;
  percentual: number;
  endpoint?: string;
}

export interface RegiaoResumo {
  regiao: string;
  vagas: number;
  percentual: number;
}

export interface PoloResumo {
  polo: string;
  vagas: number;
  percentual: number;
}

export interface HabilidadeResumo {
  nome: string;
  grupo: string;
  vagas: number;
  percentual: number;
}

export interface AreaSkills {
  total_vagas: number;
  vagas_com_tech: number;
  skills: HabilidadeResumo[];
}

export interface HabilidadeEntreAreas {
  nome: string;
  areas: number;
  media_percentual: number;
  total_areas: number;
}

export interface Resumo {
  metadados?: ResumoMetadados;
  areas?: AreaResumo[];
  fontes?: FonteResumo[];
  modalidades?: ModalidadeResumo[];
  senioridades?: SenioridadeResumo[];
  regioes?: RegiaoResumo[];
  polos?: PoloResumo[];
  skills_by_area?: Record<string, AreaSkills>;
  habilidade_entre_areas?: HabilidadeEntreAreas | null;
}

export interface Tecnologia {
  posicao: number;
  nome: string;
  grupo: string;
  vagas: number;
  percentual_total: number;
  percentual_base_tech?: number;
}

export interface Area {
  area: string;
  slug?: string;
  vagas: number;
  percentual: number;
  endpoint?: string;
}

export interface Vaga {
  id?: number;
  titulo?: string | null;
  empresa?: string | null;
  area?: string | null;
  senioridade?: string | null;
  localidade?: string | null;
  polo?: string | null;
  regiao?: string | null;
  modalidade?: string | null;
  modalidade_declarada?: boolean | null;
  data_publicacao?: string | null;
  fonte?: string | null;
  url?: string | null;
  tecnologias?: string[] | null;
}

export interface VagasV2Query {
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
  page?: number;
  limit?: number;
}

export interface PaginacaoVagasV2 {
  pagina: number;
  limite: number;
  total: number;
  total_paginas: number;
  tem_proxima: boolean;
}

export interface PaginaVagasV2 {
  dados: Vaga[];
  paginacao: PaginacaoVagasV2;
}
