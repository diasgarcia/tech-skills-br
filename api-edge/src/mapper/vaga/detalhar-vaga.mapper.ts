import type { DetalharVagaResponse } from '../../controller/vaga/dto/response/detalhar-vaga.response';
import type { VagaEntity } from '../../domain/vaga/vaga.entity';
import { ListarVagasMapper } from './listar-vagas.mapper';

export class DetalharVagaMapper {
  constructor(private readonly listarVagasMapper: ListarVagasMapper) {}

  public paraResponse(vaga: VagaEntity): DetalharVagaResponse {
    return {
      ...this.listarVagasMapper.paraResponse(vaga),
      area_slug: vaga.areaSlug,
      senioridade_slug: vaga.senioritySlug,
      modalidade_slug: vaga.workplaceSlug,
      atualizado_em: vaga.updatedAt,
    };
  }
}
