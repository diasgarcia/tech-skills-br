import { describe, expect, it } from 'vitest';
import { NegocioError } from '../../../src/domain/erro/negocio.error';
import { RecursoNaoEncontradoError } from '../../../src/domain/erro/recurso-nao-encontrado.error';
import { Modalidade } from '../../../src/domain/vaga/enums/modalidade.enum';
import { Senioridade } from '../../../src/domain/vaga/enums/senioridade.enum';
import {
  formatarDataPublicacaoBr,
  normalizarSlug,
  parseTecnologiasJson,
} from '../../../src/domain/vaga/vaga.entity';

describe('VagaEntity e utilitários de domínio', () => {
  it('deve normalizar acentos, caixa e símbolos em slug', () => {
    expect(normalizarSlug('Não informado')).toBe('nao-informado');
    expect(normalizarSlug('  Node.js / C++  ')).toBe('node-js-c');
    expect(normalizarSlug('Júnior')).toBe('junior');
  });

  it('deve converter JSON de tecnologias válido e ignorar entradas vazias ou inválidas', () => {
    expect(parseTecnologiasJson('["Python", "SQL", "", 123]')).toEqual(['Python', 'SQL']);
    expect(parseTecnologiasJson('{"nao":"array"}')).toEqual([]);
    expect(parseTecnologiasJson('json-invalido')).toEqual([]);
    expect(parseTecnologiasJson(null)).toEqual([]);
    expect(parseTecnologiasJson(undefined)).toEqual([]);
  });

  it('deve formatar data ISO YYYY-MM-DD para DD/MM/YYYY e preservar valores fora do padrão', () => {
    expect(formatarDataPublicacaoBr('2026-12-20')).toBe('20/12/2026');
    expect(formatarDataPublicacaoBr('20/12/2026')).toBe('20/12/2026');
    expect(formatarDataPublicacaoBr('  ')).toBe('');
  });

  it('deve expor valores esperados nos enums e erros de domínio', () => {
    const negocio = new NegocioError('Filtro inválido', { de: 'inválido' });
    const naoEncontrado = new RecursoNaoEncontradoError('Vaga ausente');

    expect(Modalidade.REMOTO).toBe('Remoto');
    expect(Senioridade.ESTAGIO).toBe('Estágio');
    expect(negocio.statusCode).toBe(400);
    expect(negocio.codigo).toBe('ERRO_NEGOCIO');
    expect(negocio.name).toBe('NegocioError');
    expect(negocio.detalhes).toEqual({ de: 'inválido' });
    expect(naoEncontrado.statusCode).toBe(404);
    expect(naoEncontrado.codigo).toBe('RECURSO_NAO_ENCONTRADO');
    expect(naoEncontrado.name).toBe('RecursoNaoEncontradoError');
  });
});
