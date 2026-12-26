import { describe, expect, it, vi } from 'vitest';
import { RecursoNaoEncontradoError } from '../../../src/domain/erro/recurso-nao-encontrado.error';
import { DetalharVagaMapper } from '../../../src/mapper/vaga/detalhar-vaga.mapper';
import { ListarVagasMapper } from '../../../src/mapper/vaga/listar-vagas.mapper';
import { DetalharVagaService } from '../../../src/service/vaga/detalhar-vaga.service';
import type { ValidarVagaExistenteValidatorService } from '../../../src/service/vaga/validator/validar-vaga-existente.validator.service';
import { criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('DetalharVagaService', () => {
  it('deve validar existência da vaga e retornar detalhamento mapeado', async () => {
    const vaga = criarVagaEntity({ id: 55 });
    const validatorService = {
      validar: vi.fn().mockResolvedValue(vaga),
    } as unknown as ValidarVagaExistenteValidatorService;
    const service = new DetalharVagaService(
      validatorService,
      new DetalharVagaMapper(new ListarVagasMapper()),
    );

    const response = await service.executar(55);

    expect(validatorService.validar).toHaveBeenCalledWith(55);
    expect(response.id).toBe(55);
    expect(response.area_slug).toBe('backend');
  });

  it('deve propagar RecursoNaoEncontradoError quando a vaga não existir', async () => {
    const validatorService = {
      validar: vi.fn().mockRejectedValue(new RecursoNaoEncontradoError('Vaga não encontrada.')),
    } as unknown as ValidarVagaExistenteValidatorService;
    const service = new DetalharVagaService(
      validatorService,
      new DetalharVagaMapper(new ListarVagasMapper()),
    );

    await expect(service.executar(999)).rejects.toThrow(RecursoNaoEncontradoError);
  });
});
