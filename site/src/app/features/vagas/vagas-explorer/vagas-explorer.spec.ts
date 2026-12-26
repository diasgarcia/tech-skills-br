import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import type { PaginaVagasV2, Vaga } from '../../../core/api/api.types';
import { API_ENDPOINTS, ANALYTICS_ENV, type AnalyticsEnvironment } from '../../../core/config';
import { makeVaga } from '../../../testing/fixtures';
import { VAGAS_BATCH_SIZE, VAGAS_SEARCH_DEBOUNCE_MS, VagasStore } from '../vagas.store';
import { VagasExplorer } from './vagas-explorer';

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

describe('VagasExplorer', () => {
  let http: HttpTestingController;
  let store: VagasStore;
  let dialog: MatDialog;
  let fixture: ComponentFixture<VagasExplorer>;
  let originalMatchMedia: typeof window.matchMedia;

  const env: AnalyticsEnvironment = {
    hostname: 'localhost',
    pathname: '/',
    origin: 'http://localhost',
    referrer: '',
    reload: () => undefined,
  };

  beforeEach(async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    originalMatchMedia = window.matchMedia;
    window.matchMedia = vi
      .fn()
      .mockReturnValue({ matches: true }) as unknown as typeof window.matchMedia;
    await TestBed.configureTestingModule({
      imports: [VagasExplorer],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: ANALYTICS_ENV, useValue: env },
      ],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
    store = TestBed.inject(VagasStore);
    dialog = TestBed.inject(MatDialog);
    fixture = TestBed.createComponent(VagasExplorer);
  });

  afterEach(() => {
    dialog.closeAll();
    document.querySelectorAll('.cdk-overlay-container').forEach((node) => node.remove());
    window.matchMedia = originalMatchMedia;
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  async function settle(): Promise<void> {
    await fixture.whenStable();
    await Promise.resolve();
    fixture.detectChanges();
    await fixture.whenStable();
  }

  async function loadV2(
    vagas: Vaga[],
    paginacaoOverride: Partial<PaginaVagasV2['paginacao']> = {},
  ): Promise<void> {
    fixture.detectChanges();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(makePaginaV2(vagas, paginacaoOverride));
    await settle();
  }

  function element(): HTMLElement {
    return fixture.nativeElement as HTMLElement;
  }

  function rows(): HTMLElement[] {
    return Array.from(element().querySelectorAll<HTMLElement>('.vagas-table .mat-mdc-row'));
  }

  function rowTitles(): string[] {
    return rows().map((row) => row.querySelector('.job-title')?.textContent?.trim() ?? '');
  }

  function searchInput(): HTMLInputElement {
    return element().querySelector<HTMLInputElement>('input')!;
  }

  function typeSearch(value: string): void {
    const input = searchInput();
    input.value = value;
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
  }

  it('mostra carregamento e depois as vagas paginadas da API v2 com contagem e estados', async () => {
    fixture.detectChanges();
    const table = element().querySelector('table.vagas-table');
    const retry = element().querySelector<HTMLButtonElement>('#vagas-retry');
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Carregando vagas...',
    );
    expect(table?.getAttribute('aria-busy')).toBe('true');
    expect(retry?.hidden).toBe(true);
    expect(rows()).toHaveLength(0);

    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(
        makePaginaV2(
          [
            makeVaga({ id: 1, titulo: 'Vaga A', empresa: 'Empresa A', area: 'Backend' }),
            makeVaga({ id: 2, titulo: 'Vaga B', empresa: 'Empresa B', area: 'Frontend' }),
          ],
          { total: 2, tem_proxima: false },
        ),
      );
    await settle();

    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 2 de 2 vagas encontradas',
    );
    expect(element().querySelector('#vagas-fallback-notice')).toBeNull();
    expect(table?.getAttribute('aria-busy')).toBe('false');
    expect(retry?.hidden).toBe(true);
    expect(rowTitles()).toEqual(['Vaga A', 'Vaga B']);
    const first = rows()[0];
    expect(first.textContent).toContain('Empresa A');
    expect(first.textContent).toContain('Backend');
    expect(first.textContent).toContain('São Paulo, SP');
    expect(first.querySelector('.job-mode')?.textContent?.trim()).toBe('Remoto');
    const link = first.querySelector<HTMLAnchorElement>('.job-direct-link');
    expect(link?.getAttribute('aria-label')).toBe('Abrir vaga na fonte');
    expect(link?.getAttribute('data-analytics-link')).toBe('job_source');
    expect(link?.getAttribute('rel')).toBe('noopener noreferrer');
    expect(link?.getAttribute('target')).toBe('_blank');
    const trigger = first.querySelector<HTMLButtonElement>('.job-title');
    expect(trigger?.getAttribute('aria-haspopup')).toBe('dialog');
    expect(trigger?.getAttribute('aria-controls')).toBe('job-details');
    expect(trigger?.getAttribute('aria-expanded')).toBe('false');
    expect(element().querySelector<HTMLButtonElement>('#vagas-more')?.hidden).toBe(true);
  });

  it('trata anúncios como texto literal e ignora links inseguros', async () => {
    const injected = '<img src=x onerror="alert(1)">';
    await loadV2([
      makeVaga({
        id: 1,
        titulo: injected,
        empresa: '<script>alert(2)</script>',
        area: injected,
        localidade: injected,
        url: 'javascript:alert(1)',
      }),
      makeVaga({
        id: 2,
        titulo: 'Python "Júnior"',
        url: 'https://example.test/vaga?x=" onmouseover="alert(3)',
      }),
    ]);

    expect(rows()).toHaveLength(2);
    const first = rows()[0];
    expect(first.querySelector('.job-title')?.textContent?.trim()).toBe(injected);
    expect(first.textContent).toContain(injected);
    expect(first.querySelectorAll('img, script, a')).toHaveLength(0);
    const links = Array.from(rows()[1].querySelectorAll<HTMLAnchorElement>('a'));
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute('onmouseover')).toBeNull();
    expect(links[0].href).toMatch(/^https:\/\/example\.test\//);
  });

  it('preserva Brasil no local nacional e não duplica modalidade remota', async () => {
    await loadV2([
      makeVaga({ id: 1, localidade: 'Brasil', polo: 'Nacional', modalidade: 'Remoto' }),
      makeVaga({ id: 2, localidade: 'Remoto', polo: 'Remoto', modalidade: 'Remoto' }),
      makeVaga({
        id: 3,
        localidade: 'Ourinhos, SP',
        polo: 'Interior Paulista Ocidental',
        modalidade: 'Remoto',
      }),
    ]);

    const places = rows().map((row) =>
      Array.from(row.querySelectorAll('.job-place'), (node) => node.textContent?.trim()),
    );
    expect(places).toEqual([['Brasil'], [], ['Ourinhos, SP']]);
  });

  it('busca textual usa debounce na API v2 e fecha detalhes/reinicia rolagem', async () => {
    vi.useFakeTimers();
    await loadV2([makeVaga({ id: 1, titulo: 'Vaga 1' }), makeVaga({ id: 2, titulo: 'Vaga 2' })], {
      total: 2,
    });
    const scroll = element().querySelector<HTMLElement>('.scroll-table')!;
    scroll.scrollTop = 200;
    rows()[0].querySelector<HTMLButtonElement>('.job-title')?.click();
    fixture.detectChanges();
    expect(dialog.openDialogs).toHaveLength(1);

    typeSearch('python backend');
    expect(scroll.scrollTop).toBe(0);

    vi.advanceTimersByTime(VAGAS_SEARCH_DEBOUNCE_MS);
    const req = http.expectOne(
      (r) => r.url === API_ENDPOINTS.vagasV2 && r.params.get('q') === 'python backend',
    );
    req.flush(makePaginaV2([makeVaga({ id: 124, titulo: 'Vaga 124' })], { total: 1 }));
    await Promise.resolve();
    fixture.detectChanges();

    expect(rowTitles()).toEqual(['Vaga 124']);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 1 de 1 vagas encontradas',
    );
  });

  it('filtra pela modalidade selecionada consultando API v2', async () => {
    await loadV2([
      makeVaga({ id: 1, titulo: 'Remota', modalidade: 'Remoto' }),
      makeVaga({ id: 2, titulo: 'Presencial', modalidade: 'Presencial' }),
    ]);

    const selectTrigger = element().querySelector<HTMLElement>('.mat-mdc-select-trigger');
    selectTrigger?.click();
    fixture.detectChanges();
    await fixture.whenStable();
    const option = Array.from(document.querySelectorAll<HTMLElement>('mat-option')).find(
      (item) => item.textContent?.trim() === 'Remoto',
    );
    option?.click();
    fixture.detectChanges();

    const req = http.expectOne(
      (r) => r.url === API_ENDPOINTS.vagasV2 && r.params.get('modalidade') === 'Remoto',
    );
    req.flush(
      makePaginaV2([makeVaga({ id: 1, titulo: 'Remota', modalidade: 'Remoto' })], { total: 1 }),
    );
    await settle();

    expect(store.modalidade()).toBe('Remoto');
    expect(rowTitles()).toEqual(['Remota']);
  });

  it('botão mostrar mais carrega próxima página da API v2 sem duplicar', async () => {
    await loadV2([makeVaga({ id: 1, titulo: 'Vaga 1' }), makeVaga({ id: 2, titulo: 'Vaga 2' })], {
      total: 3,
      total_paginas: 2,
      tem_proxima: true,
    });
    const more = element().querySelector<HTMLButtonElement>('#vagas-more')!;
    expect(more.hidden).toBe(false);

    more.click();
    fixture.detectChanges();
    const req2 = http.expectOne(
      (r) => r.url === API_ENDPOINTS.vagasV2 && r.params.get('page') === '2',
    );
    req2.flush(
      makePaginaV2([makeVaga({ id: 3, titulo: 'Vaga 3' })], {
        pagina: 2,
        total: 3,
        total_paginas: 2,
        tem_proxima: false,
      }),
    );
    await settle();

    expect(rowTitles()).toEqual(['Vaga 1', 'Vaga 2', 'Vaga 3']);
    expect(more.hidden).toBe(true);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 3 de 3 vagas encontradas',
    );
  });

  it('hover mostra dados literais e clique abre o modal de detalhes', async () => {
    const injected = '<img src=x onerror="alert(1)">';
    await loadV2([
      makeVaga({
        titulo: injected,
        empresa: 'Empresa',
        area: 'Backend',
        senioridade: 'Júnior',
        localidade: 'São Paulo, SP',
        modalidade: 'Remoto',
        regiao: 'Sudeste',
        polo: 'São Paulo',
        fonte: 'jobbol',
        tecnologias: [injected, 'Python'],
        url: 'https://example.test/vaga',
      }),
    ]);
    const trigger = element().querySelector<HTMLButtonElement>('.job-title')!;
    const enter = new Event('pointerenter');
    Object.defineProperty(enter, 'pointerType', { value: 'mouse' });

    trigger.dispatchEvent(enter);
    await settle();

    const hoverPane = document.querySelector('.job-details-hover-panel');
    expect(hoverPane).not.toBeNull();
    expect(hoverPane?.textContent).toContain(injected);
    expect(hoverPane?.textContent).toContain('Python');
    expect(hoverPane?.querySelectorAll('img').length).toBe(0);

    trigger.click();
    await settle();

    expect(document.querySelector('.job-details-hover-panel')).toBeNull();
    expect(dialog.openDialogs).toHaveLength(1);
    document.querySelector<HTMLButtonElement>('.job-details-close')?.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(0);
  });

  it('aciona fallback automático com aviso discreto quando API v2 retorna 429', async () => {
    fixture.detectChanges();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(null, { status: 429, statusText: 'Too Many Requests' });
    await Promise.resolve();
    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush([makeVaga({ id: 1, titulo: 'Recente Fallback' })]);
    await settle();

    expect(store.fallbackMode()).toBe(true);
    expect(rowTitles()).toEqual(['Recente Fallback']);
    expect(element().querySelector('#vagas-fallback-notice')?.textContent).toContain(
      'Modo de contingência',
    );
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 1 vagas recentes encontradas',
    );
  });

  it('falha dupla (API v2 + fallback) mostra recuperação e permite tentar novamente', async () => {
    fixture.detectChanges();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await Promise.resolve();
    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await settle();

    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Não foi possível carregar as vagas. Tente novamente.',
    );
    const retry = element().querySelector<HTMLButtonElement>('#vagas-retry')!;
    expect(retry.hidden).toBe(false);

    retry.click();
    fixture.detectChanges();
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush(makePaginaV2([makeVaga({ id: 7, titulo: 'Recuperada' })], { total: 1 }));
    await settle();

    expect(retry.hidden).toBe(true);
    expect(rowTitles()).toEqual(['Recuperada']);
  });

  it('carrega as vagas uma única vez ao remontar a aba', async () => {
    await loadV2([makeVaga({ id: 1, titulo: 'Persistida' })]);
    fixture.destroy();

    const second = TestBed.createComponent(VagasExplorer);
    second.detectChanges();
    await second.whenStable();
    second.detectChanges();

    http.expectNone((r) => r.url === API_ENDPOINTS.vagasV2);
    expect(
      Array.from((second.nativeElement as HTMLElement).querySelectorAll('.job-title'), (node) =>
        node.textContent?.trim(),
      ),
    ).toEqual(['Persistida']);
    second.destroy();
  });
});
