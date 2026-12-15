import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ANALYTICS_CONFIG, ANALYTICS_ENV, type AnalyticsEnvironment } from '../../../core/config';
import { AnalyticsService } from '../../../core/analytics/analytics.service';
import { ConsentDialog } from './consent-dialog';

const { storageKey } = ANALYTICS_CONFIG;
const saved = (value: string) => JSON.stringify({ value, expiresAt: Date.now() + 100_000 });

describe('ConsentDialog', () => {
  let fixture: ComponentFixture<ConsentDialog>;
  let analytics: AnalyticsService;

  function setup(options: { stored?: string; production?: boolean } = {}) {
    const storage = new Map<string, string>();
    if (options.stored !== undefined) storage.set(storageKey, options.stored);
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(
      (key: string) => storage.get(key) ?? null,
    );
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation((key: string, value: string) => {
      storage.set(key, value);
    });
    const production = options.production ?? false;
    const env: AnalyticsEnvironment = {
      hostname: production ? 'diasgarcia.github.io' : 'localhost',
      pathname: production ? '/tech-skills-br/' : '/',
      origin: production ? 'https://diasgarcia.github.io' : 'http://localhost',
      referrer: '',
      reload: vi.fn(),
    };
    TestBed.configureTestingModule({
      imports: [ConsentDialog],
      providers: [{ provide: ANALYTICS_ENV, useValue: env }],
    });
    analytics = TestBed.inject(AnalyticsService);
    fixture = TestBed.createComponent(ConsentDialog);
    fixture.detectChanges();
    return { storage, fixture, analytics };
  }

  async function settle(): Promise<void> {
    await fixture.whenStable();
    fixture.detectChanges();
    await fixture.whenStable();
  }

  afterEach(() => {
    document
      .querySelectorAll('script[src*="googletagmanager.com"]')
      .forEach((script) => script.remove());
    vi.restoreAllMocks();
    TestBed.resetTestingModule();
  });

  it('sem escolha prévia exibe o painel não-modal com texto e botões', async () => {
    const showSpy = vi.spyOn(HTMLDialogElement.prototype, 'show');
    const showModalSpy = vi.spyOn(HTMLDialogElement.prototype, 'showModal');
    const { fixture: created } = setup();
    await created.whenStable();
    created.detectChanges();
    const dialog = (created.nativeElement as HTMLElement).querySelector<HTMLDialogElement>(
      '#analytics-consent',
    );

    expect(dialog?.getAttribute('aria-labelledby')).toBe('analytics-title');
    expect(dialog?.getAttribute('aria-describedby')).toBe('analytics-description');
    expect(dialog?.querySelector('#analytics-title')?.textContent).toBe('Medição de acessos');
    expect(dialog?.querySelector('#analytics-accept')?.textContent?.trim()).toBe('Aceitar');
    expect(dialog?.querySelector('#analytics-reject')?.textContent?.trim()).toBe('Recusar');
    expect(dialog?.querySelector('#analytics-local-note')?.hasAttribute('hidden')).toBe(false);
    expect(dialog?.open).toBe(true);
    expect(showSpy).toHaveBeenCalled();
    expect(showModalSpy).not.toHaveBeenCalled();
  });

  it('aceitar salva a escolha e fecha o painel', async () => {
    const { storage, fixture: created, analytics: service } = setup();
    await settle();
    const accept = (created.nativeElement as HTMLElement).querySelector<HTMLButtonElement>(
      '#analytics-accept',
    );
    accept?.click();
    await settle();

    expect(service.consent()).toBe('granted');
    expect(JSON.parse(storage.get(storageKey) ?? '{}').value).toBe('granted');
    expect(service.dialogOpen()).toBe(false);
    const dialog = (created.nativeElement as HTMLElement).querySelector<HTMLDialogElement>(
      '#analytics-consent',
    );
    expect(dialog?.open).toBe(false);
  });

  it('recusar mantém o site sem medição e fecha o painel', async () => {
    const { fixture: created, analytics: service } = setup();
    await settle();
    const reject = (created.nativeElement as HTMLElement).querySelector<HTMLButtonElement>(
      '#analytics-reject',
    );
    reject?.click();
    await settle();

    expect(service.consent()).toBe('denied');
    expect(service.dialogOpen()).toBe(false);
    expect(service.production).toBe(false);
  });

  it('preferências reabrem em modal e aceitar/recusar fecham', async () => {
    const showModalSpy = vi.spyOn(HTMLDialogElement.prototype, 'showModal');
    const { fixture: created, analytics: service } = setup();
    await settle();

    service.openPreferences();
    await settle();

    expect(showModalSpy).toHaveBeenCalled();
    expect(service.dialogModal()).toBe(true);
    const dialog = (created.nativeElement as HTMLElement).querySelector<HTMLDialogElement>(
      '#analytics-consent',
    );
    expect(dialog?.open).toBe(true);

    service.choose('denied');
    await settle();
    expect(dialog?.open).toBe(false);
    expect(service.dialogOpen()).toBe(false);
  });

  it('em produção, escolha salva mantém o painel fechado e a nota local oculta', async () => {
    const showSpy = vi.spyOn(HTMLDialogElement.prototype, 'show');
    const { fixture: created, analytics: service } = setup({
      production: true,
      stored: saved('granted'),
    });
    await settle();
    const element = created.nativeElement as HTMLElement;

    expect(service.production).toBe(true);
    expect(service.dialogOpen()).toBe(false);
    expect(element.querySelector<HTMLDialogElement>('#analytics-consent')?.open).toBe(false);
    expect(element.querySelector('#analytics-local-note')?.hasAttribute('hidden')).toBe(true);
    expect(showSpy).not.toHaveBeenCalled();
    expect(document.head.querySelector('script[src*="googletagmanager.com"]')).not.toBeNull();
  });
});
