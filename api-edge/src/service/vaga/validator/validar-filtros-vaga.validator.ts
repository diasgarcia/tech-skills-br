import { NegocioError } from '../../../domain/erro/negocio.error';
import type { FiltroBuscaVagas } from '../../../domain/vaga/vaga.entity';

const DATA_ISO_REGEX = /^(\d{4})-(\d{2})-(\d{2})$/;

function ehDataIsoValida(valor: string): boolean {
  const match = DATA_ISO_REGEX.exec(valor);
  if (!match) {
    return false;
  }

  const ano = Number(match[1]);
  const mes = Number(match[2]);
  const dia = Number(match[3]);
  const data = new Date(Date.UTC(ano, mes - 1, dia));

  return (
    data.getUTCFullYear() === ano && data.getUTCMonth() === mes - 1 && data.getUTCDate() === dia
  );
}

export class ValidarFiltrosVagaValidator {
  public validar(filtros: FiltroBuscaVagas): void {
    const detalhes: Record<string, string> = {};

    if (filtros.de && !ehDataIsoValida(filtros.de)) {
      detalhes.de = 'Informe uma data válida no formato YYYY-MM-DD.';
    }

    if (filtros.ate && !ehDataIsoValida(filtros.ate)) {
      detalhes.ate = 'Informe uma data válida no formato YYYY-MM-DD.';
    }

    if (Object.keys(detalhes).length > 0) {
      throw new NegocioError('Intervalo de datas inválido.', detalhes);
    }

    if (filtros.de && filtros.ate && filtros.de > filtros.ate) {
      throw new NegocioError('A data inicial não pode ser posterior à data final.', {
        de: 'Deve ser menor ou igual à data final.',
        ate: 'Deve ser maior ou igual à data inicial.',
      });
    }
  }
}
