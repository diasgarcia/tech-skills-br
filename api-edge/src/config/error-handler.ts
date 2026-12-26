import type { Context } from 'hono';
import { ZodError } from 'zod';
import { NegocioError } from '../domain/erro/negocio.error';
import { RecursoNaoEncontradoError } from '../domain/erro/recurso-nao-encontrado.error';

export interface CorpoErroHttp {
  status: number;
  erro: string;
  mensagem: string;
  detalhes?: Record<string, string>;
}

export function extrairDetalhesZod(error: ZodError): Record<string, string> {
  const detalhes: Record<string, string> = {};
  for (const issue of error.issues) {
    const campo = issue.path.length > 0 ? issue.path.join('.') : 'requisicao';
    if (!detalhes[campo]) {
      detalhes[campo] = issue.message;
    }
  }
  return detalhes;
}

export function montarRespostaErro(err: Error): { status: 400 | 404 | 500; corpo: CorpoErroHttp } {
  if (err instanceof NegocioError) {
    const corpo: CorpoErroHttp = {
      status: err.statusCode,
      erro: err.codigo,
      mensagem: err.message,
      ...(err.detalhes ? { detalhes: err.detalhes } : {}),
    };
    return { status: 400, corpo };
  }

  if (err instanceof RecursoNaoEncontradoError) {
    return {
      status: 404,
      corpo: {
        status: err.statusCode,
        erro: err.codigo,
        mensagem: err.message,
      },
    };
  }

  if (err instanceof ZodError) {
    return {
      status: 400,
      corpo: {
        status: 400,
        erro: 'PARAMETROS_INVALIDOS',
        mensagem: 'Parâmetros de requisição inválidos.',
        detalhes: extrairDetalhesZod(err),
      },
    };
  }

  return {
    status: 500,
    corpo: {
      status: 500,
      erro: 'ERRO_INTERNO',
      mensagem: 'Erro interno ao processar a requisição.',
    },
  };
}

export function errorHandler(err: Error, c: Context): Response {
  const { status, corpo } = montarRespostaErro(err);
  return c.json(corpo, status);
}
