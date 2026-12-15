import { TestBed } from '@angular/core/testing';
import { ANALYTICS_CONFIG, ANALYTICS_ENV, type AnalyticsEnvironment } from '../config';
import { AnalyticsService, type ConsentValue } from './analytics.service';

const { measurementId, storageKey } = ANALYTICS_CONFIG;
const saved = (value: string) => JSON.stringify({ value, expiresAt: Date.now() + 100_000 });

interface RuntimeOptions {
  stored?: string;
  hostname?: string;
  pathname?: string;
  blockedStorage?: boolean;
}

interface AnalyticsWindow extends Window {
  dataLayer?: unknown[][];
  gtag?: (...args: unknown[]) => void;
  [key: string]: unknown;
}

const win = window as unknown as AnalyticsWindow;

function cleanupGlobals(): void {
  delete win.dataLayer;
  delete win.gtag;
  delete win[`ga-disable-${measurementId}`];
  document
    .querySelectorAll('script[src*="googletagmanager.com"]')
    .forEach((script) => script.remove());
}

function runtime(options: RuntimeOptions = {}) {
  const storage = new Map<string, string>();
  if (options.stored !== undefined) storage.set(storageKey, options.stored);
  const reload = vi.fn();
  const env: AnalyticsEnvironment = {
    hostname: options.hostname ?? 'diasgarcia.github.io',
    pathname: options.pathname ?? '/tech-skills-br/',
    origin: `https://${options.hostname ?? 'diasgarcia.github.io'}`,
    referrer: 'https://example.test/path?email=private@example.test',
    reload,
  };

  if (options.blockedStorage) {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('Storage bloqueado');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('Storage bloqueado');
    });
  } else {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(
      (key: string) => storage.get(key) ?? null,
    );
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation((key: string, value: string) => {
      storage.set(key, value);
    });
  }

  TestBed.configureTestingModule({
    providers: [{ provide: ANALYTICS_ENV, useValue: env }],
  });
  const service = TestBed.inject(AnalyticsService);

  const commands = (): unknown[][] => Array.from(win.dataLayer ?? [], (args) => Array.from(args));
  const scripts = () =>
    Array.from(
      document.head.querySelectorAll<HTMLScriptElement>('script[src*="googletagmanager.com"]'),
    );

  return {
    service,
    storage,
    reload,
    commands,
    scripts,
    deleteStorage: () => storage.delete(storageKey),
  };
}

