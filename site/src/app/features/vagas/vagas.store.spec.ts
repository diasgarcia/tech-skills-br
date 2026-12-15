import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { API_ENDPOINTS } from '../../core/config';
import { makeVaga } from '../../testing/fixtures';
import { VAGAS_BATCH_SIZE, VagasStore } from './vagas.store';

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
    http.verify();
    vi.restoreAllMocks();
  });

  async function load(data: object) {
    const promise = store.load();
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush(data);
    await promise;
  }

  it('carrega uma única vez e mantém os estados de carregamento e erro', async () => {
    const promise = store.load();
    expect(store.loading()).toBe(true);
    expect(store.error()).toBe(false);
    const request = http.expectOne(API_ENDPOINTS.vagasRecentes);
    const vagas = [makeVaga({ id: 1, titulo: 'Vaga 1' })];
    request.flush(vagas);
    await promise;

    expect(store.loading()).toBe(false);
    expect(store.error()).toBe(false);
    expect(store.vagas()).toEqual(vagas);

    await store.load();
    http.expectNone(API_ENDPOINTS.vagasRecentes);
  });

  it('falha HTTP permite nova tentativa sem recarregar outros dados', async () => {
    const first = store.load();
    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await first;

    expect(store.loading()).toBe(false);
    expect(store.error()).toBe(true);
    expect(store.vagas()).toBeNull();

    const retry = store.load();
    expect(store.loading()).toBe(true);
    expect(store.error()).toBe(false);
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush([makeVaga({ titulo: 'Recuperada' })]);
    await retry;

    expect(store.error()).toBe(false);
    expect(store.vagas()).toEqual([makeVaga({ titulo: 'Recuperada' })]);
  });

  it('formato inválido não entra no cache e pode ser recuperado', async () => {
    await load({ invalido: true });

    expect(store.vagas()).toBeNull();
    expect(store.error()).toBe(true);

    await load([]);
    expect(store.vagas()).toEqual([]);
    expect(store.error()).toBe(false);
  });

  it('acrescenta lotes de 50 sem duplicar e limita ao total filtrado', async () => {
    const vagas = Array.from({ length: 125 }, (_, index) =>
      makeVaga({ id: index, titulo: `Vaga ${index}` }),
    );
    await load(vagas);

    expect(store.visible()).toHaveLength(VAGAS_BATCH_SIZE);
    expect(store.hasMore()).toBe(true);
    store.showMore();
    expect(store.visible()).toHaveLength(100);
    store.showMore();
    expect(store.visible()).toHaveLength(125);
    expect(store.hasMore()).toBe(false);
    store.showMore();
    expect(store.visible()).toHaveLength(125);
    expect(new Set(store.visible().map((v) => v.titulo)).size).toBe(125);
  });

  it('filtros reiniciam o lote e pesquisam em toda a lista', async () => {
    const vagas = Array.from({ length: 125 }, (_, index) =>
      makeVaga({
        id: index,
        titulo: `Vaga ${index}`,
        empresa: index === 124 ? 'Americanas' : 'Outra',
        tecnologias: ['Python'],
        modalidade: index === 124 ? 'Remoto' : 'Presencial',
      }),
    );
    await load(vagas);
    store.showMore();

    store.setQuery('amer python');
    store.setModalidade('Remoto');

    expect(store.visibleCount()).toBe(VAGAS_BATCH_SIZE);
    expect(store.filtered()).toHaveLength(1);
    expect(store.visible()[0].titulo).toBe('Vaga 124');

    store.setQuery('');
    store.setModalidade('');
    expect(store.filtered()).toHaveLength(125);
    expect(store.visible()).toHaveLength(VAGAS_BATCH_SIZE);
    expect(store.hasMore()).toBe(true);
  });
});
