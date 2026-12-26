import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { API_ENDPOINTS } from './core/config';
import { ANALYTICS_ENV, type AnalyticsEnvironment } from './core/config';
import { AnalyticsService } from './core/analytics/analytics.service';
import { makeArea, makeResumo, makeTecnologia } from './testing/fixtures';
import { App } from './app';

describe('App', () => {
  let http: HttpTestingController;
  let fixture: ComponentFixture<App>;

  beforeEach(async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: ANALYTICS_ENV,
          useValue: {
            hostname: 'localhost',
            pathname: '/',
            origin: 'http://localhost',
            referrer: '',
            reload: () => undefined,
          } satisfies AnalyticsEnvironment,
        },
      ],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    document.documentElement.classList.remove('table-tab-active');
    document.body.classList.remove('table-tab-active');
    vi.restoreAllMocks();
  });

  async function settle(): Promise<void> {
    await fixture.whenStable();
    await Promise.resolve();
    fixture.detectChanges();
    await fixture.whenStable();
  }

  function expectInitialRequests() {
    return {
      resumo: http.expectOne({ method: 'GET', url: API_ENDPOINTS.resumo }),
      tecnologias: http.expectOne({ method: 'GET', url: API_ENDPOINTS.tecnologias }),
      areas: http.expectOne({ method: 'GET', url: API_ENDPOINTS.areas }),
    };
  }

  function flushInitialData(): void {
    const requests = expectInitialRequests();
    requests.resumo.flush(makeResumo());
    requests.tecnologias.flush([makeTecnologia()]);
    requests.areas.flush([makeArea()]);
  }

  function createApp(): ComponentFixture<App> {
    fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    return fixture;
  }

  it('renderiza cabeçalho, abas e rodapé', async () => {
    createApp();
    await settle();
    flushInitialData();
    await settle();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('h1')?.textContent).toBe('tech-skills-br');
    expect(element.querySelectorAll('app-tabs-nav button')).toHaveLength(6);
    expect(element.querySelector('app-footer')).toBeTruthy();
  });

  it('mostra carregamento, erro com retry e esconde o status após sucesso', async () => {
    createApp();
    const element = fixture.nativeElement as HTMLElement;
    const status = element.querySelector<HTMLElement>('#data-status')!;
    const message = element.querySelector<HTMLElement>('#data-status-message')!;
    const retry = element.querySelector<HTMLButtonElement>('#data-retry')!;

    expect(status.hasAttribute('hidden')).toBe(false);
    expect(message.textContent?.trim()).toBe('Carregando dados...');
    expect(retry.hidden).toBe(true);

    expectInitialRequests().resumo.flush(null, { status: 503, statusText: 'Indisponível' });
    await settle();

    expect(status.hasAttribute('hidden')).toBe(false);
    expect(message.textContent?.trim()).toBe(
      'Não foi possível carregar os dados. Tente novamente.',
    );
    expect(retry.hidden).toBe(false);

    retry.click();
    fixture.detectChanges();
    expect(message.textContent?.trim()).toBe('Carregando dados...');
    expect(retry.hidden).toBe(true);
    flushInitialData();
    await settle();

    expect(status.hasAttribute('hidden')).toBe(true);
    expect(retry.hidden).toBe(true);
  });

  it('troca de aba pelo signal, atualiza classes de layout e abre vagas só uma vez', async () => {
    createApp();
    await settle();
    flushInitialData();
    await settle();
    const analytics = TestBed.inject(AnalyticsService);
    const selectTabSpy = vi.spyOn(analytics, 'selectTab');
    const scrollSpy = vi.spyOn(window, 'scrollTo');
    const buttons = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>(
        'app-tabs-nav button',
      ),
    );

    buttons[3].click();
    fixture.detectChanges();
    await settle();

    expect(buttons[3].classList.contains('active')).toBe(true);
    expect(document.documentElement.classList.contains('table-tab-active')).toBe(true);
    expect(document.body.classList.contains('table-tab-active')).toBe(true);
    expect(scrollSpy).toHaveBeenCalledWith(0, 0);
    expect(selectTabSpy).toHaveBeenCalledWith('vagas');
    http
      .expectOne((r) => r.url === API_ENDPOINTS.vagasV2)
      .flush({
        dados: [{ id: 1, titulo: 'Vaga' }],
        paginacao: { pagina: 1, limite: 50, total: 1, total_paginas: 1, tem_proxima: false },
      });
    await settle();

    buttons[0].click();
    fixture.detectChanges();
    await settle();
    expect(document.documentElement.classList.contains('table-tab-active')).toBe(false);
    expect(document.body.classList.contains('table-tab-active')).toBe(false);

    buttons[3].click();
    fixture.detectChanges();
    await settle();
    http.expectNone((r) => r.url === API_ENDPOINTS.vagasV2);
  });

  it('navega para Explorador por Área ao clicar em uma área no Resumo', async () => {
    createApp();
    await settle();
    const requests = expectInitialRequests();
    requests.resumo.flush(
      makeResumo({
        areas: [
          { area: 'Suporte Técnico', vagas: 100, percentual: 60 },
          { area: 'Backend', vagas: 60, percentual: 40 },
        ],
      }),
    );
    requests.tecnologias.flush([makeTecnologia()]);
    requests.areas.flush([makeArea({ area: 'Suporte Técnico' }), makeArea({ area: 'Backend' })]);
    await settle();

    const element = fixture.nativeElement as HTMLElement;
    const areaButtons = Array.from(element.querySelectorAll<HTMLButtonElement>('button.row-link'));
    expect(areaButtons.map((b) => b.textContent?.trim())).toContain('Backend');

    areaButtons.find((b) => b.textContent?.trim() === 'Backend')!.click();
    fixture.detectChanges();
    await settle();

    const navButtons = Array.from(
      element.querySelectorAll<HTMLButtonElement>('app-tabs-nav button'),
    );
    expect(navButtons[2].classList.contains('active')).toBe(true);
    expect(element.querySelector('.area-trigger-name')?.textContent?.trim()).toBe('Backend');
  });
});
