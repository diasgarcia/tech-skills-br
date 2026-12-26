import type { Context } from 'hono';
import { describe, expect, it, vi } from 'vitest';
import { ZodError, z } from 'zod';
import {
  errorHandler,
  extrairDetalhesZod,
  montarRespostaErro,
} from '../../src/config/error-handler';
import { NegocioError } from '../../src/domain/erro/negocio.error';
import { RecursoNaoEncontradoError } from '../../src/domain/erro/recurso-nao-encontrado.error';

describe('errorHandler', () => {
  it('deve montar resposta 400 para NegocioError com detalhes', () => {
    const erro = new NegocioError('Intervalo inválido', { de: 'Data inválida' });

    const resultado = montarRespostaErro(erro);

    expect(resultado).toEqual({
      status: 400,
      corpo: {
        status: 400,
        erro: 'ERRO_NEGOCIO',
        mensagem: 'Intervalo inválido',
        detalhes: { de: 'Data inválida' },
      },
    });
  });

  it('deve montar resposta 400 para NegocioError sem detalhes', () => {
    const erro = new NegocioError('Regra violada');

    const resultado = montarRespostaErro(erro);

    expect(resultado).toEqual({
      status: 400,
      corpo: {
        status: 400,
        erro: 'ERRO_NEGOCIO',
        mensagem: 'Regra violada',
      },
    });
  });

  it('deve montar resposta 404 para RecursoNaoEncontradoError', () => {
    const erro = new RecursoNaoEncontradoError('Vaga 99 não encontrada.');

    const resultado = montarRespostaErro(erro);

    expect(resultado).toEqual({
      status: 404,
      corpo: {
        status: 404,
        erro: 'RECURSO_NAO_ENCONTRADO',
        mensagem: 'Vaga 99 não encontrada.',
      },
    });
  });

  it('deve montar resposta 400 para ZodError preservando a primeira mensagem por campo e fallback de raiz', () => {
    const schema = z.object({
      limit: z.number().min(1, 'Mínimo 1').max(100, 'Máximo 100'),
    });
    const parsed = schema.safeParse({ limit: 0 });
    expect(parsed.success).toBe(false);

    const erroComDuplicata = new ZodError([
      ...(parsed.success ? [] : parsed.error.issues),
      { code: 'custom', path: ['limit'], message: 'Segunda mensagem ignorada' },
      { code: 'custom', path: [], message: 'Erro na raiz' },
    ]);

    const detalhes = extrairDetalhesZod(erroComDuplicata);
    const resultado = montarRespostaErro(erroComDuplicata);

    expect(detalhes).toEqual({
      limit: 'Mínimo 1',
      requisicao: 'Erro na raiz',
    });
    expect(resultado.status).toBe(400);
    expect(resultado.corpo.erro).toBe('PARAMETROS_INVALIDOS');
  });

  it('deve montar resposta 500 para erro inesperado e delegar ao contexto json no handler', () => {
    const jsonMock = vi.fn().mockReturnValue(new Response('{}', { status: 500 }));
    const contexto = { json: jsonMock } as unknown as Context;

    const resposta = errorHandler(new Error('Falha inesperada no banco'), contexto);

    expect(resposta.status).toBe(500);
    expect(jsonMock).toHaveBeenCalledWith(
      {
        status: 500,
        erro: 'ERRO_INTERNO',
        mensagem: 'Erro interno ao processar a requisição.',
      },
      500,
    );
  });
});
