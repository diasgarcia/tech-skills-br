import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  signal,
} from '@angular/core';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatTableModule } from '@angular/material/table';
import { ApiService } from '../../../core/api/api.service';
import type { AreaSkills } from '../../../core/api/api.types';
import { Badge } from '../../../shared/ui/badge/badge';
import { Bar } from '../../../shared/ui/bar/bar';
import { Card } from '../../../shared/ui/card/card';
import { ScrollTable } from '../../../shared/ui/scroll-table/scroll-table';
import { safeApiRelativeHref } from './safe-api-href';

interface AreaSkillRow {
  posicao: number;
  nome: string;
  grupo: string;
  vagas: number;
  percentual: number;
}

@Component({
  selector: 'app-areas-explorer',
  imports: [MatFormFieldModule, MatSelectModule, MatTableModule, Badge, Bar, Card, ScrollTable],
  templateUrl: './areas-explorer.html',
  styleUrl: './areas-explorer.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AreasExplorer {
  private readonly api = inject(ApiService);
  private readonly chosenArea = signal<string | null>(null);

  readonly initialArea = input<string | null>(null);

  protected readonly displayedColumns = ['posicao', 'nome', 'grupo', 'vagas', 'percentual', 'bar'];
  protected readonly trackBySkill = (_: number, item: AreaSkillRow) => item.nome;
  protected readonly areas = computed(() => this.api.areas() ?? []);

  protected readonly currentArea = computed<string | null>(() => {
    const areas = this.areas();
    const chosen = this.chosenArea();
    if (chosen && areas.some((item) => item.area === chosen)) return chosen;
    return areas.length ? areas[0].area : null;
  });

  protected readonly currentAreaMeta = computed(
    () => this.areas().find((item) => item.area === this.currentArea()) ?? null,
  );

  protected readonly areaInfo = computed<AreaSkills>(() => {
    const area = this.currentArea();
    const info = area ? this.api.resumo()?.skills_by_area?.[area] : undefined;
    return info ?? { total_vagas: 0, vagas_com_tech: 0, skills: [] };
  });

  protected readonly baseSkills = computed(() => {
    const info = this.areaInfo();
    return info.skills?.length ? info.vagas_com_tech || 0 : 0;
  });

  protected readonly apiHref = computed(() =>
    safeApiRelativeHref(this.currentAreaMeta()?.endpoint),
  );

  protected readonly skillRows = computed<AreaSkillRow[]>(() =>
    (this.areaInfo().skills ?? []).map((skill, index) => ({
      posicao: index + 1,
      nome: skill.nome,
      grupo: skill.grupo,
      vagas: skill.vagas,
      percentual: skill.percentual,
    })),
  );

  constructor() {
    effect(() => {
      const target = this.initialArea();
      if (target) this.chosenArea.set(target);
    });
  }

  protected onAreaChange(value: string): void {
    this.chosenArea.set(value);
  }
}
