import { RecursoNaoEncontradoError } from '../../../domain/erro/recurso-nao-encontrado.error';
import type { VagaEntity } from '../../../domain/vaga/vaga.entity';
import type { IVagaRepository } from '../../../repository/vaga/vaga.repository';

export class ValidarVagaExistenteValidatorService {
  constructor(private readonly vagaRepository: IVagaRepository) {}

  public async validar(id: number): Promise<VagaEntity> {
    const vaga = await this.vagaRepository.buscarPorId(id);
    if (!vaga) {
      throw new RecursoNaoEncontradoError(`Vaga com identificador ${id} não encontrada.`);
    }
    return vaga;
  }
}
