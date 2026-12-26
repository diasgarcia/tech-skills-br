import { Overlay, OverlayRef } from '@angular/cdk/overlay';
import { ComponentPortal } from '@angular/cdk/portal';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatTableModule } from '@angular/material/table';
import { MatTooltipModule } from '@angular/material/tooltip';
import type { Vaga } from '../../../core/api/api.types';
import { AnalyticsLink } from '../../../core/analytics/analytics-link.directive';
import { safeExternalUrl } from '../../../shared/safe-url';
import { Badge } from '../../../shared/ui/badge/badge';
import { Card } from '../../../shared/ui/card/card';
import { ScrollTable } from '../../../shared/ui/scroll-table/scroll-table';
import { JobDetailsDialog } from '../job-details-dialog/job-details-dialog';
import { VagasStore } from '../vagas.store';
import { calculateHoverPlacement } from './hover-placement';
import { displayJobLocation } from './job-location';

interface SelectedJob {
  vaga: Vaga;
  trigger: HTMLButtonElement;
  modal: boolean;
}

@Component({
  selector: 'app-vagas-explorer',
  imports: [
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatTableModule,
    MatTooltipModule,
    Badge,
    Card,
    ScrollTable,
    AnalyticsLink,
  ],
  templateUrl: './vagas-explorer.html',
  styleUrl: './vagas-explorer.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: {
    '(document:keydown.escape)': 'onEscape()',
    '(window:resize)': 'onResize()',
  },
})
export class VagasExplorer {
  private readonly dialog = inject(MatDialog);
  private readonly overlay = inject(Overlay);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly store = inject(VagasStore);
  protected readonly searchHelp =
    'Busque por título, empresa, área, tecnologia, cidade ou fonte (ex.: qa ourinhos playwright, linkedin). Combine termos com espaço.';
  protected readonly displayedColumns = ['titulo', 'empresa', 'area', 'local', 'link'];
  protected readonly trackByJob = (index: number, vaga: Vaga) =>
    vaga.id ?? vaga.url ?? `${vaga.titulo ?? ''}-${index}`;
  protected readonly selected = signal<SelectedJob | null>(null);

  private readonly scrollTable = viewChild(ScrollTable);
  private hoverRef: OverlayRef | null = null;
  private hoverCleanup: (() => void) | null = null;
  private modalRef: MatDialogRef<JobDetailsDialog> | null = null;
  private closeTimer: ReturnType<typeof setTimeout> | null = null;

  protected readonly countInfo = computed(() => {
    if (this.store.loading()) return 'Carregando vagas...';
    if (this.store.error()) return 'Não foi possível carregar as vagas. Tente novamente.';
    if (this.store.vagas() !== null) {
      if (this.store.fallbackMode()) {
        return `Exibindo ${this.store.totalCount()} vagas recentes encontradas`;
      }
      return `Exibindo ${this.store.visible().length} de ${this.store.totalCount()} vagas encontradas`;
    }
    return '';
  });

  constructor() {
    void this.store.load();
    this.destroyRef.onDestroy(() => this.destroy());
  }

  protected onQuery(event: Event): void {
    this.store.setQuery((event.target as HTMLInputElement).value);
    this.resetVagasView();
  }

  protected clearQuery(): void {
    this.store.setQuery('');
    this.resetVagasView();
  }

  protected onModalidade(value: unknown): void {
    if (typeof value !== 'string') return;
    this.store.setModalidade(value);
    this.resetVagasView();
  }

  protected onScroll(event: Event): void {
    if (!this.selected()?.modal) this.closeDetails();
    const scroll = event.target as HTMLElement;
    if (scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight <= 200) {
      this.store.showMore();
    }
  }

  protected locationOf(vaga: Vaga) {
    return displayJobLocation(vaga);
  }

  protected urlOf(vaga: Vaga): string | null {
    return safeExternalUrl(vaga.url);
  }

  protected isActive(vaga: Vaga): boolean {
    return this.selected()?.vaga === vaga;
  }

