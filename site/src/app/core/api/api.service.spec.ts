import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { API_ENDPOINTS } from '../config';
import { makeArea, makeResumo, makeTecnologia } from '../../testing/fixtures';
import { ApiService } from './api.service';

describe('ApiService', () => {
  let service: ApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(ApiService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    vi.restoreAllMocks();
  });

  function expectDataRequests() {
    return {
      resumo: http.expectOne({ method: 'GET', url: API_ENDPOINTS.resumo }),
      tecnologias: http.expectOne({ method: 'GET', url: API_ENDPOINTS.tecnologias }),
      areas: http.expectOne({ method: 'GET', url: API_ENDPOINTS.areas }),
    };
  }

  function flushValidData() {
    const reqs = expectDataRequests();
    const resumo = makeResumo();
    const tecnologias = [makeTecnologia()];
    const areas = [makeArea()];
    reqs.resumo.flush(resumo);
    reqs.tecnologias.flush(tecnologias);
    reqs.areas.flush(areas);
    return { resumo, tecnologias, areas };
  }

  it('carrega os três endpoints em paralelo e valida o formato', async () => {
    const promise = service.load();
    expect(service.loading()).toBe(true);
    expect(service.error()).toBe(false);
    const requests = expectDataRequests();
    const resumo = makeResumo();
    const tecnologias = [makeTecnologia()];
    const areas = [makeArea()];
    requests.resumo.flush(resumo);
    requests.tecnologias.flush(tecnologias);
    requests.areas.flush(areas);

    await promise;

    expect(service.loading()).toBe(false);
    expect(service.error()).toBe(false);
    expect(service.resumo()).toEqual(resumo);
    expect(service.tecnologias()).toEqual(tecnologias);
    expect(service.areas()).toEqual(areas);
  });

  it('impede requisições duplicadas enquanto carrega', async () => {
    const first = service.load();
    const second = service.load();
    flushValidData();

    await Promise.all([first, second]);

    expect(service.loading()).toBe(false);
  });

  it('falha HTTP mantém dados vazios e permite tentar novamente', async () => {
    const promise = service.load();
    const failed = expectDataRequests();
    failed.resumo.flush(null, { status: 503, statusText: 'Indisponível' });
    await promise;

    expect(service.loading()).toBe(false);
    expect(service.error()).toBe(true);
    expect(service.resumo()).toBeNull();
    expect(service.tecnologias()).toBeNull();
    expect(service.areas()).toBeNull();

    const retry = service.load();
    expect(service.error()).toBe(false);
    expect(service.loading()).toBe(true);
    flushValidData();
    await retry;

    expect(service.loading()).toBe(false);
    expect(service.error()).toBe(false);
    expect(service.resumo()).not.toBeNull();
    expect(service.tecnologias()).not.toBeNull();
    expect(service.areas()).not.toBeNull();
  });

  it('falha em um endpoint não atribui dados parciais', async () => {
    const promise = service.load();
    const requests = expectDataRequests();
    requests.resumo.flush(makeResumo());
    requests.tecnologias.flush([makeTecnologia()]);
    requests.areas.flush(null, { status: 503, statusText: 'Indisponível' });
    await promise;

    expect(service.error()).toBe(true);
    expect(service.resumo()).toBeNull();
    expect(service.tecnologias()).toBeNull();
    expect(service.areas()).toBeNull();
  });

  it.each([
    ['resumo em lista', [], [], []],
    ['tecnologias em objeto', { metadados: {} }, { inesperado: true }, []],
    ['áreas em objeto', { metadados: {} }, [], { inesperado: true }],
    ['JSON inválido em texto', '{invalido', [], []],
  ])(
    'rejeita estrutura inválida sem atribuir dados parciais (%s)',
    async (_name, resumo, tech, areas) => {
      const promise = service.load();
      const requests = expectDataRequests();
      requests.resumo.flush(resumo);
      requests.tecnologias.flush(tech);
      requests.areas.flush(areas);
      await promise;

      expect(service.loading()).toBe(false);
      expect(service.error()).toBe(true);
      expect(service.resumo()).toBeNull();
      expect(service.tecnologias()).toBeNull();
      expect(service.areas()).toBeNull();
    },
  );

  it('getVagasRecentes rejeita formato inválido e devolve lista válida', () => {
    let result: unknown = null;
    let failed = false;
    service.getVagasRecentes().subscribe({
      next: (value) => (result = value),
      error: () => (failed = true),
    });
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush({ invalido: true });
    expect(failed).toBe(true);
    expect(result).toBeNull();

    failed = false;
    service.getVagasRecentes().subscribe({
      next: (value) => (result = value),
      error: () => (failed = true),
    });
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush([]);
    expect(failed).toBe(false);
    expect(result).toEqual([]);
  });

  it('searchVagasV2 envia parâmetros preenchidos e valida estrutura paginada', () => {
    let result: unknown = null;
    let failed = false;
    service
      .searchVagasV2({ q: ' python ', modalidade: 'Remoto', area: '', page: 2, limit: 20 })
      .subscribe({
        next: (value) => (result = value),
        error: () => (failed = true),
      });

    const req = http.expectOne(
      (r) =>
        r.url === API_ENDPOINTS.vagasV2 &&
        r.params.get('q') === 'python' &&
        r.params.get('modalidade') === 'Remoto' &&
        !r.params.has('area') &&
        r.params.get('page') === '2' &&
        r.params.get('limit') === '20',
    );
    const payload = {
      dados: [],
      paginacao: { pagina: 2, limite: 20, total: 0, total_paginas: 0, tem_proxima: false },
    };
    req.flush(payload);
    expect(failed).toBe(false);
    expect(result).toEqual(payload);

    failed = false;
    result = null;
    service.searchVagasV2().subscribe({
      next: (value) => (result = value),
      error: () => (failed = true),
    });
    http.expectOne(API_ENDPOINTS.vagasV2).flush({ dados: [], paginacao: { invalido: true } });
    expect(failed).toBe(true);
    expect(result).toBeNull();
  });
});
