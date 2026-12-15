import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterRenderEffect,
  inject,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { AnalyticsService } from '../../../core/analytics/analytics.service';

type DialogMode = 'closed' | 'popup' | 'modal';

@Component({
  selector: 'app-consent-dialog',
  imports: [MatButtonModule],
  templateUrl: './consent-dialog.html',
  styleUrl: './consent-dialog.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ConsentDialog {
  protected readonly analytics = inject(AnalyticsService);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('dialog');
  private dialogMode: DialogMode = 'closed';
  private syncing = false;

  constructor() {
    afterRenderEffect(() => {
      const open = this.analytics.dialogOpen();
      const modal = this.analytics.dialogModal();
      const desired: DialogMode = open ? (modal ? 'modal' : 'popup') : 'closed';
      if (desired === this.dialogMode) return;
      this.syncDialog(desired);
    });
  }

  protected accept(): void {
    this.analytics.choose('granted');
  }

  protected reject(): void {
    this.analytics.choose('denied');
  }

  protected onNativeClose(): void {
    if (this.syncing) return;
    const el = this.dialog().nativeElement;
    if (!el.open) {
      this.dialogMode = 'closed';
      this.analytics.closeDialog();
    }
  }

  private syncDialog(desired: DialogMode): void {
    const el = this.dialog().nativeElement;
    this.syncing = true;
    try {
      if (this.dialogMode !== 'closed' && el.open) {
        el.close();
      }
      if (desired === 'popup') {
        el.show();
      } else if (desired === 'modal') {
        el.showModal();
      }
      this.dialogMode = desired;
    } finally {
      this.syncing = false;
    }
  }
}
