import { describe, expect, it } from 'vitest';
import { ListarFiltrosMapper } from '../../../src/mapper/vaga/listar-filtros.mapper';
import { criarFiltrosVagas } from '../../factory/vaga/vaga.factory';

describe('ListarFiltrosMapper', () => {
  it('deve mapear facetas do domínio para o DTO de resposta em snake_case', () => {
    const mapper = new ListarFiltrosMapper();
    const filtros = criarFiltrosVagas();

    const response = mapper.paraResponse(filtros);

    expect(response).toEqual({
      areas: filtros.areas,
      fontes: filtros.fontes,
      modalidades: filtros.modalidades,
      senioridades: filtros.senioridades,
      regioes: filtros.regioes,
      polos: filtros.polos,
      top_skills: filtros.topSkills,
    });
  });
});
