import type { ListarVagasRequest } from '../../controller/vaga/dto/request/listar-vagas.request';
import type { PaginaVagasResponse } from '../../controller/vaga/dto/response/pagina-vagas.response';
import type { PaginaVagasMapper } from '../../mapper/vaga/pagina-vagas.mapper';
import type { IVagaRepository } from '../../repository/vaga/vaga.repository';
import type { ValidarFiltrosVagaValidator } from './validator/validar-filtros-vaga.validator';

export class ListarVagasService {
  constructor(
    private readonly vagaRepository: IVagaRepository,
    private readonly validarFiltrosValidator: ValidarFiltrosVagaValidator,
    private readonly paginaVagasMapper: PaginaVagasMapper,
  ) {}

  public async executar(request: ListarVagasRequest): Promise<PaginaVagasResponse> {
    this.validarFiltrosValidator.validar(request);
    const resultado = await this.vagaRepository.listar(request);
    return this.paginaVagasMapper.paraResponse(resultado, request.page, request.limit);
  }
}
