import { DestroyRef, Injectable, inject, signal } from '@angular/core';
import { ANALYTICS_CONFIG, ANALYTICS_ENV, ANALYTICS_RESOURCES, ANALYTICS_TABS } from '../config';

export type ConsentValue = 'granted' | 'denied';

interface StoredConsent {
  value?: unknown;
  expiresAt?: unknown;
}

interface AnalyticsWindow extends Window {
  dataLayer?: unknown[];
  gtag?: (...args: unknown[]) => void;
}

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private readonly env = inject(ANALYTICS_ENV);
  private readonly destroyRef = inject(DestroyRef);
  private readonly win = window as unknown as AnalyticsWindow;

  readonly production =
    this.env.hostname === ANALYTICS_CONFIG.siteHostname &&
    this.env.pathname.startsWith(ANALYTICS_CONFIG.sitePath);
  readonly consent = signal<ConsentValue | null>(this.readConsent());
  readonly dialogOpen = signal(false);
  readonly dialogModal = signal(false);

  private started = false;
  private activeTab = 'resumo';

  constructor() {
    this.setGaDisabled(true);
    const onStorage = (event: StorageEvent) => this.onStorage(event);
    this.win.addEventListener('storage', onStorage);
    this.destroyRef.onDestroy(() => this.win.removeEventListener('storage', onStorage));

    const consent = this.consent();
    if (consent === 'granted') {
      this.start();
    } else if (!consent) {
      this.dialogOpen.set(true);
    }
  }

  openPreferences(): void {
    this.dialogModal.set(true);
    this.dialogOpen.set(true);
  }

  closeDialog(): void {
    this.dialogOpen.set(false);
    this.dialogModal.set(false);
  }

  choose(value: ConsentValue): void {
    this.consent.set(value);
    try {
      window.localStorage.setItem(
        ANALYTICS_CONFIG.storageKey,
        JSON.stringify({
          value,
          expiresAt: Date.now() + ANALYTICS_CONFIG.consentDurationMs,
        }),
      );
    } catch {
      /* Sem persistência, a escolha vale apenas nesta página. */
    }
    this.closeDialog();
    if (value === 'granted') {
      this.start();
    } else {
      this.setGaDisabled(true);
      this.clearAnalyticsCookies();
      // Remove a tag já carregada e seus eventos automáticos ao revogar.
      if (this.started) this.env.reload();
    }
  }

  selectTab(tab: string): void {
    if (!(ANALYTICS_TABS as readonly string[]).includes(tab) || tab === this.activeTab) return;
    this.activeTab = tab;
    this.track('select_tab', { tab });
  }

  trackResource(resource: string): void {
    if (!(ANALYTICS_RESOURCES as readonly string[]).includes(resource)) return;
    this.track('click_resource', { resource });
  }

  private readConsent(): ConsentValue | null {
    try {
      const raw = window.localStorage.getItem(ANALYTICS_CONFIG.storageKey);
      if (!raw) return null;
      const saved = JSON.parse(raw) as StoredConsent | null;
      if (
        saved !== null &&
        typeof saved === 'object' &&
        (saved.value === 'granted' || saved.value === 'denied') &&
        typeof saved.expiresAt === 'number' &&
        saved.expiresAt > Date.now()
      ) {
        return saved.value;
      }
    } catch {
      /* A escolha continua disponível mesmo sem armazenamento local. */
    }
    return null;
  }

  private track(name: string, parameters: Record<string, unknown>): void {
    if (!this.production || this.consent() !== 'granted' || !this.started) return;
    this.win.gtag?.('event', name, { send_to: ANALYTICS_CONFIG.measurementId, ...parameters });
  }

  private start(): void {
    if (!this.production || this.consent() !== 'granted' || this.started) return;
    this.started = true;
    this.setGaDisabled(false);
    const win = this.win;
    win.dataLayer = win.dataLayer || [];
    win.gtag = (...args: unknown[]) => {
      win.dataLayer?.push(args);
    };
    win.gtag('consent', 'default', {
      analytics_storage: 'denied',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied',
    });
    win.gtag('consent', 'update', { analytics_storage: 'granted' });
    win.gtag('js', new Date());
    let referrer = '';
    try {
      referrer = new URL(this.env.referrer).origin;
    } catch {
      /* Sem origem válida. */
    }
    win.gtag('config', ANALYTICS_CONFIG.measurementId, {
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      cookie_prefix: ANALYTICS_CONFIG.cookiePrefix,
      cookie_path: ANALYTICS_CONFIG.sitePath,
      cookie_domain: this.env.hostname,
      cookie_expires: ANALYTICS_CONFIG.consentDurationMs / 1000,
      cookie_update: false,
      page_location: this.env.origin + this.env.pathname,
      page_referrer: referrer,
    });
    const tag = document.createElement('script');
    tag.async = true;
    tag.src = `https://www.googletagmanager.com/gtag/js?id=${ANALYTICS_CONFIG.measurementId}`;
    document.head.appendChild(tag);
    this.track('select_tab', { tab: this.activeTab });
  }

  private clearAnalyticsCookies(): void {
    for (const item of document.cookie.split(';')) {
      const name = item.split('=')[0].trim();
      if (!name.startsWith(`${ANALYTICS_CONFIG.cookiePrefix}_`)) continue;
      for (const domain of ['', `; Domain=${this.env.hostname}`]) {
        document.cookie = `${name}=; Max-Age=0; Path=${ANALYTICS_CONFIG.sitePath}${domain}; SameSite=Lax`;
      }
    }
  }

  private onStorage(event: StorageEvent): void {
    if (event.key !== ANALYTICS_CONFIG.storageKey && event.key !== null) return;
    const consent = this.readConsent();
    this.consent.set(consent);
    if (consent === 'granted') {
      this.start();
    } else if (this.started) {
      this.setGaDisabled(true);
      this.clearAnalyticsCookies();
      this.env.reload();
    } else if (!consent && !this.dialogOpen()) {
      this.dialogModal.set(false);
      this.dialogOpen.set(true);
    }
    if (consent && this.dialogOpen()) {
      this.closeDialog();
    }
  }

  private setGaDisabled(disabled: boolean): void {
    (this.win as unknown as Record<string, unknown>)[
      `ga-disable-${ANALYTICS_CONFIG.measurementId}`
    ] = disabled;
  }
}
