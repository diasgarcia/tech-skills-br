import type { FiltrosVagasResponse } from '../../controller/vaga/dto/response/filtros-vagas.response';
import type { FiltrosVagas } from '../../domain/vaga/vaga.entity';

export class ListarFiltrosMapper {
  public paraResponse(filtros: FiltrosVagas): FiltrosVagasResponse {
    return {
      areas: filtros.areas,
      fontes: filtros.fontes,
      modalidades: filtros.modalidades,
      senioridades: filtros.senioridades,
      regioes: filtros.regioes,
      polos: filtros.polos,
      top_skills: filtros.topSkills,
    };
  }
}
