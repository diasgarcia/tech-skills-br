import { describe, expect, it } from 'vitest';
import { ListarVagasMapper } from '../../../src/mapper/vaga/listar-vagas.mapper';
import { criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('ListarVagasMapper', () => {
  it('deve converter VagaEntity no contrato JSON público compatível com o frontend', () => {
    const mapper = new ListarVagasMapper();
    const entidade = criarVagaEntity({
      id: 7,
      publishedDate: '2026-12-20',
      skills: ['Python', 'Docker'],
    });

    const response = mapper.paraResponse(entidade);

    expect(response).toEqual({
      id: 7,
      titulo: entidade.title,
      empresa: entidade.company,
      area: entidade.area,
      senioridade: entidade.seniority,
      localidade: entidade.location,
      polo: entidade.polo,
      regiao: entidade.regiao,
      modalidade: entidade.workplaceType,
      modalidade_declarada: true,
      data_publicacao: '20/12/2026',
      fonte: entidade.source,
      url: entidade.url,
      tecnologias: ['Python', 'Docker'],
    });
    expect(response.tecnologias).not.toBe(entidade.skills);
  });
});
