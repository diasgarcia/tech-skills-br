import type { Vaga } from '../../../core/api/api.types';
import { normalizeSearchText } from '../../../shared/search-text';

export interface JobLocationDisplay {
  place: string;
  mode: string;
}

export function displayJobLocation(vaga: Vaga): JobLocationDisplay {
  // Preserva a localidade, inclusive Brasil quando a abrangência é nacional.
  // Usa o polo somente quando o anúncio não informou o local.
  const locNorm = normalizeSearchText(vaga.localidade || '');
  const localidade = locNorm && locNorm !== 'nao informado' ? (vaga.localidade ?? '') : '';
  const polo = localidade || vaga.polo || '';
  const modalidade = vaga.modalidade || '';
  const exibePolo = Boolean(polo && polo.toLowerCase() !== modalidade.toLowerCase());
  return { place: exibePolo ? polo : '', mode: modalidade };
}
