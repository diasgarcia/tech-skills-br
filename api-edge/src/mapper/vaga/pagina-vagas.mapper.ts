import type { PaginaVagasResponse } from '../../controller/vaga/dto/response/pagina-vagas.response';
import type { ResultadoPaginadoVagas } from '../../domain/vaga/vaga.entity';
import { ListarVagasMapper } from './listar-vagas.mapper';

export class PaginaVagasMapper {
  constructor(private readonly listarVagasMapper: ListarVagasMapper) {}

  public paraResponse(
    resultado: ResultadoPaginadoVagas,
    pagina: number,
    limite: number,
  ): PaginaVagasResponse {
    const totalPaginas = resultado.total === 0 ? 0 : Math.ceil(resultado.total / limite);

    return {
      dados: resultado.itens.map((vaga) => this.listarVagasMapper.paraResponse(vaga)),
      paginacao: {
        pagina,
        limite,
        total: resultado.total,
        total_paginas: totalPaginas,
        tem_proxima: pagina < totalPaginas,
      },
    };
  }
}
