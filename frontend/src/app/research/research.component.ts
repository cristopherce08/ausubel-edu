import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpClient, HttpResponse } from '@angular/common/http';
import { ChangeDetectorRef, Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { SessionService } from '../core/session.service';
import { LearningApi, message } from '../learning/api';
import { applicationLabels } from './questionnaire.component';

interface Study {
  id: string; title: string; description: string; institution: string; state: string; revision: number; synthetic: boolean;
  population: number; target: number; pilot_target: number; section_id: string | null; period_id: string | null; program_id: string | null;
}
interface Cohort { id: string; name: string; track: string; kind: string; section_id: string | null; participants: number }
interface Definition {
  items: string[]; instructions: string; bibliography: string[]; locale: string;
  expert_scale: { criteria: string[]; minimum: number; maximum: number }; options: Record<number, string> | null;
  dimension_cuts: Record<string, [number | null, number | null]>; dimension_approval_reference: string | null; rule?: string;
}
interface Version { id: string; number: number; synthetic: boolean; state: string; fingerprint: string | null; definition: Definition }
interface Instrument { id: string; kind: string; name: string; versions: Version[] }
interface Detail extends Study {
  owner: boolean; can_manage: boolean; can_read: boolean; can_export: boolean; institution_status: string; cohorts: Cohort[]; instruments: Instrument[];
}
interface Person { id: string; code: string; state: string; linked: boolean; authorizations: Record<string, {status: string}> }
interface ApplicationDetail {
  assignments: { code: string; status: string; answered: number | null; submitted_at: string | null }[];
  sus?: {valid: number; mean: number | null; sd: number | null; meets_target: boolean | null};
  incidents: { id: string; kind: string; note: string; recorded_at: string }[];
}
interface Application { id: string; kind: string; state: string; version_id: string; instructions: string }
interface Profile {
  title: string; sections: { id: string; name: string; period_id: string; period: string; students: {id: string; code: string}[] }[];
  programs: { id: string; section_id: string; title: string; status: string }[];
  researchers: { id: string; code: string }[];
}
interface Judge { id: string; code: string; complete: boolean; review: {ratings: Record<string, number[]>; observations: string} | null }
interface Judgement {
  scale: Definition['expert_scale']; experts: Judge[];
  results: {item: number; criterion: string; n: number; v: number | null; p: number | null}[];
}
interface Reliability { alpha: number | null; valid: number; incomplete: number; warning: string | null }
interface Pilot { application_id: string | null; global?: Reliability; dimensions?: Record<string, Reliability>; withdrawn?: number }
interface MatrixRow {
  participant_id: string; code: string; state: string; pretest: string; posttest: string; sus: string; attendance: number;
  intervention: string; paired_complete: boolean; eligible: boolean; reason: string | null;
  decision: {included: boolean; reason: string} | null;
}
interface Technical {
  tcrf: number | null; validated: number; planned: number; release: string | null; releases: string[];
  cases: { codigo: string; hu: string; estado: string; evidencia: string }[];
  latencies: { thermal: string; load: string; n: number; mean_valid_ms: number | null; counts: Record<string, number> }[];
}
interface AuditEntry { action: string; occurred_at: string; cohort_id: string | null; details: Record<string, unknown> }
interface Grant { user_id: string; code: string; manage: boolean; responses: boolean; export: boolean; cohort_ids: string[] | null }

const NEW_DEFINITION: Definition = {
  items: [], instructions: '', bibliography: [], locale: 'es-PE', options: null,
  expert_scale: { minimum: 1, maximum: 4, criteria: ['Pertinencia', 'Claridad', 'Coherencia'] },
  dimension_cuts: {}, dimension_approval_reference: null,
};
const FLOW = ['draft', 'preparation', 'validation', 'pilot', 'ready', 'pretest', 'intervention', 'posttest', 'closed', 'archived'];
const VERSIONS = ['draft', 'review', 'experts', 'pilot_ready', 'piloted', 'approved', 'retired'];
const blankStudy = () => ({ title: '', description: '', institution: 'I.E.P. David Paul Ausubel', synthetic: true,
  section_id: '', program_id: '', population: 560, target: 30, pilot_target: 25 });

@Component({
  selector: 'ae-research', imports: [FormsModule, DatePipe, DecimalPipe, RouterLink],
  templateUrl: './research.component.html', styleUrl: './research.scss',
})
export class ResearchComponent implements OnInit {
  protected readonly actor = inject(SessionService).account;
  private readonly api = inject(LearningApi);
  private readonly http = inject(HttpClient);
  private readonly cdr = inject(ChangeDetectorRef);
  protected readonly profile = signal<Profile | null>(null);
  protected readonly studies = signal<Study[]>([]);
  protected readonly study = signal<Detail | null>(null);
  protected readonly cohort = signal<Cohort | null>(null);
  protected readonly people = signal<Person[]>([]);
  protected readonly apps = signal<Application[]>([]);
  protected readonly selectedApplication = signal<Application | null>(null);
  protected readonly applicationDetail = signal<ApplicationDetail | null>(null);
  protected readonly version = signal<Version | null>(null);
  protected readonly institutionAuth = signal('');
  protected readonly judges = signal<Judgement | null>(null);
  protected readonly pilot = signal<Pilot | null>(null);
  protected readonly matrix = signal<MatrixRow[]>([]);
  protected readonly technical = signal<Technical | null>(null);
  protected readonly events = signal<AuditEntry[]>([]);
  protected readonly grants = signal<Grant[]>([]);
  protected readonly busy = signal(false);
  protected readonly status = signal('');
  protected readonly error = signal('');
  protected readonly tab = signal('protocol');
  protected readonly tabs = [
    ['protocol', 'Protocolo'], ['people', 'Cohortes y autorizaciones'], ['instruments', 'Instrumentos'],
    ['reviews', 'Juicio de expertos'], ['applications', 'Aplicaciones'], ['data', 'Piloto y matriz'],
    ['technical', 'Validación técnica'], ['exports', 'Exportaciones'], ['audit', 'Auditoría'],
  ];
  protected readonly phaseNames: Record<string, string> = {
    draft: 'Borrador', preparation: 'Preparación', validation: 'Validación', pilot: 'Piloto',
    ready: 'Preparado', pretest: 'Pretest O1', intervention: 'Intervención', posttest: 'Postest O2 y SUS',
    closed: 'Cerrado', archived: 'Archivado', review: 'En revisión', experts: 'En juicio',
    pilot_ready: 'Apta para piloto', piloted: 'Piloto revisado', approved: 'Aprobada', retired: 'Retirada',
    prepared: 'Preparada', open: 'Abierta', void: 'Anulada',
  };
  protected readonly statuses: Record<string, string> = {
    pending: 'Pendiente', verified: 'Verificada', revoked: 'Revocada', active: 'Activo', withdrawn: 'Retirado',
    unavailable: 'Sin autorización vigente', submitted: 'Presentado', partial: 'Parcial', not_assigned: 'Sin asignación',
    missing_pair: 'Falta el par', version_mismatch: 'Versiones distintas', insufficient_attendance: 'Asistencia insuficiente',
    authorization_pending: 'Autorización pendiente', criteria_met: 'Cumple los criterios', methodological_review: 'Revisión metodológica',
    passed: 'Aprobado', failed: 'Fallido', intermittent: 'Intermitente', omitted: 'Omitido', institutional: 'Validación institucional', cold: 'Frío', warm: 'Caliente',
    sequential: 'Secuencial', concurrent: 'Concurrente', distributed: 'Distribuido',
    valid: 'Válida', rejected: 'Rechazada', error: 'Error', timeout: 'Tiempo agotado',
  };
  protected readonly instrLabels: Record<string,string> = {
    paar: 'Aprendizaje autorregulado', sus: 'SUS', expert: 'Ficha de expertos', technical: 'Lista técnica',
  };
  protected readonly kinds = applicationLabels;
  protected readonly flow = FLOW;
  protected readonly construct = [
    ['Planificación', 'NFME', '1–4'], ['Planificación', 'EGOT', '5–8'],
    ['Ejecución y monitoreo', 'FAMM', '9–12'], ['Ejecución y monitoreo', 'CVAP', '13–16'],
    ['Autorreflexión', 'NAAC', '17–20'], ['Autorreflexión', 'REAF', '21–24'],
  ];
  protected readonly datasetLabels: Record<string,string> = {
    participants: 'Participantes autorizados', experts: 'V de Aiken por reactivo y criterio', pilot: 'Respuestas piloto',
    pretest: 'Respuestas pretest', posttest: 'Respuestas postest', sus: 'Respuestas SUS', indicators: 'Indicadores',
    dimensions: 'Dimensiones', global: 'Puntuación global PAAR', attendance: 'Asistencia', technical: 'Pruebas funcionales',
    latencies: 'Latencias', pairs: 'Pares completos',
  };
  protected readonly datasets = Object.keys(this.datasetLabels);
  protected readonly versions = computed(() => this.study()?.instruments.flatMap(i => i.versions.map(v => ({ ...v, name: i.name, kind: i.kind }))) ?? []);
  protected readonly nextPhase = computed(() => FLOW[FLOW.indexOf(this.study()?.state ?? 'archived')+1] ?? '');
  protected studyForm = blankStudy();
  protected editing = false;
  protected cohortName = '';
  protected cohortKind = 'demo';
  protected cohortTrack = 'experimental';
  protected cohortSection = '';
  protected demoAccount = '';
  protected personId = '';
  protected authorizationStatus = 'verified';
  protected authorizationReference = '';
  protected grantUser = '';
  protected grantCohort = '';
  protected exceptionReason = 'calendar_cancelled';
  protected exceptionReference = '';
  protected scaleText = '';
  protected incidentKind = 'technical';
  protected incidentNote = '';
  protected readonly incidentLabels: Record<string,string> = { technical: 'Técnica', administration: 'Administración', interruption: 'Interrupción' };
  protected permissions = {manage: true, responses: false, export: false};
  protected instrumentKind = 'paar';
  protected instrumentName = '';
  protected instrumentId = '';
  protected versionId = '';
  protected definition = structuredClone(NEW_DEFINITION);
  protected itemText = '';
  protected reference = '';
  protected expertCode = '';
  protected selectedJudge: Judge | null = null;
  protected observations = '';
  protected ratings: Record<string, (number | null)[]> = {};
  protected applicationVersion = '';
  protected applicationKind = 'demo';
  protected instructions = '';
  protected selectedPeople = new Set<string>();
  protected exportType = 'participants';
  protected exportPurpose = '';
  protected release = 'fase-05';
  protected caseCode = 'CP-01';
  protected caseStatus = 'pending';
  protected technicalReference = '';
  protected thermal = 'warm';
  protected load = 'sequential';
  protected latencyStatus = 'valid';
  protected elapsed: number | null = null;
  protected decisionReason = 'methodological_review';
  protected chosenRelease = '';
  protected dateTimezone = '-0500';

  ngOnInit(): void { void this.run(async () => {
    const [profile, studies] = await Promise.all([this.api.get<Profile>('research/options'), this.api.get<Study[]>('research/studies')]);
    this.profile.set(profile);
    this.studies.set(studies);
    this.studyForm.title = profile.title;
    if (studies[0]) await this.loadStudy(studies[0].id);
  }); }

  private async run(task: () => Promise<void>, notice = ''): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.status.set('');
    this.error.set('');
    try { await task(); if (notice) this.status.set(notice); }
    catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }

  protected programs() { return this.profile()?.programs.filter(item => item.section_id === this.studyForm.section_id) ?? []; }
  protected groupAccounts() { return this.profile()?.sections.find(item => item.id === this.cohort()?.section_id)?.students ?? []; }
  protected nextVersion(): string { return VERSIONS[VERSIONS.indexOf(this.version()?.state ?? 'retired')+1] ?? ''; }
  protected changeTab(tab: string): void {
    this.tab.set(tab);
    void this.run(() => this.loadTab());
  }

  private base(): string { return 'research/studies/' + this.study()?.id; }
  private cohortPath(): string { return this.base() + '/cohorts/' + this.cohort()?.id; }
  private versionPath(): string { return this.base() + '/versions/' + this.version()?.id; }

  private async loadStudy(id: string): Promise<void> {
    const old = this.study()?.id;
    const value = await this.api.get<Detail>('research/studies/' + id);
    this.study.set(value);
    this.institutionAuth.set(value.institution_status);
    if (old !== id) {
      this.cohort.set(null);
      this.version.set(null);
      this.editing = false;
      this.instrumentId = '';
      this.versionId = '';
      this.personId = '';
      this.tab.set('protocol');
    }
    const current = this.cohort()?.id;
    this.cohort.set(value.cohorts.find(item => item.id === current) ?? value.cohorts[0] ?? null);
    if (this.versionId) this.version.set(this.versions().find(item => item.id === this.versionId) ?? null);
    this.studies.update(rows => rows.some(item => item.id === id) ? rows.map(item => item.id === id ? value : item) : [value, ...rows]);
  }

  protected open(id: string): void { void this.run(() => this.loadStudy(id)); }
  protected startNew(): void {
    this.study.set(null); this.cohort.set(null); this.version.set(null); this.versionId = ''; this.editing = false; this.studyForm = blankStudy();
    this.studyForm.title = this.profile()?.title ?? '';
  }

  protected editStudy(): void {
    const row = this.study();
    if (!row) return;
    this.editing = true;
    this.studyForm = { title: row.title, description: row.description, institution: row.institution,
      section_id: row.section_id ?? '', program_id: row.program_id ?? '', population: row.population,
      target: row.target, pilot_target: row.pilot_target, synthetic: row.synthetic };
  }

  protected saveStudy(): void { void this.run(async () => {
    const section = this.profile()?.sections.find(item => item.id === this.studyForm.section_id);
    const payload = { ...this.studyForm, section_id: section?.id ?? null, period_id: section?.period_id ?? null,
      program_id: this.studyForm.program_id || null };
    const row = this.editing
      ? await this.api.put<Study>(this.base(), { ...payload, revision: this.study()?.revision })
      : await this.api.post<Study>('research/studies', payload);
    this.editing = false;
    await this.loadStudy(row.id);
  }, 'Configuración guardada.'); }

  protected advance(): void { void this.run(async () => {
    const id = this.study()?.id;
    if (!id) return;
    await this.api.post(this.base() + '/state', {state: this.nextPhase()});
    await this.loadStudy(id);
  }, 'Protocolo actualizado.'); }

  protected changeCohort(id: string): void {
    this.cohort.set(this.study()?.cohorts.find(item => item.id === id) ?? null);
    this.personId = '';
    this.selectedPeople.clear();
    this.selectedApplication.set(null);
    this.applicationDetail.set(null);
    void this.run(() => this.loadTab());
  }

  private async loadTab(): Promise<void> {
    if (!this.study()) return;
    const tab = this.tab();
    if (tab === 'audit') {
      this.events.set(await this.api.get(this.base() + '/audit'));
      if (this.study()?.owner) this.grants.set(await this.api.get(this.base() + '/access'));
    }
    if (tab === 'technical') await this.loadTechnical();
    if (tab === 'reviews') await this.loadJudges();
    const cohort = this.cohort();
    if (!cohort) return;
    if (tab === 'people' || tab === 'applications') {
      this.people.set(await this.api.get(this.cohortPath() + '/participants'));
    }
    if (tab === 'applications') this.apps.set(await this.api.get(this.cohortPath() + '/applications'));
    if (tab === 'data' && this.study()?.can_read) {
      if (cohort.track === 'pilot') this.pilot.set(await this.api.get(this.cohortPath() + '/pilot'));
      else this.matrix.set(await this.api.get(this.cohortPath() + '/matrix'));
    }
  }

  protected requestException(): void { void this.run(async () => {
    await this.api.post(this.base() + '/intervention-exception', {reason: this.exceptionReason, reference: this.exceptionReference});
    this.exceptionReference = '';
  }, 'Excepción registrada en la auditoría.'); }

  protected addCohort(): void { void this.run(async () => {
    const row = await this.api.post<Cohort>(this.base() + '/cohorts', { name: this.cohortName, kind: this.cohortKind,
      track: this.cohortTrack, section_id: this.cohortSection || null });
    await this.loadStudy(this.study()!.id);
    this.cohort.set(this.study()?.cohorts.find(item => item.id === row.id) ?? null);
    this.cohortName = '';
    await this.loadTab();
  }, 'Cohorte creada.'); }

  protected addPerson(): void { void this.run(async () => {
    const entry = await this.api.post<Person>(this.cohortPath() + '/participants', {user_id: this.demoAccount || null});
    this.demoAccount = '';
    this.personId = entry.id;
    await this.loadStudy(this.study()!.id);
    await this.loadTab();
  }, 'Código seudonimizado creado.'); }

  protected verify(kind: string): void { void this.run(async () => {
    const path = kind === 'institution' ? this.base() + '/authorization'
      : this.cohortPath() + '/participants/' + this.personId + '/authorizations/' + kind;
    await this.api.post(path, {status: this.authorizationStatus, reference: this.authorizationReference});
    await this.loadStudy(this.study()!.id);
    await this.loadTab();
  }, 'Verificación registrada.'); }

  protected setPerson(state: string): void { void this.run(async () => {
    await this.api.post(this.cohortPath() + '/participants/' + this.personId + '/state',
      {state, reason: state === 'active' ? 'verified' : 'participant_request'});
    await this.loadTab();
  }, state === 'withdrawn' ? 'Participación retirada.' : 'Participación activada.'); }

  protected createInstrument(): void { void this.run(async () => {
    const row = await this.api.post<Instrument>(this.base() + '/instruments', {kind: this.instrumentKind, name: this.instrumentName});
    await this.loadStudy(this.study()!.id);
    this.instrumentId = row.id;
    this.instrumentName = '';
  }, 'Instrumento creado.'); }

  protected chooseVersion(id: string): void {
    this.versionId = id;
    const version = this.versions().find(item => item.id === id) ?? null;
    this.version.set(version);
    if (version) this.instrumentId = this.study()?.instruments.find(i => i.versions.some(v => v.id === id))?.id ?? '';
    this.definition = version ? structuredClone(version.definition) : structuredClone(NEW_DEFINITION);
    this.itemText = this.definition.items.join('\n');
    this.scaleText = this.definition.options ? Object.values(this.definition.options).join('\n') : '';
    this.selectedJudge = null;
    if (this.tab() === 'reviews') void this.run(() => this.loadJudges());
  }

  protected async importItems(event: Event): Promise<void> {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file || file.size > 66000 || !/\.txt$/i.test(file.name)) {
      this.error.set('Selecciona un TXT de hasta 66 kB con un reactivo por línea.');
      return;
    }
    try {
      this.itemText = (await file.text()).replace(/^\ufeff/, '');
      this.error.set('');
      this.cdr.markForCheck();
    } catch {
      this.error.set('No se pudo leer el archivo de reactivos.');
    }
  }

  protected saveVersion(asNew: boolean): void {
    if (Object.values(this.definition.dimension_cuts).some(pair => pair.some(value => value === null))) {
      this.error.set('Completa ambos límites de cada dimensión o borra su definición.');
      return;
    }
    void this.run(async () => {
      const {rule, ...definition} = this.definition;
      definition.bibliography = definition.bibliography.map(value => value.trim()).filter(Boolean);
      definition.dimension_approval_reference ||= null;
      const choices = this.scaleText.split(/\r?\n/).map(value => value.trim()).filter(Boolean);
      definition.options = choices.length ? Object.fromEntries(choices.map((label, i) => [i+1, label])) : null;
      const values = { ...definition, items: this.itemText.split(/\r?\n/).map(item => item.trim()).filter(Boolean) };
      const row = asNew
        ? await this.api.post<Version>(this.base() + '/instruments/' + this.instrumentId + '/versions', {...values, synthetic: this.study()?.synthetic})
        : await this.api.put<Version>(this.versionPath(), values);
      await this.loadStudy(this.study()!.id);
      this.chooseVersion(row.id);
    }, asNew ? 'Nueva versión guardada.' : 'Borrador guardado.');
  }

  protected versionState(state: string): void { void this.run(async () => {
    await this.api.post(this.versionPath() + '/state', {state, reference: this.reference});
    await this.loadStudy(this.study()!.id);
  }, 'Estado de versión registrado.'); }

  private async loadJudges(): Promise<void> {
    this.judges.set(null);
    if (this.version() && this.study()?.can_read) this.judges.set(await this.api.get(this.versionPath() + '/experts'));
  }

  protected assignJudge(): void { void this.run(async () => {
    await this.api.post(this.versionPath() + '/experts', {code: this.expertCode});
    this.expertCode = '';
    await this.loadJudges();
  }, 'Evaluador asignado.'); }

  protected selectJudge(judge: Judge): void {
    this.selectedJudge = judge;
    this.observations = judge.review?.observations ?? '';
    const count = this.version()?.definition.items.length ?? 0;
    this.ratings = judge.review?.ratings ?? Object.fromEntries((this.judges()?.scale.criteria ?? []).map(key => [key, Array(count).fill(null)]));
  }

  protected reviewComplete(): boolean {
    return Object.values(this.ratings).length > 0 && Object.values(this.ratings).every(values => values.every(value => value !== null));
  }

  protected saveReview(): void { void this.run(async () => {
    await this.api.put(this.versionPath() + '/experts/' + this.selectedJudge?.id, {ratings: this.ratings, observations: this.observations});
    this.selectedJudge = null;
    await this.loadJudges();
  }, 'Juicio de experto guardado.'); }

  protected togglePerson(id: string, enabled: boolean): void {
    if (enabled) this.selectedPeople.add(id); else this.selectedPeople.delete(id);
  }

  protected createApplication(): void { void this.run(async () => {
    await this.api.post(this.cohortPath() + '/applications', {version_id: this.applicationVersion, kind: this.applicationKind,
      instructions: this.instructions, participant_ids: [...this.selectedPeople]});
    this.selectedPeople.clear();
    await this.loadTab();
  }, 'Aplicación preparada.'); }

  protected setApplication(app: Application, state: string): void { void this.run(async () => {
    await this.api.post(this.cohortPath() + '/applications/' + app.id + '/state', {state, reference: this.reference});
    await this.loadTab();
  }, 'Estado de aplicación guardado.'); }

  private appPath(row: Application) { return this.cohortPath() + '/applications/' + row.id; }

  protected applicationProgress(row: Application): void { void this.run(async () => {
    this.selectedApplication.set(row);
    this.applicationDetail.set(await this.api.get(this.appPath(row) + '/progress'));
  }); }

  protected recordIncident(): void { void this.run(async () => {
    const row = this.selectedApplication();
    if (!row) return;
    const path = this.appPath(row);
    await this.api.post(path + '/incidents', {kind: this.incidentKind, note: this.incidentNote});
    this.incidentNote = '';
    this.applicationDetail.set(await this.api.get(path + '/progress'));
  }, 'Incidencia registrada.'); }

  protected recordDecision(row: MatrixRow, included: boolean): void { void this.run(async () => {
    await this.api.post(this.cohortPath() + '/matrix/' + row.participant_id, {included, reason: included ? 'criteria_met' : this.decisionReason});
    await this.loadTab();
  }, 'Decisión analítica registrada.'); }

  private async loadTechnical(): Promise<void> {
    const result = await this.api.get<Technical>(this.base() + '/technical', this.chosenRelease ? {release: this.chosenRelease} : {});
    this.technical.set(result);
  }

  protected reloadTechnical(): void { void this.run(() => this.loadTechnical()); }

  protected recordTechnical(kind: 'cases'|'latencies'): void { void this.run(async () => {
    const data = kind === 'cases' ? {code: this.caseCode, status: this.caseStatus} :
      {thermal: this.thermal, load: this.load, elapsed_ms: this.elapsed, status: this.latencyStatus};
    await this.api.post(this.base() + '/technical/' + kind, {...data, release: this.release, evidence: this.technicalReference});
    await this.loadTechnical();
  }, 'Evidencia registrada.'); }

  protected download(): void { void this.run(async () => {
    const result: HttpResponse<Blob> = await firstValueFrom(this.http.post('/api/' + this.cohortPath() + '/exports', {
      dataset: this.exportType, purpose: this.exportPurpose, version_id: this.exportType === 'experts' ? this.versionId : null,
    }, { observe: 'response', responseType: 'blob' }));
    if (!result.body) return;
    const url = URL.createObjectURL(result.body);
    const link = document.createElement('a');
    link.href = url;
    link.download = result.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'ausubel-demostracion.csv';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, 'Exportación descargada y auditada.'); }

  protected saveGrant(): void { void this.run(async () => {
    await this.api.put(this.base() + '/access', { user_id: this.grantUser, ...this.permissions,
      cohort_ids: this.grantCohort ? [this.grantCohort] : null });
    await this.loadTab();
  }, 'Permisos actualizados.'); }

  protected readonly trimText = (value: string) => value.trim();
  protected readonly dimensionKeys = ['planificacion', 'ejecucion', 'autorreflexion'];
  protected readonly eventNames: Record<string,string> = {
    study_created: 'Estudio creado', study_edited: 'Protocolo actualizado', dataset_exported: 'Conjunto exportado',
    study_transition: 'Etapa actualizada', questionnaire_read: 'Cuestionario consultado', questionnaire_submitted: 'Respuestas presentadas',
    version_transition: 'Estado de versión actualizado', version_created: 'Versión creada', application_prepared: 'Aplicación preparada',
    authorization_recorded: 'Autorización registrada', cohort_created: 'Cohorte configurada', participant_created: 'Participante incorporado',
    expert_assigned: 'Evaluador asignado', expert_review_recorded: 'Calificación registrada', matrix_read: 'Matriz consultada',
  };
  protected changeCut(key: string, index: 0 | 1, value: number | null): void {
    if (value === null) delete this.definition.dimension_cuts[key];
    else {
      const limits = this.definition.dimension_cuts[key] ?? [null, null];
      limits[index] = value;
      this.definition.dimension_cuts[key] = limits;
    }
  }

  protected objectKeys(value: object): string[] { return Object.keys(value); }
  protected caseCodes = Array.from({length: 18}, (_, index) => 'CP-' + String(index+1).padStart(2, '0'));
}