  protected openModal(vaga: Vaga, trigger: HTMLButtonElement): void {
    this.cancelClose();
    this.disposeHover();
    this.closeModal();
    this.selected.set({ vaga, trigger, modal: true });

    const ref = this.dialog.open(JobDetailsDialog, {
      data: vaga,
      panelClass: 'job-details-dialog',
      backdropClass: 'job-details-backdrop',
      width: 'min(430px, calc(100vw - 24px))',
      maxWidth: 'none',
      ariaLabelledBy: 'job-details-title',
    });
    this.modalRef = ref;
    ref.afterClosed().subscribe(() => {
      if (this.modalRef === ref) {
        this.modalRef = null;
        if (this.selected()?.modal) this.selected.set(null);
      }
    });
  }

  protected onTriggerEnter(vaga: Vaga, trigger: HTMLButtonElement, event: PointerEvent): void {
    if (event.pointerType === 'touch') return;
    if (!window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    if (this.selected()?.modal) return;
    this.cancelClose();
    this.disposeHover();
    this.selected.set({ vaga, trigger, modal: false });
    this.attachHover(vaga, trigger);
  }

  protected scheduleClose(): void {
    if (this.selected()?.modal) return;
    this.cancelClose();
    this.closeTimer = setTimeout(() => {
      if (!this.selected()?.modal) {
        this.disposeHover();
        this.selected.set(null);
      }
    }, 200);
  }

  protected cancelClose(): void {
    if (this.closeTimer !== null) {
      clearTimeout(this.closeTimer);
      this.closeTimer = null;
    }
  }

  protected closeDetails(): void {
    this.cancelClose();
    this.disposeHover();
    this.closeModal();
    this.selected.set(null);
  }

  protected onEscape(): void {
    if (this.selected()?.modal) return;
    if (this.selected()) this.closeDetails();
  }

  protected onResize(): void {
    if (this.selected()) this.closeDetails();
  }

  private resetVagasView(): void {
    this.closeDetails();
    this.scrollTable()?.scrollToTop();
  }

  private attachHover(vaga: Vaga, trigger: HTMLButtonElement): void {
    const overlayRef = this.overlay.create({
      hasBackdrop: false,
      panelClass: 'job-details-hover-panel',
      scrollStrategy: this.overlay.scrollStrategies.noop(),
    });
    const componentRef = overlayRef.attach(new ComponentPortal(JobDetailsDialog));
    componentRef.setInput('vagaInput', vaga);
    componentRef.changeDetectorRef.detectChanges();
    overlayRef.updateSize({ width: 'min(430px, calc(100vw - 24px))' });

    const pane = overlayRef.overlayElement;
    const panel = pane.getBoundingClientRect();
    const anchor = trigger.getBoundingClientRect();
    const placement = calculateHoverPlacement(anchor, panel, {
      width: window.innerWidth,
      height: window.innerHeight,
    });
    if (placement.maxHeight !== null) {
      const details = pane.querySelector<HTMLElement>('.job-details');
      if (details) details.style.maxHeight = `${placement.maxHeight}px`;
    }
    overlayRef.updatePositionStrategy(
      this.overlay.position().global().left(`${placement.left}px`).top(`${placement.top}px`),
    );
    overlayRef.updatePosition();

    const onEnter = () => this.cancelClose();
    const onLeave = () => this.scheduleClose();
    pane.addEventListener('pointerenter', onEnter);
    pane.addEventListener('pointerleave', onLeave);
    const closeSub = componentRef.instance.closeRequested.subscribe(() => this.closeDetails());

    this.hoverRef = overlayRef;
    this.hoverCleanup = () => {
      pane.removeEventListener('pointerenter', onEnter);
      pane.removeEventListener('pointerleave', onLeave);
      closeSub.unsubscribe();
    };
  }

  private disposeHover(): void {
    this.hoverCleanup?.();
    this.hoverCleanup = null;
    this.hoverRef?.dispose();
    this.hoverRef = null;
  }

  private closeModal(): void {
    this.modalRef?.close();
    this.modalRef = null;
  }

  private destroy(): void {
    this.cancelClose();
    this.disposeHover();
    this.closeModal();
  }
}
