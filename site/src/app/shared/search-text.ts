import type { Vaga } from '../core/api/api.types';

export function normalizeSearchText(value: unknown): string {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

// Termos curtos que quase sempre casam com qualquer campo e só
// atrapalham o E lógico entre os tokens da busca.
export const SEARCH_STOPWORDS = new Set([
  'a',
  'o',
  'e',
  'de',
  'da',
  'do',
  'das',
  'dos',
  'em',
  'na',
  'no',
  'nas',
  'nos',
  'para',
  'com',
  'um',
  'uma',
  'por',
]);

// Prefixo no início de palavra: "suport" acha "suporte", "playw"
// acha "playwright" etc. Permite buscar enquanto se digita.
export function matchWithBoundaryPrefix(haystack: string, needle: string): boolean {
  if (!needle) return false;
  let idx = haystack.indexOf(needle);
  while (idx !== -1) {
    const before = idx === 0 ? '' : haystack[idx - 1];
    if (!/[a-z0-9]/.test(before)) return true;
    idx = haystack.indexOf(needle, idx + 1);
  }
  return false;
}

function withoutSpaces(value: string): string {
  return value.replace(/\s+/g, '');
}

/** Filtro do explorador de vagas: modalidade e busca E-lógica por prefixo. */
export function searchVagas(vagas: readonly Vaga[], query: string, modalidade: string): Vaga[] {
  let items = [...vagas];
  const modFilter = (modalidade || '').trim();
  if (modFilter) {
    items = items.filter((v) => v.modalidade === modFilter);
  }
  const rawQuery = normalizeSearchText(query).trim();
  if (rawQuery) {
    const keywords = rawQuery.split(/\s+/).filter((token) => token && !SEARCH_STOPWORDS.has(token));
    items = items.filter((v) => {
      const tecnologias = Array.isArray(v.tecnologias) ? v.tecnologias : [v.tecnologias];
      const searchableFields = [
        v.titulo,
        v.empresa,
        v.area,
        v.modalidade,
        v.fonte,
        v.localidade,
        v.polo,
        v.regiao,
        ...tecnologias,
      ];
      // Além do prefixo de palavra, tenta casar ignorando espaços:
      // "startbet" encontra "Start Bet", "javascript" encontra
      // "Java Script".
      return keywords.every((kw) =>
        searchableFields.some((value) => {
          const norm = normalizeSearchText(value);
          return (
            matchWithBoundaryPrefix(norm, kw) ||
            matchWithBoundaryPrefix(withoutSpaces(norm), withoutSpaces(kw))
          );
        }),
      );
    });
  }
  return items;
}
