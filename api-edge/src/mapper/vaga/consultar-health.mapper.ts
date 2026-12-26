import type { HealthResponse } from '../../controller/vaga/dto/response/health.response';
import type { HealthStatus } from '../../domain/vaga/vaga.entity';

export class ConsultarHealthMapper {
  public paraResponse(health: HealthStatus): HealthResponse {
    return {
      status: health.status,
      total_vagas: health.totalVagas,
      ultimo_sync: health.ultimoSync,
      snapshot_sha256: health.snapshotSha256,
    };
  }
}
