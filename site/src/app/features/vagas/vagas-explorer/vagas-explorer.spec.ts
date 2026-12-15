import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { API_ENDPOINTS, ANALYTICS_ENV, type AnalyticsEnvironment } from '../../../core/config';
import { makeVaga } from '../../../testing/fixtures';
import { VagasStore } from '../vagas.store';
import { VagasExplorer } from './vagas-explorer';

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

  async function load(vagas: object[]): Promise<void> {
    fixture.detectChanges();
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush(vagas);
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

  it('mostra carregamento e depois as vagas com contagem e estados', async () => {
    fixture.detectChanges();
    const table = element().querySelector('table.vagas-table');
    const retry = element().querySelector<HTMLButtonElement>('#vagas-retry');
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Carregando vagas recentes...',
    );
    expect(table?.getAttribute('aria-busy')).toBe('true');
    expect(retry?.hidden).toBe(true);
    expect(rows()).toHaveLength(0);

    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush([
        makeVaga({ id: 1, titulo: 'Vaga A', empresa: 'Empresa A', area: 'Backend' }),
        makeVaga({ id: 2, titulo: 'Vaga B', empresa: 'Empresa B', area: 'Frontend' }),
      ]);
    await settle();

    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 2 vagas recentes encontradas',
    );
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
    const lastCell = first.lastElementChild;
    expect(lastCell?.classList.contains('job-link-col')).toBe(true);
    expect(lastCell?.firstElementChild).toBe(link);
    expect(element().querySelector<HTMLButtonElement>('#vagas-more')?.hidden).toBe(true);
  });

  it('trata anúncios como texto literal e ignora links inseguros', async () => {
    const injected = '<img src=x onerror="alert(1)">';
    await load([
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
    expect(links[0].getAttribute('aria-label')).toBe('Abrir vaga na fonte');
    expect(links[0].getAttribute('data-analytics-link')).toBe('job_source');
    expect(links[0].getAttribute('onmouseover')).toBeNull();
    expect(links[0].getAttribute('rel')).toBe('noopener noreferrer');
    expect(links[0].href).toMatch(/^https:\/\/example\.test\//);
  });

  it('preserva Brasil no local nacional e não duplica modalidade remota', async () => {
    await load([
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

  it('busca combinando campos e fecha detalhes/reinicia rolagem ao filtrar', async () => {
    const vagas = Array.from({ length: 125 }, (_, id) =>
      makeVaga({
        id,
        titulo: `Vaga ${id}`,
        empresa: id === 124 ? 'Americanas' : 'Outra',
        tecnologias: ['Python'],
        modalidade: id === 124 ? 'Remoto' : 'Presencial',
        area: id === 124 ? 'Backend' : 'Frontend',
      }),
    );
    await load(vagas);
    const scroll = element().querySelector<HTMLElement>('.scroll-table')!;
    scroll.scrollTop = 200;
    rows()[0].querySelector<HTMLButtonElement>('.job-title')?.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(1);

    typeSearch('amer python backend');
    await settle();

    expect(dialog.openDialogs).toHaveLength(0);
    expect(scroll.scrollTop).toBe(0);
    expect(rowTitles()).toEqual(['Vaga 124']);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 1 vagas recentes encontradas',
    );

    typeSearch('');
    await settle();
    expect(rows()).toHaveLength(50);
    expect(scroll.scrollTop).toBe(0);
    expect(element().querySelector<HTMLButtonElement>('#vagas-more')?.hidden).toBe(false);
    expect(searchInput().getAttribute('placeholder')).toBe('Buscar vagas...');
    expect(
      element().querySelector<HTMLButtonElement>('.search-info-btn')?.getAttribute('aria-label'),
    ).toBe('Como pesquisar vagas');
  });

  it('filtra pela modalidade selecionada', async () => {
    await load([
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
    await settle();

    expect(store.modalidade()).toBe('Remoto');
    expect(rowTitles()).toEqual(['Remota']);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 1 vagas recentes encontradas',
    );
  });

  it('rolagem acrescenta lotes sem duplicar linhas e os detalhes funcionam no último lote', async () => {
    await load(Array.from({ length: 125 }, (_, id) => makeVaga({ id, titulo: `Vaga ${id}` })));
    const scroll = element().querySelector<HTMLElement>('.scroll-table')!;
    Object.defineProperties(scroll, {
      scrollHeight: { configurable: true, value: 3000 },
      clientHeight: { configurable: true, value: 600 },
    });
    scroll.scrollTop = 0;

    expect(rows()).toHaveLength(50);
    scroll.dispatchEvent(new Event('scroll'));
    fixture.detectChanges();
    expect(rows()).toHaveLength(50);

    scroll.scrollTop = 2300;
    scroll.dispatchEvent(new Event('scroll'));
    fixture.detectChanges();
    expect(rows()).toHaveLength(100);

    scroll.dispatchEvent(new Event('scroll'));
    scroll.dispatchEvent(new Event('scroll'));
    await settle();

    expect(rows()).toHaveLength(125);
    expect(new Set(rowTitles()).size).toBe(125);
    expect(element().querySelector<HTMLButtonElement>('#vagas-more')?.hidden).toBe(true);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 125 vagas recentes encontradas',
    );

    const lastTrigger = rows().at(-1)?.querySelector<HTMLButtonElement>('.job-title');
    lastTrigger?.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(1);
    expect(lastTrigger?.getAttribute('aria-expanded')).toBe('true');
    expect(document.querySelector('#job-details-title')?.textContent?.trim()).toBe('Vaga 124');
    expect(document.querySelector('#job-details-title')?.closest('[role="dialog"]')).not.toBeNull();

    document.querySelector<HTMLButtonElement>('.job-details-close')?.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(0);
    expect(lastTrigger?.getAttribute('aria-expanded')).toBe('false');
  });

  it('botão mostrar mais acrescenta o próximo lote', async () => {
    await load(Array.from({ length: 125 }, (_, id) => makeVaga({ id, titulo: `Vaga ${id}` })));
    const more = element().querySelector<HTMLButtonElement>('#vagas-more')!;
    expect(more.hidden).toBe(false);

    more.click();
    fixture.detectChanges();
    expect(rows()).toHaveLength(100);
    more.click();
    fixture.detectChanges();
    expect(rows()).toHaveLength(125);
    expect(more.hidden).toBe(true);
  });

  it('hover mostra dados literais sem bloquear a página e clique abre o modal', async () => {
    const injected = '<img src=x onerror="alert(1)">';
    await load([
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
    const hoverHost = hoverPane?.querySelector('app-job-details-dialog') as HTMLElement | null;
    expect(hoverPane).not.toBeNull();
    expect(hoverHost?.classList.contains('hover-panel')).toBe(true);
    expect(hoverHost?.getAttribute('role')).toBe('dialog');
    expect(document.querySelectorAll('.cdk-overlay-backdrop')).toHaveLength(0);
    expect(dialog.openDialogs).toHaveLength(0);
    expect(hoverPane?.textContent).toContain(injected);
    expect(hoverPane?.textContent).toContain('Sudeste / São Paulo');
    expect(hoverPane?.textContent).toContain('Python');
    expect(hoverPane?.querySelectorAll('img').length).toBe(0);
    expect(hoverPane?.querySelector('#job-details-link a')?.getAttribute('rel')).toBe(
      'noopener noreferrer',
    );
    expect(trigger.getAttribute('aria-expanded')).toBe('true');

    trigger.click();
    await settle();

    expect(document.querySelector('.job-details-hover-panel')).toBeNull();
    expect(dialog.openDialogs).toHaveLength(1);
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    const dialogTitle = document.querySelector('#job-details-title');
    expect(dialogTitle?.textContent?.trim()).toBe(injected);
    expect(dialogTitle?.closest('.job-details')?.querySelectorAll('img').length).toBe(0);
    expect(document.querySelector('.job-details-close')?.getAttribute('aria-label')).toBe(
      'Fechar detalhes',
    );

    document.querySelector<HTMLButtonElement>('.job-details-close')?.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(0);
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
  });

  it('toque não abre hover; detalhes vazios e URL insegura têm fallback', async () => {
    await load([{ titulo: 'Vaga', url: 'javascript:alert(1)' }]);
    const trigger = element().querySelector<HTMLButtonElement>('.job-title')!;
    const touchEnter = new Event('pointerenter');
    Object.defineProperty(touchEnter, 'pointerType', { value: 'touch' });

    trigger.dispatchEvent(touchEnter);
    await settle();
    expect(document.querySelector('.job-details-hover-panel')).toBeNull();

    trigger.click();
    await settle();

    expect(dialog.openDialogs).toHaveLength(1);
    const content = document.querySelector('.job-details');
    expect(content?.textContent).toContain('Não informado');
    expect(content?.textContent).toContain('Nenhuma habilidade identificada.');
    expect(content?.textContent).toContain('Link indisponível.');
    expect(content?.querySelectorAll('#job-details-link a')).toHaveLength(0);
  });

  it('hover fecha ao sair, com Escape e ao redimensionar; modal fecha ao redimensionar', async () => {
    await load([makeVaga({ titulo: 'Vaga' })]);
    const trigger = element().querySelector<HTMLButtonElement>('.job-title')!;
    const enter = () => {
      const event = new Event('pointerenter');
      Object.defineProperty(event, 'pointerType', { value: 'mouse' });
      trigger.dispatchEvent(event);
    };

    enter();
    await settle();
    expect(document.querySelector('.job-details-hover-panel')).not.toBeNull();
    trigger.dispatchEvent(new Event('pointerleave'));
    await new Promise((resolve) => setTimeout(resolve, 230));
    fixture.detectChanges();
    expect(document.querySelector('.job-details-hover-panel')).toBeNull();

    enter();
    await settle();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
    expect(document.querySelector('.job-details-hover-panel')).toBeNull();

    enter();
    await settle();
    window.dispatchEvent(new Event('resize'));
    fixture.detectChanges();
    expect(document.querySelector('.job-details-hover-panel')).toBeNull();

    trigger.click();
    await settle();
    expect(dialog.openDialogs).toHaveLength(1);
    window.dispatchEvent(new Event('resize'));
    await settle();
    expect(dialog.openDialogs).toHaveLength(0);
  });

  it('falha HTTP mostra recuperação e permite tentar novamente', async () => {
    fixture.detectChanges();
    http
      .expectOne(API_ENDPOINTS.vagasRecentes)
      .flush(null, { status: 503, statusText: 'Indisponível' });
    await settle();

    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Não foi possível carregar as vagas. Tente novamente.',
    );
    const retry = element().querySelector<HTMLButtonElement>('#vagas-retry')!;
    expect(retry.hidden).toBe(false);
    expect(element().querySelector('table.vagas-table')?.getAttribute('aria-busy')).toBe('false');

    retry.click();
    fixture.detectChanges();
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Carregando vagas recentes...',
    );
    expect(retry.hidden).toBe(true);
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush([makeVaga({ titulo: 'Recuperada' })]);
    await settle();

    expect(retry.hidden).toBe(true);
    expect(rowTitles()).toEqual(['Recuperada']);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 1 vagas recentes encontradas',
    );
  });

  it('JSON inválido das vagas não entra no cache e pode ser recuperado', async () => {
    fixture.detectChanges();
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush({ invalido: true });
    await settle();

    expect(store.vagas()).toBeNull();
    const retry = element().querySelector<HTMLButtonElement>('#vagas-retry')!;
    expect(retry.hidden).toBe(false);

    retry.click();
    fixture.detectChanges();
    http.expectOne(API_ENDPOINTS.vagasRecentes).flush([]);
    await settle();

    expect(retry.hidden).toBe(true);
    expect(element().querySelector<HTMLButtonElement>('#vagas-more')?.hidden).toBe(true);
    expect(element().querySelector('#vagas-count-info')?.textContent?.trim()).toBe(
      'Exibindo 0 vagas recentes encontradas',
    );
  });

  it('carrega as vagas uma única vez ao remontar a aba', async () => {
    await load([makeVaga({ titulo: 'Persistida' })]);
    fixture.destroy();

    const second = TestBed.createComponent(VagasExplorer);
    second.detectChanges();
    await second.whenStable();
    second.detectChanges();

    http.expectNone(API_ENDPOINTS.vagasRecentes);
    expect(
      Array.from((second.nativeElement as HTMLElement).querySelectorAll('.job-title'), (node) =>
        node.textContent?.trim(),
      ),
    ).toEqual(['Persistida']);
    second.destroy();
  });
});
