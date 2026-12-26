import type { ListarVagaResponse } from '../../controller/vaga/dto/response/listar-vaga.response';
import { formatarDataPublicacaoBr, type VagaEntity } from '../../domain/vaga/vaga.entity';

export class ListarVagasMapper {
  public paraResponse(vaga: VagaEntity): ListarVagaResponse {
    return {
      id: vaga.id,
      titulo: vaga.title,
      empresa: vaga.company,
      area: vaga.area,
      senioridade: vaga.seniority,
      localidade: vaga.location,
      polo: vaga.polo,
      regiao: vaga.regiao,
      modalidade: vaga.workplaceType,
      modalidade_declarada: vaga.workplaceDeclared,
      data_publicacao: formatarDataPublicacaoBr(vaga.publishedDate),
      fonte: vaga.source,
      url: vaga.url,
      tecnologias: [...vaga.skills],
    };
  }
}
