import { makeVaga } from '../testing/fixtures';
import {
  matchWithBoundaryPrefix,
  normalizeSearchText,
  searchVagas,
  SEARCH_STOPWORDS,
} from './search-text';

describe('search-text', () => {
  it('normaliza busca sem acento e em minúsculas', () => {
    expect(normalizeSearchText('Programação Júnior')).toBe('programacao junior');
    expect(normalizeSearchText(null)).toBe('');
  });

  it('casa prefixo apenas no início de palavra', () => {
    expect(matchWithBoundaryPrefix('suporte tecnico', 'suport')).toBe(true);
    expect(matchWithBoundaryPrefix('suporte tecnico', 'port')).toBe(false);
    expect(matchWithBoundaryPrefix('suporte tecnico', '')).toBe(false);
    expect(SEARCH_STOPWORDS.has('para')).toBe(true);
  });

  it('combina tecnologia, área e modalidade com E lógico', () => {
    const vagas = [
      makeVaga({ id: 1, titulo: 'Desenvolvedor', area: 'Backend', tecnologias: ['Python'] }),
      makeVaga({ id: 2, titulo: 'Desenvolvedor', area: 'Frontend', tecnologias: ['React'] }),
    ];

    const result = searchVagas(vagas, 'python backend', 'Remoto');

    expect(result.map((v) => v.id)).toEqual([1]);
  });

  it('ignora stopwords e casa prefixo sem acento nos campos', () => {
    const vagas = [
      makeVaga({ id: 1, titulo: 'Analista de Suporte Júnior' }),
      makeVaga({ id: 2, titulo: 'Analista de Suporte Pleno' }),
    ];

    const result = searchVagas(vagas, 'de suport', '');

    expect(result).toHaveLength(2);
  });

  it('casa prefixo compartilhado por empresa e cidade', () => {
    const vagas = [
      makeVaga({
        id: 1,
        titulo: 'Analista',
        empresa: 'Americanas',
        localidade: 'Rio de Janeiro, RJ',
      }),
      makeVaga({ id: 2, titulo: 'Suporte', empresa: 'Empresa Local', localidade: 'Americana, SP' }),
      makeVaga({
        id: 3,
        titulo: 'Desenvolvedor',
        empresa: 'Outra Empresa',
        localidade: 'São Paulo, SP',
      }),
    ];

    const result = searchVagas(vagas, 'amer', '');

    expect(result.map((v) => v.id)).toEqual([1, 2]);
  });

  it('casa termos sem espaço entre palavras', () => {
    const vagas = [
      makeVaga({ id: 1, empresa: 'Start Bet' }),
      makeVaga({ id: 2, tecnologias: ['Java Script'] }),
      makeVaga({ id: 3, tecnologias: ['Python'] }),
    ];

    expect(searchVagas(vagas, 'startbet', '').map((v) => v.id)).toEqual([1]);
    expect(searchVagas(vagas, 'javascript', '').map((v) => v.id)).toEqual([2]);
  });

  it('filtra por modalidade exata', () => {
    const vagas = [
      makeVaga({ id: 1, modalidade: 'Remoto' }),
      makeVaga({ id: 2, modalidade: 'Híbrido' }),
    ];

    expect(searchVagas(vagas, '', 'Híbrido').map((v) => v.id)).toEqual([2]);
  });
});
