import { describe, expect, it } from 'vitest';
import { ConsultarHealthMapper } from '../../../src/mapper/vaga/consultar-health.mapper';
import { criarHealthStatus } from '../../factory/vaga/vaga.factory';

describe('ConsultarHealthMapper', () => {
  it('deve converter HealthStatus para HealthResponse', () => {
    const mapper = new ConsultarHealthMapper();
    const health = criarHealthStatus({
      totalVagas: 15000,
      ultimoSync: '2026-12-26T20:00:00Z',
      snapshotSha256: null,
    });

    const response = mapper.paraResponse(health);

    expect(response).toEqual({
      status: 'ok',
      total_vagas: 15000,
      ultimo_sync: '2026-12-26T20:00:00Z',
      snapshot_sha256: null,
    });
  });
});
