import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import type { PaginaVagasV2, Vaga } from '../../core/api/api.types';
import { API_ENDPOINTS } from '../../core/config';
import { makeVaga } from '../../testing/fixtures';
import { VAGAS_BATCH_SIZE, VAGAS_SEARCH_DEBOUNCE_MS, VagasStore } from './vagas.store';

function makePaginaV2(
  dados: Vaga[],
  override: Partial<PaginaVagasV2['paginacao']> = {},
): PaginaVagasV2 {
  const total = override.total ?? dados.length;
  const limite = override.limite ?? VAGAS_BATCH_SIZE;
  const pagina = override.pagina ?? 1;
  const totalPaginas = override.total_paginas ?? (total === 0 ? 0 : Math.ceil(total / limite));
  return {
    dados,
    paginacao: {
      pagina,
      limite,
      total,
      total_paginas: totalPaginas,
      tem_proxima: override.tem_proxima ?? pagina < totalPaginas,
    },
  };
}

describe('VagasStore', () => {
  let store: VagasStore;
  let http: HttpTestingController;

  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    store = TestBed.inject(VagasStore);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    http.verify();
    vi.restoreAllMocks();
  });

  it('carrega primeira página via API v2 uma única vez e acumula páginas no showMore sem duplicar', async () => {
    const promise = store.load();
    expect(store.loading()).toBe(true);
    const req1 = http.expectOne(
      (r) =>
        r.url === API_ENDPOINTS.vagasV2 &&
        r.params.get('page') === '1' &&
        r.params.get('limit') === String(VAGAS_BATCH_SIZE),
    );
    req1.flush(
      makePaginaV2([makeVaga({ id: 1, titulo: 'Vaga 1' }), makeVaga({ id: 2, titulo: 'Vaga 2' })], {
        total: 3,
        total_paginas: 2,
        tem_proxima: true,
      }),
    );
    await promise;

    expect(store.loading()).toBe(false);
    expect(store.fallbackMode()).toBe(false);
    expect(store.totalCount()).toBe(3);
    expect(store.visible()).toHaveLength(2);
    expect(store.hasMore()).toBe(true);

    await store.load();
    http.expectNone((r) => r.url === API_ENDPOINTS.vagasV2);

    store.showMore();
    const req2 = http.expectOne(
      (r) => r.url === API_ENDPOINTS.vagasV2 && r.params.get('page') === '2',
    );
    req2.flush(
      makePaginaV2(
        [makeVaga({ id: 2, titulo: 'Duplicada' }), makeVaga({ id: 3, titulo: 'Vaga 3' })],
        { pagina: 2, total: 3, total_paginas: 2, tem_proxima: false },
      ),
    );
    await Promise.resolve();

    expect(store.visible().map((v) => v.id)).toEqual([1, 2, 3]);
    expect(store.hasMore()).toBe(false);
  });

  it('aplica debounce na busca textual e dispara filtro de modalidade imediatamente na API v2', async () => {
    vi.useFakeTimers();
    const promise = store.load();
    http.expectOne((r) => r.url === API_ENDPOINTS.vagasV2).flush(makePaginaV2([]));
    await promise;

    store.setQuery('py');
    store.setQuery('python');
    http.expectNone((r) => r.url === API_ENDPOINTS.vagasV2);

    vi.advanceTimersByTime(VAGAS_SEARCH_DEBOUNCE_MS);
    const searchReq = http.expectOne(
      (r) =>
        r.url === API_ENDPOINTS.vagasV2 &&
        r.params.get('q') === 'python' &&
        r.params.get('page') === '1',
    );
    searchReq.flush(makePaginaV2([makeVaga({ id: 10, titulo: 'Dev Python' })], { total: 1 }));
    await Promise.resolve();

    expect(store.visible().map((v) => v.titulo)).toEqual(['Dev Python']);

    store.setModalidade('Remoto');
    const modReq = http.expectOne(
      (r) =>
        r.url === API_ENDPOINTS.vagasV2 &&
        r.params.get('q') === 'python' &&
        r.params.get('modalidade') === 'Remoto',
    );
    modReq.flush(makePaginaV2([makeVaga({ id: 11, titulo: 'Python Remoto' })], { total: 1 }));
    await Promise.resolve();

    expect(store.visible().map((v) => v.titulo)).toEqual(['Python Remoto']);
  });

  it('aciona fallback automático para vagas-recentes.json quando API v2 falha (429/503)', async () => {
    const vagas = Array.from({ length: 125 }, (_, index) =>
      makeVaga({
        id: index,
        titulo: `Vaga ${index}`,
        empresa: index === 124 ? 'Americanas' : 'Outra',
        tecnologias: ['Python'],
        modalidade: index === 124 ? 'Remoto' : 'Presencial',
      }),
    );

    const promise = store.load();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(null, { status: 429, statusText: 'Too Many Requests' });
    await Promise.resolve();
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush(vagas);
    await promise;

    expect(store.fallbackMode()).toBe(true);
    expect(store.error()).toBe(false);
    expect(store.visible()).toHaveLength(VAGAS_BATCH_SIZE);
    expect(store.hasMore()).toBe(true);

    store.showMore();
    expect(store.visible()).toHaveLength(100);
    store.showMore();
    expect(store.visible()).toHaveLength(125);
    expect(store.hasMore()).toBe(false);

    store.setQuery('amer python');
    store.setModalidade('Remoto');
    expect(store.visibleCount()).toBe(VAGAS_BATCH_SIZE);
    expect(store.filtered()).toHaveLength(1);
    expect(store.visible()[0].titulo).toBe('Vaga 124');
  });

  it('só entra em estado de erro quando API v2 e fallback falham, permitindo nova tentativa', async () => {
    const first = store.load();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await Promise.resolve();
    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await first;

    expect(store.loading()).toBe(false);
    expect(store.error()).toBe(true);
    expect(store.vagas()).toBeNull();

    const retry = store.load();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(makePaginaV2([makeVaga({ id: 99, titulo: 'Recuperada' })], { total: 1 }));
    await retry;

    expect(store.error()).toBe(false);
    expect(store.fallbackMode()).toBe(false);
    expect(store.visible().map((v) => v.titulo)).toEqual(['Recuperada']);
  });
});
