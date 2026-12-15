import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatTableModule } from '@angular/material/table';
import { ApiService } from '../../../core/api/api.service';
import type { Tecnologia } from '../../../core/api/api.types';
import { Badge } from '../../../shared/ui/badge/badge';
import { Bar } from '../../../shared/ui/bar/bar';
import { Card } from '../../../shared/ui/card/card';
import { ScrollTable } from '../../../shared/ui/scroll-table/scroll-table';

@Component({
  selector: 'app-skills-ranking',
  imports: [MatFormFieldModule, MatInputModule, MatTableModule, Badge, Bar, Card, ScrollTable],
  templateUrl: './skills-ranking.html',
  styleUrl: './skills-ranking.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SkillsRanking {
  private readonly api = inject(ApiService);

  protected readonly query = signal('');
  protected readonly displayedColumns = ['posicao', 'nome', 'grupo', 'vagas', 'percentual', 'bar'];
  protected readonly trackBySkill = (_: number, item: Tecnologia) => item.nome;

  protected readonly items = computed(() => {
    const query = this.query().toLowerCase().trim();
    const items = this.api.tecnologias() ?? [];
    if (!query) return items;
    return items.filter(
      (t) =>
        String(t.nome || '')
          .toLowerCase()
          .includes(query) ||
        String(t.grupo || '')
          .toLowerCase()
          .includes(query),
    );
  });

  protected onQuery(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  protected clearQuery(): void {
    this.query.set('');
  }
}
