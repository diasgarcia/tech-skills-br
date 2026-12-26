import { describe, expect, it, vi } from 'vitest';
import { NegocioError } from '../../../src/domain/erro/negocio.error';
import { ListarVagasMapper } from '../../../src/mapper/vaga/listar-vagas.mapper';
import { PaginaVagasMapper } from '../../../src/mapper/vaga/pagina-vagas.mapper';
import type { IVagaRepository } from '../../../src/repository/vaga/vaga.repository';
import { ListarVagasService } from '../../../src/service/vaga/listar-vagas.service';
import { ValidarFiltrosVagaValidator } from '../../../src/service/vaga/validator/validar-filtros-vaga.validator';
import { criarListarVagasRequest, criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('ListarVagasService', () => {
  it('deve validar filtros, consultar repositório e mapear página de vagas', async () => {
    const vaga = criarVagaEntity({ id: 10 });
    const repository = {
      listar: vi.fn().mockResolvedValue({ itens: [vaga], total: 1 }),
    } as unknown as IVagaRepository;
    const validator = new ValidarFiltrosVagaValidator();
    const validarSpy = vi.spyOn(validator, 'validar');
    const mapper = new PaginaVagasMapper(new ListarVagasMapper());
    const service = new ListarVagasService(repository, validator, mapper);
    const request = criarListarVagasRequest({ area: 'backend', page: 1, limit: 20 });

    const response = await service.executar(request);

    expect(validarSpy).toHaveBeenCalledWith(request);
    expect(repository.listar).toHaveBeenCalledWith(request);
    expect(response.paginacao.total).toBe(1);
    expect(response.dados[0]?.id).toBe(10);
  });

  it('deve interromper antes de consultar o repositório quando o validator rejeitar filtros', async () => {
    const repository = {
      listar: vi.fn(),
    } as unknown as IVagaRepository;
    const service = new ListarVagasService(
      repository,
      new ValidarFiltrosVagaValidator(),
      new PaginaVagasMapper(new ListarVagasMapper()),
    );
    const request = criarListarVagasRequest({ de: '2026-12-31', ate: '2026-12-01' });

    await expect(service.executar(request)).rejects.toThrow(NegocioError);
    expect(repository.listar).not.toHaveBeenCalled();
  });
});
