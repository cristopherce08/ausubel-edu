import { Component, computed, inject, input, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Role } from '../core/session.service';
import { CatalogItem, LearningApi, ManagedAccount, Value, message } from './api';
import { catalog, recordName } from './catalog';

@Component({
  selector: 'ae-academic',
  imports: [FormsModule],
  templateUrl: './academic.component.html',
  styleUrl: './academic.component.scss',
})
export class AcademicComponent implements OnInit {
  private readonly api = inject(LearningApi);
  readonly feature = input.required<'academico' | 'grupos' | 'cuentas'>();
  private readonly data = signal<Record<string, CatalogItem[]>>({});
  protected readonly accounts = signal<ManagedAccount[]>([]);
  protected readonly mode = signal('periods');
  protected readonly options = computed(() => catalog.filter(item =>
    (this.feature() === 'grupos') === ['sections', 'offerings', 'enrollments', 'teaching'].includes(item.key)));
  protected readonly definition = computed(() => catalog.find(item => item.key === this.mode()) ?? catalog[0]);
  protected readonly rows = computed(() => this.data()[this.mode()] ?? []);
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly editing = signal<string | null>(null);
  protected readonly showForm = signal(false);
  protected fields: Record<string, Value> = {};
  protected account: { role: Role; active: boolean; password: string } = { role: 'student', active: true, password: '' };
  protected newPassword = '';
  protected readonly roles: { key: Role; label: string }[] = [
    { key: 'student', label: 'Estudiante' }, { key: 'teacher', label: 'Docente' },
    { key: 'researcher', label: 'Investigador' }, { key: 'admin', label: 'Administrador' },
  ];

  ngOnInit(): void {
    this.mode.set(this.options()[0]?.key ?? 'periods');
    void this.load();
  }

  private async load(): Promise<void> {
    this.busy.set(true);
    this.error.set('');
    try {
      this.accounts.set(await this.api.get<ManagedAccount[]>('academic/accounts'));
      if (this.feature() !== 'cuentas') {
        const datasets = await Promise.all(catalog.map(async def =>
          [def.key, await this.api.get<CatalogItem[]>(`academic/catalog/${def.key}`)] as const));
        this.data.set(Object.fromEntries(datasets));
      }
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected switchTo(key: string): void {
    this.mode.set(key);
    this.showForm.set(false);
    this.notice.set('');
  }

  protected showRecord(item?: CatalogItem): void {
    this.editing.set(item?.id ?? null);
    this.fields = item ? { ...item.values } : { active: true };
    this.showForm.set(true);
  }

  protected showAccount(item?: ManagedAccount): void {
    this.editing.set(item?.id ?? null);
    this.account = { role: item?.role ?? 'student', active: item?.active ?? true, password: '' };
    this.newPassword = '';
    this.showForm.set(true);
  }

  protected showValue(value: Value, source?: string): string {
    if (source) return this.values(source).find(item => item.id === value)?.label ?? '—';
    return value == null ? '—' : String(value);
  }

  protected values(source: string): { id: string; label: string }[] {
    if (source === 'student' || source === 'teacher') {
      return this.accounts().filter(item => item.role === source).map(item => ({ id: item.id, label: item.code }));
    }
    return (this.data()[source] ?? []).map(item => ({ id: item.id, label: recordName(source, item, this.data()) }));
  }

  protected roleLabel(role: Role): string {
    return this.roles.find(item => item.key === role)?.label ?? role;
  }

  protected async save(reset = false): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    const key = this.editing();
    try {
      if (this.feature() === 'cuentas') {
        const { role, active, password } = this.account;
        const result = key
          ? await this.api.put<ManagedAccount>(`academic/accounts/${key}${reset ? '/password' : ''}`,
              reset ? { password: this.newPassword } : { role, active })
          : await this.api.post<ManagedAccount>('academic/accounts', { role, active, password });
        this.notice.set(`Cuenta ${result.code} guardada.`);
        this.account.password = '';
        this.newPassword = '';
      } else {
        const path = `academic/catalog/${this.mode()}`;
        if (key) await this.api.put(`${path}/${key}`, this.fields);
        else await this.api.post(path, this.fields);
        this.notice.set('Registro académico guardado.');
      }
      this.showForm.set(false);
      await this.load();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }
}
