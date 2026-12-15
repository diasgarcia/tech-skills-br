import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import type { Resumo } from '../../../core/api/api.types';
import { Card } from '../../../shared/ui/card/card';

interface TopSkill {
  nome: string;
  countText: string;
  title: string;
}

interface TopModalidade {
  title: string;
  value: string;
  sub: string;
}

@Component({
  selector: 'app-kpi-cards',
  imports: [Card],
  templateUrl: './kpi-cards.html',
  styleUrl: './kpi-cards.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class KpiCards {
  readonly resumo = input<Resumo | null>(null);

  protected readonly totalText = computed(() => {
    const resumo = this.resumo();
    if (!resumo) return '--';
    return (resumo.metadados?.total_vagas ?? 0).toLocaleString('pt-BR');
  });

  protected readonly periodText = computed(() => {
    const resumo = this.resumo();
    if (!resumo) return '--';
    const periodo = resumo.metadados?.periodo;
    return periodo ? `Período: ${periodo}` : '';
  });

  protected readonly empresasText = computed(() => {
    const resumo = this.resumo();
    if (!resumo) return '--';
    return (resumo.metadados?.total_empresas ?? 0).toLocaleString('pt-BR');
  });

  protected readonly topSkill = computed<TopSkill>(() => {
    const presenca = this.resumo()?.habilidade_entre_areas;
    if (!presenca) {
      return { nome: '--', countText: '--', title: '' };
    }
    const media = presenca.media_percentual.toLocaleString('pt-BR', {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    return {
      nome: presenca.nome,
      countText: `Presença média por área: ${media}%`,
      title: `Aparece em ${presenca.areas} de ${presenca.total_areas} áreas. Cada área tem o mesmo peso na média, incluindo áreas sem menção e vagas sem habilidades. Não é o percentual da base inteira.`,
    };
  });

  protected readonly topModalidade = computed<TopModalidade>(() => {
    const modalidades = this.resumo()?.modalidades ?? [];
    if (modalidades.length === 0) {
      return { title: 'Modalidade Dominante', value: '--', sub: '--' };
    }
    const topMod = modalidades[0];
    return {
      title: `Modalidade: ${topMod.modalidade}`,
      value: `${topMod.percentual}%`,
      sub: `${topMod.vagas.toLocaleString('pt-BR')} vagas nesta modalidade`,
    };
  });
}
