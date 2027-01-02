import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiService } from '../../core/api/api.service';
import { ANALYTICS_ENV } from '../../core/config';
import { AnalyticsService } from '../../core/analytics/analytics.service';
import { makeResumo } from '../../testing/fixtures';
import { Footer } from './footer';

describe('Footer', () => {
  let api: ApiService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Footer],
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
          },
        },
      ],
    }).compileComponents();
    api = TestBed.inject(ApiService);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function render() {
    const fixture = TestBed.createComponent(Footer);
    fixture.detectChanges();
    return fixture;
  }

  it('exibe links do projeto e dos datasets com ícones e rótulos acessíveis', () => {
    const fixture = render();
    const footer = (fixture.nativeElement as HTMLElement).querySelector('footer');
    const links = Array.from(
      footer?.querySelectorAll<HTMLAnchorElement>('a.footer-link') ?? [],
      (a) => a,
    );

    expect(links).toHaveLength(3);
    const [github, kaggle, huggingFace] = links;
    expect(github.getAttribute('href')).toBe('https://github.com/diasgarcia/tech-skills-br');
    expect(kaggle.getAttribute('href')).toBe(
      'https://www.kaggle.com/datasets/rafaeldiasgarcia/tech-skills-br',
    );
    expect(huggingFace.getAttribute('href')).toBe(
      'https://huggingface.co/datasets/diasgarcia/tech-skills-br',
    );
    for (const link of links) {
      expect(link.querySelector('svg')).not.toBeNull();
      expect(link.getAttribute('target')).toBe('_blank');
      expect(link.getAttribute('rel')).toBe('noopener noreferrer');
    }
    expect(github.getAttribute('aria-label')).toBe('Abrir o projeto no GitHub');
    expect(kaggle.getAttribute('aria-label')).toBe('Abrir o dataset no Kaggle');
    expect(huggingFace.getAttribute('aria-label')).toBe('Abrir o dataset no Hugging Face');
    expect(github.getAttribute('data-analytics-link')).toBe('github');
    expect(kaggle.getAttribute('data-analytics-link')).toBe('kaggle');
    expect(huggingFace.getAttribute('data-analytics-link')).toBe('huggingface');
    const privacy = footer?.querySelector<HTMLButtonElement>('#analytics-preferences');
    expect(privacy?.getAttribute('aria-label')).toBe('Preferências de privacidade');
    expect(privacy?.getAttribute('aria-haspopup')).toBe('dialog');
  });

  it('abre as preferências de privacidade ao clicar em Privacidade', () => {
    const fixture = render();
    const analytics = TestBed.inject(AnalyticsService);
    const openSpy = vi.spyOn(analytics, 'openPreferences');
    const privacy = (fixture.nativeElement as HTMLElement).querySelector<HTMLButtonElement>(
      '#analytics-preferences',
    );

    privacy?.click();

    expect(openSpy).toHaveBeenCalled();
    expect(analytics.dialogOpen()).toBe(true);
    expect(analytics.dialogModal()).toBe(true);
  });

  it('mostra base atualizada em coleta parcial e indica atraso quando expira', async () => {
    const fixture = render();
    const fresh = (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>(
      '#footer-freshness',
    );
    expect(fresh?.textContent?.trim()).toBe('Dados públicos');
    expect(fresh?.getAttribute('title')).toBeNull();

    api.resumo.set(
      makeResumo({
        metadados: {
          ultima_coleta: '2026-12-04T22:16:00+00:00',
          coleta_parcial: true,
          estado_frescor: 'em_dia',
        },
      }),
    );
    fixture.detectChanges();
    await fixture.whenStable();

    expect(fresh?.textContent?.trim()).toMatch(/^Dados: /);
    expect(fresh?.textContent).not.toContain('atrasados');
    expect(fresh?.getAttribute('title')).toContain('coleta parcial');
    expect(fresh?.classList.contains('footer-stale')).toBe(false);

    api.resumo.set(
      makeResumo({
        metadados: {
          ultima_coleta: '2026-12-02T22:16:00+00:00',
          coleta_parcial: false,
          estado_frescor: 'atrasado',
        },
      }),
    );
    fixture.detectChanges();
    await fixture.whenStable();

    expect(fresh?.textContent?.trim()).toMatch(/^Dados atrasados: /);
    expect(fresh?.classList.contains('footer-stale')).toBe(true);
    expect(fresh?.getAttribute('title')).toBe(
      'A última atualização válida da base ocorreu há mais de 24 horas.',
    );
  });

  it('mantém rótulos no desktop e versão resumida no mobile', () => {
    const fixture = render();
    const element = fixture.nativeElement as HTMLElement;
    const currentYear = String(new Date().getFullYear());

    expect(element.querySelector('.hide-mobile')?.textContent).toContain('Tech Skills Brasil');
    expect(element.querySelector('.hide-mobile')?.textContent).toContain(`· ${currentYear}`);
    expect(element.querySelector('.show-mobile')?.textContent).toBe(
      `Tech Skills Brasil · ${currentYear}`,
    );
    const labels = Array.from(
      element.querySelectorAll('.footer-link-label'),
      (el) => el.textContent,
    );
    expect(labels).toEqual(['Privacidade', 'GitHub', 'Kaggle', 'Hugging Face']);
  });
});
