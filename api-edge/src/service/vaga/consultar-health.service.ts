import type { HealthResponse } from '../../controller/vaga/dto/response/health.response';
import type { ConsultarHealthMapper } from '../../mapper/vaga/consultar-health.mapper';
import type { IVagaRepository } from '../../repository/vaga/vaga.repository';

export class ConsultarHealthService {
  constructor(
    private readonly vagaRepository: IVagaRepository,
    private readonly consultarHealthMapper: ConsultarHealthMapper,
  ) {}

  public async executar(): Promise<HealthResponse> {
    const health = await this.vagaRepository.consultarHealth();
    return this.consultarHealthMapper.paraResponse(health);
  }
}
