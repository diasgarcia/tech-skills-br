import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import type { Vaga } from '../../core/api/api.types';
import { searchVagas } from '../../shared/search-text';

export const VAGAS_BATCH_SIZE = 50;
export const VAGAS_SEARCH_DEBOUNCE_MS = 300;

@Injectable({ providedIn: 'root' })
export class VagasStore {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  private fallbackCache: Vaga[] | null = null;
  private debounceTimer: ReturnType<typeof setTimeout> | null = null;
  private requestSeq = 0;

  readonly vagas = signal<Vaga[] | null>(null);
  readonly loading = signal(false);
  readonly loadingMore = signal(false);
  readonly error = signal(false);
  readonly fallbackMode = signal(false);
  readonly query = signal('');
  readonly modalidade = signal('');
  readonly visibleCount = signal(VAGAS_BATCH_SIZE);
  readonly total = signal(0);
  readonly currentPage = signal(1);
  readonly hasNextPage = signal(false);

  readonly filtered = computed(() => {
    const data = this.vagas();
    if (data === null) return [];
    if (!this.fallbackMode()) return data;
    return searchVagas(data, this.query(), this.modalidade());
  });

  readonly totalCount = computed(() =>
    this.fallbackMode() ? this.filtered().length : this.total(),
  );

  readonly visible = computed(() => {
    if (!this.fallbackMode()) return this.vagas() ?? [];
    return this.filtered().slice(0, this.visibleCount());
  });

  readonly hasMore = computed(() =>
    this.fallbackMode() ? this.visibleCount() < this.filtered().length : this.hasNextPage(),
  );

  constructor() {
    this.destroyRef.onDestroy(() => this.clearDebounce());
  }

  async load(): Promise<void> {
    if (this.vagas() !== null || this.loading()) return;
    await this.fetchServerPage(1, false);
  }

  setQuery(value: string): void {
    this.query.set(value);
    if (this.fallbackMode()) {
      this.resetBatch();
      return;
    }
    this.clearDebounce();
    this.debounceTimer = setTimeout(() => {
      this.debounceTimer = null;
      void this.fetchServerPage(1, false);
    }, VAGAS_SEARCH_DEBOUNCE_MS);
  }

  setModalidade(value: string): void {
    this.clearDebounce();
    this.modalidade.set(value);
    if (this.fallbackMode()) {
      this.resetBatch();
      return;
    }
    void this.fetchServerPage(1, false);
  }

  showMore(): void {
    if (this.fallbackMode()) {
      if (this.visibleCount() >= this.filtered().length) return;
      this.visibleCount.update((count) => count + VAGAS_BATCH_SIZE);
      return;
    }
    if (!this.hasNextPage() || this.loading() || this.loadingMore()) return;
    void this.fetchServerPage(this.currentPage() + 1, true);
  }

  resetBatch(): void {
    this.visibleCount.set(VAGAS_BATCH_SIZE);
  }

  private clearDebounce(): void {
    if (this.debounceTimer !== null) {
      clearTimeout(this.debounceTimer);
      this.debounceTimer = null;
    }
  }

  private async fetchServerPage(page: number, append: boolean): Promise<void> {
    const seq = ++this.requestSeq;
    if (append) {
      this.loadingMore.set(true);
    } else {
      this.loading.set(true);
      this.error.set(false);
    }

    try {
      const response = await firstValueFrom(
        this.api.searchVagasV2({
          q: this.query(),
          modalidade: this.modalidade(),
          page,
          limit: VAGAS_BATCH_SIZE,
        }),
      );
      if (seq !== this.requestSeq) return;

      this.fallbackMode.set(false);
      this.error.set(false);
      this.currentPage.set(response.paginacao.pagina);
      this.total.set(response.paginacao.total);
      this.hasNextPage.set(response.paginacao.tem_proxima);

      if (append) {
        this.vagas.update((atual) => this.mergeUniqueVagas(atual ?? [], response.dados));
      } else {
        this.vagas.set(response.dados);
      }
    } catch (apiError) {
      if (seq !== this.requestSeq) return;
      console.error('API v2 indisponível, acionando fallback para vagas-recentes.json:', apiError);
      await this.activateFallback(seq);
    } finally {
      if (seq === this.requestSeq) {
        this.loading.set(false);
        this.loadingMore.set(false);
      }
    }
  }

  private async activateFallback(seq: number): Promise<void> {
    try {
      const data = this.fallbackCache ?? (await firstValueFrom(this.api.getVagasRecentes()));
      if (seq !== this.requestSeq) return;
      if (!Array.isArray(data)) {
        throw new Error('Formato inválido nas vagas recentes');
      }
      this.fallbackCache = data;
      this.fallbackMode.set(true);
      this.error.set(false);
      this.vagas.set(data);
      this.resetBatch();
    } catch (fallbackError) {
      if (seq !== this.requestSeq) return;
      console.error('Erro ao carregar vagas recentes (fallback):', fallbackError);
      this.fallbackMode.set(false);
      this.vagas.set(null);
      this.total.set(0);
      this.hasNextPage.set(false);
      this.error.set(true);
    }
  }

  private mergeUniqueVagas(existing: Vaga[], incoming: Vaga[]): Vaga[] {
    const seenIds = new Set(existing.map((item) => item.id).filter((id) => id !== undefined));
    const uniqueIncoming = incoming.filter(
      (item) => item.id === undefined || !seenIds.has(item.id),
    );
    return [...existing, ...uniqueIncoming];
  }
}
