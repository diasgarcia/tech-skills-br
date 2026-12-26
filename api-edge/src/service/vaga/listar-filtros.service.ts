import type { FiltrosVagasResponse } from '../../controller/vaga/dto/response/filtros-vagas.response';
import type { ListarFiltrosMapper } from '../../mapper/vaga/listar-filtros.mapper';
import type { IVagaRepository } from '../../repository/vaga/vaga.repository';

export class ListarFiltrosService {
  constructor(
    private readonly vagaRepository: IVagaRepository,
    private readonly listarFiltrosMapper: ListarFiltrosMapper,
  ) {}

  public async executar(): Promise<FiltrosVagasResponse> {
    const filtros = await this.vagaRepository.listarFiltros();
    return this.listarFiltrosMapper.paraResponse(filtros);
  }
}
