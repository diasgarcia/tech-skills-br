import { describe, expect, it } from 'vitest';
import { DetalharVagaMapper } from '../../../src/mapper/vaga/detalhar-vaga.mapper';
import { ListarVagasMapper } from '../../../src/mapper/vaga/listar-vagas.mapper';
import { criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('DetalharVagaMapper', () => {
  it('deve incluir slugs e atualizado_em no detalhamento da vaga', () => {
    const mapper = new DetalharVagaMapper(new ListarVagasMapper());
    const entidade = criarVagaEntity({
      id: 15,
      areaSlug: 'data',
      senioritySlug: 'estagio',
      workplaceSlug: 'hibrido',
      updatedAt: '2026-12-26 15:00:00',
    });

    const response = mapper.paraResponse(entidade);

    expect(response.id).toBe(15);
    expect(response.area_slug).toBe('data');
    expect(response.senioridade_slug).toBe('estagio');
    expect(response.modalidade_slug).toBe('hibrido');
    expect(response.atualizado_em).toBe('2026-12-26 15:00:00');
  });
});
