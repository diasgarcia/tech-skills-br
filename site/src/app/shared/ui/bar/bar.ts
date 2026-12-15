import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

@Component({
  selector: 'app-bar',
  imports: [],
  templateUrl: './bar.html',
  styleUrl: './bar.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Bar {
  readonly percent = input<number | string | null | undefined>(0);
  readonly color = input('var(--accent)');

  protected readonly width = computed(() => {
    const value = Number(this.percent());
    return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
  });
}
