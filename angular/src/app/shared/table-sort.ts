import { signal } from '@angular/core';

export type SortDirection = 'asc' | 'desc';

export function compareText(a: string | null | undefined, b: string | null | undefined): number {
  const cleanA = (a ?? '').trim();
  const cleanB = (b ?? '').trim();
  const emptyA = !cleanA || cleanA === '—';
  const emptyB = !cleanB || cleanB === '—';
  if (emptyA && emptyB) return 0;
  if (emptyA) return 1;
  if (emptyB) return -1;
  return cleanA.localeCompare(cleanB, 'es', { numeric: true, sensitivity: 'base' });
}

export function compareNumber(
  a: number | string | null | undefined,
  b: number | string | null | undefined,
): number {
  const missingA = a === null || a === undefined || a === '';
  const missingB = b === null || b === undefined || b === '';
  if (missingA && missingB) return 0;
  if (missingA) return 1;
  if (missingB) return -1;
  const numA = Number(a);
  const numB = Number(b);
  if (Number.isNaN(numA) && Number.isNaN(numB)) return 0;
  if (Number.isNaN(numA)) return 1;
  if (Number.isNaN(numB)) return -1;
  return numA - numB;
}

export interface TableSorter<T, K extends string> {
  readonly column: ReturnType<typeof signal<K | null>>;
  readonly direction: ReturnType<typeof signal<SortDirection>>;
  toggle(col: K): void;
  isActive(col: K): boolean;
  icon(col: K): string;
  ariaSort(col: K): 'ascending' | 'descending' | 'none';
  sort(items: readonly T[]): T[];
}

export function createTableSorter<T, K extends string>(
  comparators: Record<K, (a: T, b: T, factor: 1 | -1) => number>,
  tieBreaker?: (a: T, b: T) => number,
): TableSorter<T, K> {
  const column = signal<K | null>(null);
  const direction = signal<SortDirection>('asc');

  return {
    column,
    direction,
    toggle(col: K): void {
      if (column() === col) {
        direction.update((d) => (d === 'asc' ? 'desc' : 'asc'));
      } else {
        column.set(col);
        direction.set('asc');
      }
    },
    isActive(col: K): boolean {
      return column() === col;
    },
    icon(col: K): string {
      if (column() !== col) {
        return '⇅';
      }
      return direction() === 'asc' ? '▲' : '▼';
    },
    ariaSort(col: K): 'ascending' | 'descending' | 'none' {
      if (column() !== col) {
        return 'none';
      }
      return direction() === 'asc' ? 'ascending' : 'descending';
    },
    sort(items: readonly T[]): T[] {
      const col = column();
      if (!col) {
        return [...items];
      }
      const factor: 1 | -1 = direction() === 'asc' ? 1 : -1;
      const cmpFn = comparators[col];
      return [...items].sort((a, b) => {
        const res = cmpFn(a, b, factor);
        if (res !== 0) {
          return res;
        }
        return tieBreaker ? tieBreaker(a, b) : 0;
      });
    },
  };
}
