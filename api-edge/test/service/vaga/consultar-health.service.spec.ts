import { describe, expect, it, vi } from 'vitest';
import { ConsultarHealthMapper } from '../../../src/mapper/vaga/consultar-health.mapper';
import type { IVagaRepository } from '../../../src/repository/vaga/vaga.repository';
import { ConsultarHealthService } from '../../../src/service/vaga/consultar-health.service';
import { criarHealthStatus } from '../../factory/vaga/vaga.factory';

describe('ConsultarHealthService', () => {
  it('deve consultar o status de saúde do banco e retornar DTO formatado', async () => {
    const health = criarHealthStatus({ totalVagas: 14901 });
    const repository = {
      consultarHealth: vi.fn().mockResolvedValue(health),
    } as unknown as IVagaRepository;
    const service = new ConsultarHealthService(repository, new ConsultarHealthMapper());

    const response = await service.executar();

    expect(repository.consultarHealth).toHaveBeenCalledTimes(1);
    expect(response).toEqual({
      status: 'ok',
      total_vagas: 14901,
      ultimo_sync: health.ultimoSync,
      snapshot_sha256: health.snapshotSha256,
    });
  });
});
