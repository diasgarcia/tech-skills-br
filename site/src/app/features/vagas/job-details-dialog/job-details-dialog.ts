import { ChangeDetectionStrategy, Component, computed, inject, input, output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import type { Vaga } from '../../../core/api/api.types';
import { AnalyticsLink } from '../../../core/analytics/analytics-link.directive';
import { normalizeSearchText } from '../../../shared/search-text';
import { safeExternalUrl } from '../../../shared/safe-url';
import { Badge } from '../../../shared/ui/badge/badge';

interface DialogTag {
  text: string;
  title: string;
}

interface DialogField {
  label: string;
  value: string | null | undefined;
}

@Component({
  selector: 'app-job-details-dialog',
  imports: [MatButtonModule, Badge, AnalyticsLink],
  templateUrl: './job-details-dialog.html',
  styleUrl: './job-details-dialog.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: {
    '[attr.id]': '"job-details"',
    '[attr.role]': 'isHover() ? "dialog" : null',
    '[attr.aria-labelledby]': 'isHover() ? "job-details-title" : null',
    '[class.hover-panel]': 'isHover()',
  },
})
export class JobDetailsDialog {
  private readonly dialogRef = inject<MatDialogRef<JobDetailsDialog> | null>(MatDialogRef, {
    optional: true,
  });
  private readonly dialogData = inject<Vaga | null>(MAT_DIALOG_DATA, { optional: true });

  readonly vagaInput = input<Vaga | null>(null);
  readonly closeRequested = output<void>();

  readonly isHover = computed(() => this.dialogRef === null);

  protected readonly vaga = computed<Vaga>(() => this.vagaInput() ?? this.dialogData ?? {});
  protected readonly title = computed(() => this.vaga().titulo || 'Vaga');
  protected readonly company = computed(() => this.vaga().empresa || 'Confidencial');

  protected readonly tags = computed<DialogTag[]>(() => {
    const vaga = this.vaga();
    const tags: DialogTag[] = [];
    if (vaga.senioridade) {
      tags.push({ text: vaga.senioridade, title: '' });
    }
    if (vaga.modalidade) {
      const hasOrigin =
        typeof vaga.modalidade_declarada === 'boolean' &&
        normalizeSearchText(vaga.modalidade) !== 'nao informado';
      const modText = hasOrigin
        ? `${vaga.modalidade} · ${vaga.modalidade_declarada ? 'declarada' : 'inferida'}`
        : vaga.modalidade;
      const title = hasOrigin
        ? vaga.modalidade_declarada
          ? 'Modalidade informada oficialmente pelo portal.'
          : 'Modalidade inferida a partir do texto ou localização do anúncio.'
        : '';
      tags.push({ text: modText, title });
    }
    return tags;
  });

  protected readonly fields = computed<DialogField[]>(() => {
    const vaga = this.vaga();
    return [
      { label: 'Área', value: vaga.area },
      { label: 'Localidade', value: vaga.localidade },
      {
        label: 'Região / polo',
        value: [vaga.regiao, vaga.polo]
          .filter((value): value is string => Boolean(value))
          .join(' / '),
      },
      { label: 'Publicação', value: vaga.data_publicacao },
      { label: 'Fonte', value: vaga.fonte },
    ];
  });

  protected readonly skills = computed<string[]>(() => {
    const tecnologias = this.vaga().tecnologias;
    return Array.isArray(tecnologias) ? tecnologias : [];
  });

  protected readonly sourceUrl = computed(() => safeExternalUrl(this.vaga().url));

  protected close(): void {
    if (this.dialogRef) {
      this.dialogRef.close();
    } else {
      this.closeRequested.emit();
    }
  }
}
