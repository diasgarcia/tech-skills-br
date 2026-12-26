import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { forkJoin, firstValueFrom, map, type Observable } from 'rxjs';
import { API_ENDPOINTS } from '../config';
import type { Area, PaginaVagasV2, Resumo, Tecnologia, Vaga, VagasV2Query } from './api.types';

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);

  readonly loading = signal(false);
  readonly error = signal(false);
  readonly resumo = signal<Resumo | null>(null);
  readonly tecnologias = signal<Tecnologia[] | null>(null);
  readonly areas = signal<Area[] | null>(null);

  async load(): Promise<void> {
    if (this.loading()) return;
    this.loading.set(true);
    this.error.set(false);
    try {
      const { resumo, tecnologias, areas } = await firstValueFrom(
        forkJoin({
          resumo: this.http.get<unknown>(API_ENDPOINTS.resumo),
          tecnologias: this.http.get<unknown>(API_ENDPOINTS.tecnologias),
          areas: this.http.get<unknown>(API_ENDPOINTS.areas),
        }),
      );
      if (!isPlainObject(resumo) || !Array.isArray(tecnologias) || !Array.isArray(areas)) {
        throw new Error('Formato inválido nos dados da API estática');
      }
      this.resumo.set(resumo as Resumo);
      this.tecnologias.set(tecnologias as Tecnologia[]);
      this.areas.set(areas as Area[]);
    } catch (error) {
      console.error('Erro ao carregar dados da API estática:', error);
      this.error.set(true);
    } finally {
      this.loading.set(false);
    }
  }

  getVagasRecentes(): Observable<Vaga[]> {
    return this.http.get<unknown>(API_ENDPOINTS.vagasRecentes).pipe(
      map((data) => {
        if (!Array.isArray(data)) {
          throw new Error('Formato inválido nas vagas recentes');
        }
        return data as Vaga[];
      }),
    );
  }

  searchVagasV2(query: VagasV2Query = {}): Observable<PaginaVagasV2> {
    let params = new HttpParams();
    for (const [key, rawValue] of Object.entries(query)) {
      if (rawValue === undefined || rawValue === null) continue;
      const value = typeof rawValue === 'string' ? rawValue.trim() : String(rawValue);
      if (value !== '') {
        params = params.set(key, value);
      }
    }

    return this.http.get<unknown>(API_ENDPOINTS.vagasV2, { params }).pipe(
      map((data) => {
        if (
          !isPlainObject(data) ||
          !Array.isArray(data['dados']) ||
          !isPlainObject(data['paginacao'])
        ) {
          throw new Error('Formato inválido na resposta da API v2 de vagas');
        }
        const paginacao = data['paginacao'];
        if (
          typeof paginacao['pagina'] !== 'number' ||
          typeof paginacao['limite'] !== 'number' ||
          typeof paginacao['total'] !== 'number' ||
          typeof paginacao['total_paginas'] !== 'number' ||
          typeof paginacao['tem_proxima'] !== 'boolean'
        ) {
          throw new Error('Metadados de paginação inválidos na API v2 de vagas');
        }
        return data as unknown as PaginaVagasV2;
      }),
    );
  }
}
