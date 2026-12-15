import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';
import { MatTableModule } from '@angular/material/table';
import { Bar } from '../../../shared/ui/bar/bar';

export interface SummaryRow {
  label: string;
  vagas: number;
  percentual: number;
  bold?: boolean;
}

@Component({
  selector: 'app-summary-table',
  imports: [MatTableModule, Bar],
  templateUrl: './summary-table.html',
  styleUrl: './summary-table.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SummaryTable {
  readonly labelHeader = input.required<string>();
  readonly rows = input.required<readonly SummaryRow[]>();
  readonly color = input('var(--accent)');
  readonly clickable = input(false);
  readonly rowSelected = output<string>();

  protected readonly displayedColumns = ['label', 'vagas', 'percentual', 'bar'];
  protected readonly trackByRow = (_: number, row: SummaryRow) => row.label;
}
