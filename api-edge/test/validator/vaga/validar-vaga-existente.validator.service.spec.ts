import { describe, expect, it, vi } from 'vitest';
import { RecursoNaoEncontradoError } from '../../../src/domain/erro/recurso-nao-encontrado.error';
import type { IVagaRepository } from '../../../src/repository/vaga/vaga.repository';
import { ValidarVagaExistenteValidatorService } from '../../../src/service/vaga/validator/validar-vaga-existente.validator.service';
import { criarVagaEntity } from '../../factory/vaga/vaga.factory';

describe('ValidarVagaExistenteValidatorService', () => {
  it('deve retornar a entidade quando a vaga existir no repositório', async () => {
    const vagaEsperada = criarVagaEntity({ id: 42 });
    const repository = {
      buscarPorId: vi.fn().mockResolvedValue(vagaEsperada),
    } as unknown as IVagaRepository;
    const validatorService = new ValidarVagaExistenteValidatorService(repository);

    const resultado = await validatorService.validar(42);

    expect(resultado).toEqual(vagaEsperada);
    expect(repository.buscarPorId).toHaveBeenCalledWith(42);
  });

  it('deve lançar RecursoNaoEncontradoError quando a vaga não existir', async () => {
    const repository = {
      buscarPorId: vi.fn().mockResolvedValue(null),
    } as unknown as IVagaRepository;
    const validatorService = new ValidarVagaExistenteValidatorService(repository);

    await expect(validatorService.validar(999)).rejects.toThrow(RecursoNaoEncontradoError);
    await expect(validatorService.validar(999)).rejects.toThrow(
      'Vaga com identificador 999 não encontrada.',
    );
  });
});
