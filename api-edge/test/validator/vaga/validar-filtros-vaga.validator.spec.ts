import { describe, expect, it } from 'vitest';
import { NegocioError } from '../../../src/domain/erro/negocio.error';
import { ValidarFiltrosVagaValidator } from '../../../src/service/vaga/validator/validar-filtros-vaga.validator';
import { criarListarVagasRequest } from '../../factory/vaga/vaga.factory';

describe('ValidarFiltrosVagaValidator', () => {
  const validator = new ValidarFiltrosVagaValidator();

  it('deve aceitar filtros sem intervalo de datas', () => {
    const request = criarListarVagasRequest({ q: 'python' });

    expect(() => validator.validar(request)).not.toThrow();
  });

  it('deve aceitar intervalo de datas válido incluindo datas iguais', () => {
    const request = criarListarVagasRequest({ de: '2026-12-01', ate: '2026-12-01' });

    expect(() => validator.validar(request)).not.toThrow();
  });

  it('deve lançar NegocioError quando a data inicial estiver em formato inválido', () => {
    const request = criarListarVagasRequest({ de: '01/12/2026' });

    expect(() => validator.validar(request)).toThrow(NegocioError);
    try {
      validator.validar(request);
    } catch (erro) {
      expect(erro).toBeInstanceOf(NegocioError);
      expect((erro as NegocioError).detalhes).toEqual({
        de: 'Informe uma data válida no formato YYYY-MM-DD.',
      });
    }
  });

  it('deve lançar NegocioError quando a data final for inexistente no calendário', () => {
    const request = criarListarVagasRequest({ ate: '2026-02-31' });

    expect(() => validator.validar(request)).toThrow(NegocioError);
    try {
      validator.validar(request);
    } catch (erro) {
      expect(erro).toBeInstanceOf(NegocioError);
      expect((erro as NegocioError).detalhes).toEqual({
        ate: 'Informe uma data válida no formato YYYY-MM-DD.',
      });
    }
  });

  it('deve lançar NegocioError quando a data inicial for posterior à data final', () => {
    const request = criarListarVagasRequest({ de: '2026-12-31', ate: '2026-12-01' });

    expect(() => validator.validar(request)).toThrow(
      'A data inicial não pode ser posterior à data final.',
    );
  });
});
