import { describe, expect, it, vi } from 'vitest';
import { ListarFiltrosMapper } from '../../../src/mapper/vaga/listar-filtros.mapper';
import type { IVagaRepository } from '../../../src/repository/vaga/vaga.repository';
import { ListarFiltrosService } from '../../../src/service/vaga/listar-filtros.service';
import { criarFiltrosVagas } from '../../factory/vaga/vaga.factory';

describe('ListarFiltrosService', () => {
  it('deve retornar as facetas agregadas a partir do repositório', async () => {
    const filtros = criarFiltrosVagas();
    const repository = {
      listarFiltros: vi.fn().mockResolvedValue(filtros),
    } as unknown as IVagaRepository;
    const service = new ListarFiltrosService(repository, new ListarFiltrosMapper());

    const response = await service.executar();

    expect(repository.listarFiltros).toHaveBeenCalledTimes(1);
    expect(response.areas).toEqual(filtros.areas);
    expect(response.top_skills).toEqual(filtros.topSkills);
  });
});
