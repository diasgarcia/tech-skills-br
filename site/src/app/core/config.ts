import { InjectionToken } from '@angular/core';

export const API_ENDPOINTS = {
  resumo: 'api/resumo.json',
  tecnologias: 'api/tecnologias.json',
  areas: 'api/areas.json',
  vagasRecentes: 'api/vagas-recentes.json',
  vagasV2: 'api/v2/vagas',
  filtrosV2: 'api/v2/filtros',
  healthV2: 'api/v2/health',
  docsV2: 'api/v2/docs',
  openApiV2: 'api/v2/openapi.json',
} as const;

export const ANALYTICS_CONFIG = {
  measurementId: 'G-C8HV127V85',
  storageKey: 'tech-skills-br.analytics-consent.v1',
  consentDurationMs: 180 * 24 * 60 * 60 * 1000,
  cookiePrefix: 'tsbr',
  sitePath: '/',
  siteHostname: 'techskillsbr.diasgarcia.com',
} as const;

export const ANALYTICS_TABS = ['resumo', 'skills', 'areas', 'vagas', 'api', 'sobre'] as const;
export const ANALYTICS_RESOURCES = ['job_source', 'github', 'kaggle', 'huggingface'] as const;

export interface AnalyticsEnvironment {
  hostname: string;
  pathname: string;
  origin: string;
  referrer: string;
  reload(): void;
}

export const ANALYTICS_ENV = new InjectionToken<AnalyticsEnvironment>('ANALYTICS_ENV', {
  providedIn: 'root',
  factory: () => ({
    hostname: window.location.hostname,
    pathname: window.location.pathname,
    origin: window.location.origin,
    referrer: document.referrer,
    reload: () => window.location.reload(),
  }),
});
