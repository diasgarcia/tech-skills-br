import type { DetalharVagaResponse } from '../../controller/vaga/dto/response/detalhar-vaga.response';
import type { DetalharVagaMapper } from '../../mapper/vaga/detalhar-vaga.mapper';
import type { ValidarVagaExistenteValidatorService } from './validator/validar-vaga-existente.validator.service';

export class DetalharVagaService {
  constructor(
    private readonly validarVagaExistenteValidatorService: ValidarVagaExistenteValidatorService,
    private readonly detalharVagaMapper: DetalharVagaMapper,
  ) {}

  public async executar(id: number): Promise<DetalharVagaResponse> {
    const vaga = await this.validarVagaExistenteValidatorService.validar(id);
    return this.detalharVagaMapper.paraResponse(vaga);
  }
}