describe('AnalyticsService', () => {
  afterEach(() => {
    cleanupGlobals();
    vi.restoreAllMocks();
    TestBed.resetTestingModule();
    const descriptor = Object.getOwnPropertyDescriptor(Document.prototype, 'cookie');
    if (descriptor) Object.defineProperty(document, 'cookie', descriptor);
  });

  it('antes de aceitar não carrega a tag nem registra ações', () => {
    const app = runtime();

    app.service.selectTab('vagas');

    expect(app.scripts()).toHaveLength(0);
    expect(app.commands()).toHaveLength(0);
    expect(win[`ga-disable-${measurementId}`]).toBe(true);
    expect(app.service.dialogOpen()).toBe(true);
    expect(app.service.dialogModal()).toBe(false);
  });

  it('aceitar carrega uma tag com publicidade negada e dados limitados', () => {
    const app = runtime();

    app.service.selectTab('vagas');
    app.service.choose('granted');
    app.service.choose('granted');
    const commands = app.commands();
    const config = commands.find((args) => args[0] === 'config') as unknown[];

    expect(app.scripts()).toHaveLength(1);
    expect(app.scripts()[0].src).toBe(
      `https://www.googletagmanager.com/gtag/js?id=${measurementId}`,
    );
    expect(app.scripts()[0].async).toBe(true);
    expect(app.service.dialogOpen()).toBe(false);
    expect(JSON.parse(app.storage.get(storageKey) ?? '{}').value).toBe('granted');
    expect((commands[0][2] as Record<string, unknown>)['analytics_storage']).toBe('denied');
    expect((commands[0][2] as Record<string, unknown>)['ad_storage']).toBe('denied');
    expect((commands[0][2] as Record<string, unknown>)['ad_user_data']).toBe('denied');
    expect((commands[0][2] as Record<string, unknown>)['ad_personalization']).toBe('denied');
    expect((commands[1][2] as Record<string, unknown>)['analytics_storage']).toBe('granted');
    expect(config[1]).toBe(measurementId);
    const settings = config[2] as Record<string, unknown>;
    expect(settings['allow_google_signals']).toBe(false);
    expect(settings['allow_ad_personalization_signals']).toBe(false);
    expect(settings['page_location']).toBe('https://diasgarcia.github.io/tech-skills-br/');
    expect(settings['page_referrer']).toBe('https://example.test');
    expect(settings['cookie_prefix']).toBe('tsbr');
    expect(settings['cookie_path']).toBe('/tech-skills-br/');
    expect(settings['cookie_update']).toBe(false);
    expect(commands.filter((args) => args[0] === 'config')).toHaveLength(1);
    const event = commands.find((args) => args[0] === 'event');
    expect((event?.[2] as Record<string, unknown>)['tab']).toBe('vagas');
  });

  it('recusar mantém o site sem tag e permite mudar depois', () => {
    const app = runtime();

    app.service.choose('denied');
    expect(app.service.dialogOpen()).toBe(false);
    expect(app.scripts()).toHaveLength(0);
    app.service.openPreferences();
    expect(app.service.dialogOpen()).toBe(true);
    expect(app.service.dialogModal()).toBe(true);
    app.service.choose('granted');

    expect(app.scripts()).toHaveLength(1);
    expect(app.reload).not.toHaveBeenCalled();
  });

  it('escolha salva é respeitada', () => {
    const granted = runtime({ stored: saved('granted') });
    expect(granted.scripts()).toHaveLength(1);
    expect(granted.service.dialogOpen()).toBe(false);
    cleanupGlobals();
    vi.restoreAllMocks();
    TestBed.resetTestingModule();

    const denied = runtime({ stored: saved('denied') });
    expect(denied.scripts()).toHaveLength(0);
    expect(denied.service.dialogOpen()).toBe(false);
  });

  it.each([
    'broken',
    'null',
    saved('anything'),
    JSON.stringify({ value: 'granted', expiresAt: 1 }),
  ])('escolha inválida ou expirada não ativa medição (%s)', (stored) => {
    const app = runtime({ stored });

    expect(app.scripts()).toHaveLength(0);
    expect(app.commands()).toHaveLength(0);
    expect(app.service.dialogOpen()).toBe(true);
  });

  it('armazenamento bloqueado não impede aceitar ou recusar', () => {
    const app = runtime({ blockedStorage: true });

    app.service.choose('granted');
    app.service.choose('denied');

    expect(app.scripts()).toHaveLength(1);
    expect(app.reload).toHaveBeenCalledTimes(1);
  });

  it.each([{ hostname: '127.0.0.1' }, { hostname: 'localhost' }, { pathname: '/portfolio/' }])(
    'fora do endereço publicado não envia medição nem com aceite salvo (%o)',
    (options) => {
      const app = runtime({ ...options, stored: saved('granted') });

      app.service.selectTab('vagas');

      expect(app.service.production).toBe(false);
      expect(app.scripts()).toHaveLength(0);
      expect(app.commands()).toHaveLength(0);
    },
  );

  it('revogar bloqueia eventos e remove apenas cookies do projeto', () => {
    const app = runtime({ stored: saved('granted') });
    const cookieChanges: string[] = [];
    Object.defineProperty(document, 'cookie', {
      configurable: true,
      get: () => 'tsbr_ga=ours; tsbr_ga_C8HV127V85=ours; _ga=portfolio; another=value',
      set: (value: string) => cookieChanges.push(value),
    });
    const count = app.commands().length;

    app.service.choose('denied');
    app.service.selectTab('vagas');

    expect(app.commands().length).toBe(count);
    expect(app.reload).toHaveBeenCalledTimes(1);
    expect(win[`ga-disable-${measurementId}`]).toBe(true);
    expect(JSON.parse(app.storage.get(storageKey) ?? '{}').value).toBe('denied');
    expect(cookieChanges).toHaveLength(4);
    expect(
      cookieChanges.every((cookie) => cookie.startsWith('tsbr_') && cookie.includes('Max-Age=0')),
    ).toBe(true);
    expect(cookieChanges.every((cookie) => cookie.includes('Path=/tech-skills-br/'))).toBe(true);
  });

  it('revogação em outra aba interrompe a medição desta aba', () => {
    const app = runtime({ stored: saved('granted') });
    app.storage.set(storageKey, saved('denied'));

    window.dispatchEvent(new StorageEvent('storage', { key: storageKey }));

    expect(app.reload).toHaveBeenCalledTimes(1);
    expect(win[`ga-disable-${measurementId}`]).toBe(true);
    expect(app.service.consent()).toBe('denied');
  });

  it('aceite em outra aba inicia a medição e fecha o painel', () => {
    const app = runtime();
    expect(app.service.dialogOpen()).toBe(true);
    app.storage.set(storageKey, saved('granted'));

    window.dispatchEvent(new StorageEvent('storage', { key: storageKey }));

    expect(app.scripts()).toHaveLength(1);
    expect(app.service.dialogOpen()).toBe(false);
    expect(app.service.consent()).toBe('granted');
  });

  it('eventos aceitam só nomes de abas e destinos previstos', () => {
    const app = runtime({ stored: saved('granted') });

    app.service.selectTab('vagas');
    app.service.selectTab('vagas');
    app.service.selectTab('email@example.test');
    app.service.trackResource('job_source');
    app.service.trackResource('github');
    app.service.trackResource('kaggle');
    app.service.trackResource('huggingface');
    app.service.trackResource('email@example.test');
    const events = app.commands().filter((args) => args[0] === 'event');

    expect(
      events
        .filter((args) => args[1] === 'select_tab')
        .map((args) => (args[2] as Record<string, unknown>)['tab']),
    ).toEqual(['resumo', 'vagas']);
    expect(
      events
        .filter((args) => args[1] === 'click_resource')
        .map((args) => (args[2] as Record<string, unknown>)['resource']),
    ).toEqual(['job_source', 'github', 'kaggle', 'huggingface']);
    expect(
      events.every((args) => (args[2] as Record<string, unknown>)['send_to'] === measurementId),
    ).toBe(true);
    expect(JSON.stringify(events)).not.toContain('email@example.test');
  });

  it('não altera storage de escolha válida existente ao iniciar', () => {
    const app = runtime({ stored: saved('granted') });
    expect((app.service.consent() as ConsentValue | null) ?? null).toBe('granted');
  });
});
