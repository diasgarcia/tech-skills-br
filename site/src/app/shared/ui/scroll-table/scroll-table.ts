import { ChangeDetectionStrategy, Component, ElementRef, output, viewChild } from '@angular/core';

@Component({
  selector: 'app-scroll-table',
  imports: [],
  templateUrl: './scroll-table.html',
  styleUrl: './scroll-table.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ScrollTable {
  readonly scrolled = output<Event>();

  private readonly scrollElement = viewChild.required<ElementRef<HTMLDivElement>>('scroll');

  scrollToTop(): void {
    this.scrollElement().nativeElement.scrollTop = 0;
  }

  get element(): HTMLDivElement {
    return this.scrollElement().nativeElement;
  }
}
