import { describe, expect, it } from 'vitest';
import { ListarVagasMapper } from '../../../src/mapper/vaga/listar-vagas.mapper';
import { PaginaVagasMapper } from '../../../src/mapper/vaga/pagina-vagas.mapper';
import { criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('PaginaVagasMapper', () => {
  const mapper = new PaginaVagasMapper(new ListarVagasMapper());

  it('deve calcular metadados de paginação quando houver próxima página', () => {
    const resultado = { itens: [criarVagaEntity({ id: 1 })], total: 45 };

    const pagina = mapper.paraResponse(resultado, 1, 20);

    expect(pagina.dados).toHaveLength(1);
    expect(pagina.paginacao).toEqual({
      pagina: 1,
      limite: 20,
      total: 45,
      total_paginas: 3,
      tem_proxima: true,
    });
  });

  it('deve sinalizar tem_proxima como false na última página e quando total for zero', () => {
    const ultimaPagina = mapper.paraResponse({ itens: [criarVagaEntity()], total: 40 }, 2, 20);
    const vazia = mapper.paraResponse({ itens: [], total: 0 }, 1, 20);

    expect(ultimaPagina.paginacao.tem_proxima).toBe(false);
    expect(ultimaPagina.paginacao.total_paginas).toBe(2);
    expect(vazia.dados).toEqual([]);
    expect(vazia.paginacao).toEqual({
      pagina: 1,
      limite: 20,
      total: 0,
      total_paginas: 0,
      tem_proxima: false,
    });
  });
});
