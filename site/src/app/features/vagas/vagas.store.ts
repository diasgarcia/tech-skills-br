import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import type { Vaga } from '../../core/api/api.types';
import { searchVagas } from '../../shared/search-text';

export const VAGAS_BATCH_SIZE = 50;

@Injectable({ providedIn: 'root' })
export class VagasStore {
  private readonly api = inject(ApiService);

  readonly vagas = signal<Vaga[] | null>(null);
  readonly loading = signal(false);
  readonly error = signal(false);
  readonly query = signal('');
  readonly modalidade = signal('');
  readonly visibleCount = signal(VAGAS_BATCH_SIZE);

  readonly filtered = computed(() => {
    const data = this.vagas();
    if (data === null) return [];
    return searchVagas(data, this.query(), this.modalidade());
  });

  readonly visible = computed(() => this.filtered().slice(0, this.visibleCount()));
  readonly hasMore = computed(() => this.visibleCount() < this.filtered().length);

  async load(): Promise<void> {
    if (this.vagas() !== null || this.loading()) return;
    this.loading.set(true);
    this.error.set(false);
    try {
      const data = await firstValueFrom(this.api.getVagasRecentes());
      if (!Array.isArray(data)) {
        throw new Error('Formato inválido nas vagas recentes');
      }
      this.vagas.set(data);
    } catch (error) {
      console.error('Erro ao carregar vagas recentes:', error);
      this.error.set(true);
    } finally {
      this.loading.set(false);
    }
  }

  setQuery(value: string): void {
    this.query.set(value);
    this.resetBatch();
  }

  setModalidade(value: string): void {
    this.modalidade.set(value);
    this.resetBatch();
  }

  showMore(): void {
    if (this.visibleCount() >= this.filtered().length) return;
    this.visibleCount.update((count) => count + VAGAS_BATCH_SIZE);
  }

  resetBatch(): void {
    this.visibleCount.set(VAGAS_BATCH_SIZE);
  }
}
