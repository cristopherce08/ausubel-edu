import { Component, computed, input, signal } from '@angular/core';

export interface Bin {low: number; high: number; count: number}
export interface Box {low: number; high: number; q1: number; median: number; q3: number; outliers: number[]}
export interface Point {x: number; y: number; label?: string}
type Mode = 'histogram' | 'qq' | 'box' | 'trajectory' | 'effect' | 'frequency';

@Component({selector:'ae-analysis-chart', templateUrl:'./analysis-charts.component.html', styleUrl:'./analysis-charts.component.scss'})
export class AnalysisChartComponent {
  readonly title = input.required<string>();
  readonly subtitle = input('');
  readonly axisLabel = input('');
  readonly mode = input.required<Mode>();
  readonly bins = input<Bin[]>([]);
  readonly summary = input<Box | null>(null);
  readonly points = input<Point[]>([]);
  readonly pairs = input<number[][]>([]);
  protected readonly selected = signal<number | null>(null);
  protected readonly empty = computed(() => {
    const mode = this.mode();
    if (mode === 'box') return !this.summary();
    if (mode === 'trajectory') return !this.pairs().length;
    if (mode === 'histogram') return !this.bins().length;
    return !this.points().length;
  });
  private readonly domain = computed(() => {
    const mode = this.mode(), b = this.summary();
    const values = mode === 'histogram' ? [0, ...this.bins().map(row => row.count)]
      : mode === 'box' && b ? [b.low, b.high, ...b.outliers]
      : mode === 'trajectory' ? this.pairs().flat() : this.points().map(p => p.y);
    if (mode === 'effect' || mode === 'frequency') values.push(0);
    const low = Math.min(...values), high = Math.max(...values);
    if (mode === 'effect' && low < 0 && high > 0) {
      const bound = Math.max(Math.abs(low), Math.abs(high));
      return [-bound, 2 * bound || 1];
    }
    return [low, high-low || 1];
  });
  private readonly xDomain = computed(() => {
    const values = this.points().map(point => point.x);
    const min = Math.min(...values), max = Math.max(...values);
    return [min, max-min || 1];
  });
  protected readonly yTicks = computed(() => {
    const [low, spread] = this.domain();
    if (['histogram','frequency'].includes(this.mode())) {
      const step=Math.ceil(spread/4);
      return Array.from({length: Math.floor(spread/step)+1}, (_, i) => low+i*step);
    }
    return Array.from({length: 5}, (_, i) => low+spread*i/4);
  });
  protected readonly xTicks = computed(() => {
    const [low, spread] = this.xDomain();
    return Array.from({length: 5}, (_, i) => low+spread*i/4);
  });
  protected readonly qqLine = computed(() => {
    const points = this.points();
    return points.length >= 2 ? [[points[0].x, points[0].y], [points.at(-1)!.x, points.at(-1)!.y]] : null;
  });
  protected sy(y: number): number { const [low, spread] = this.domain(); return 179 - 155*(y-low)/spread; }
  protected sx(x: number): number { const [low, spread] = this.xDomain(); return 54 + 340*(x-low)/spread; }
  protected interval(): number { return Math.ceil(this.bins().length/7); }
  protected span(): number { return 350/Math.max(1, this.mode() === 'histogram' ? this.bins().length : this.points().length); }
  protected barX(i: number): number { return 50 + this.span()*i+2; }
  protected barWidth(): number { return Math.max(1, this.span()-5); }
  protected effectHeight(value: number): number { return Math.abs(this.sy(value)-this.sy(0)); }
  private format(value: number, spread: number): string {
    const clean = Math.abs(value) < 1e-9 ? 0 : value;
    const digits = spread < 0.05 ? 3 : spread < 2 ? 2 : 1;
    return new Intl.NumberFormat('es-PE', {maximumFractionDigits: digits}).format(clean);
  }
  protected label(value: number): string {
    const clean = Math.abs(value) < 1e-9 ? 0 : value;
    return new Intl.NumberFormat('es-PE', {maximumFractionDigits: 3}).format(clean);
  }
  protected tickY(value: number): string { return this.format(value, this.domain()[1]); }
  protected tickX(value: number): string { return this.format(value, this.xDomain()[1]); }
  protected highlight(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    this.selected.set(value === '' ? null : Number(value));
  }
}
