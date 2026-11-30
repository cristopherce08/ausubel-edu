import { DatePipe } from '@angular/common';
import { HttpClient, HttpResponse } from '@angular/common/http';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { LearningApi, message } from '../../learning/api';
import { AnalysisChartComponent, Bin, Box, Point } from './analysis-charts.component';

interface Study {id: string; title: string; synthetic: boolean}
interface Cohort {id: string; name: string; kind: string; track: string}
interface StudyDetail extends Study {can_read: boolean; can_export: boolean; cohorts: Cohort[]}
interface Flow {
  registered: number; authorized: number; pre_complete: number; post_complete: number; complete_pairs: number;
  authorized_pairs: number; attendance_sufficient: number; eligible: number; confirmed: number; included: number; excluded: number;
  overlapping: Record<string, number>; primary_exclusions: Record<string, number>;
}
interface Version {id: string; number: number; sha256: string; rule: string}
interface Preview {flow: Flow; versions: Record<string, Version>; state: string; releases: string[]; selected_release: string | null; exception_available: boolean}
interface Descriptive {n: number; mean: number|null; median: number|null; sd: number|null; variance: number|null;
  min: number|null; max: number|null; q1: number|null; q3: number|null; iqr: number|null;}
interface Test {
  method: string; n: number; p_method?: string; p: number|null; statistic: number|null;
  df?: number; mean_diff?: number; sd_diff?: number; se?: number; ci95?: number[] | null;
  z?: number | null; n_nonzero?: number; zeros?: number; ties?: number;
  positive_count?: number; negative_count?: number; positive_ranks?: number; negative_ranks?: number;
  effect: {name: string; value: number|null; magnitude: string|null; denominator_n?: number};
}
interface Variable {
  label: string; hypothesis: string|null; exploratory: boolean; decision: string; p_holm?: number|null;
  pre: Descriptive; post: Descriptive; difference: Descriptive; signs: {positive:number; negative:number; zero:number};
  change: {absolute:number|null; percent:number|null};
  levels: {levels:string[];n:number;pre:{count:number;percent:number|null}[];post:{count:number;percent:number|null}[];transition:number[][]}|null;
  assumptions: {n:number; w:number|null; p:number|null; state:string; skew:number|null; quartile_skew:number|null; outliers:number; warnings:string[]};
  test: Test; warnings: string[];
  plots: {histogram:Bin[]; qq:number[][]; box:Box|null; trajectories:number[][]};
}
interface Latency {
  thermal: string; load: string; requests: number; successful: number; rejected: number; errors: number; timeouts: number;
  rejection_rate: number; availability: number; p95: number|null; valid_times: Descriptive; histogram: Bin[];
}
interface Result {
  flow: Flow; variables: Record<string, Variable>; loss_comparison: {included:Descriptive; excluded:Descriptive};
  supplemental: {n: number; variables: Record<string,{change:{absolute:number|null;percent:number|null}}> }|null;
  usage: Descriptive & {assigned:number; incomplete:number; criterion_met:boolean|null; ci95:number[]|null; histogram:Bin[]};
  technical: {release:string|null; planned:number; passed_local:number; tcrf_local:number|null; cases:{codigo:string;estado:string;evidencia?:string}[];latencies:Latency[]};
}
interface RunHeader {id:string; created_at:string; profile:string; dataset_sha256:string;engine_sha256:string;engine_version:string; review_state:string;
  libraries:Record<string,string>;options:{method:string; inclusion:string; sensitivity:boolean; holm:boolean};}
interface Run extends RunHeader { result: Result; versions: Record<string,Version>; reviews: {status:string; reviewed_at:string; reference:string}[] }

@Component({
  selector:'ae-statistical-lab', imports:[FormsModule, DatePipe, RouterLink, AnalysisChartComponent],
  templateUrl:'./analysis.component.html', styleUrl:'./analysis.component.scss',
})
export class StatisticalLabComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly http = inject(HttpClient);
  protected readonly studies = signal<Study[]>([]);
  protected readonly study = signal<StudyDetail|null>(null);
  protected readonly cohort = signal<Cohort|null>(null);
  protected readonly preview = signal<Preview|null>(null);
  protected readonly runs = signal<RunHeader[]>([]);
  protected readonly active = signal<Run|null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal('');
  protected readonly status = signal('');
  protected readonly tab = signal('preparation');
  protected readonly variableKey = signal('paar');
  protected readonly variable = computed(() => this.active()?.result.variables[this.variableKey()]);
  protected readonly all = computed(() => Object.entries(this.active()?.result.variables ?? {}).map(([key,row]) => ({key,row})));
  protected readonly main = computed(() => this.all().filter(item => item.row.hypothesis));
  protected readonly frequency = computed<Point[]>(() => {
    const data = this.variable()?.levels;
    return data?.levels.flatMap((name, i) => [{x:i*2,y:data.pre[i].count,label:name[0].toUpperCase()+' O1'},
      {x:i*2+1,y:data.post[i].count,label:name[0].toUpperCase()+' O2'}]) ?? [];
  });
  protected readonly qq = computed(() => this.variable()?.plots.qq.map(([x,y]) => ({x,y})) ?? []);
  protected readonly options = {method:'auto', wilcoxon:'auto', continuity:true, holm:true, inclusion:'eligible', sensitivity:false, release:''};
  protected latencyIndex = 0;
  protected reference = '';
  protected purpose = '';
  protected reviewState = 'reviewed';
  protected downloadKind = 'pdf';
  protected readonly tabs = [['preparation','Preparación'],['descriptive','Descriptivos'],['assumptions','Supuestos'],
    ['hypotheses','Hipótesis'],['effects','Tamaños del efecto'],['technology','Evaluación tecnológica'],['reports','Informes e historial']];
  protected readonly statsFields: {key:keyof Descriptive;label:string}[] = [
    {key:'n',label:'n'},{key:'mean',label:'Media'},{key:'median',label:'Mediana'},{key:'sd',label:'DE'},
    {key:'variance',label:'Var.'},{key:'min',label:'Mín.'},{key:'max',label:'Máx.'},{key:'q1',label:'Q1'},{key:'q3',label:'Q3'},{key:'iqr',label:'RIC'},
  ];
  protected readonly reason: Record<string,string> = {
    withdrawn:'Retiro',authorization_pending:'Autorización pendiente',version_mismatch:'Versión incompatible',
    missing_pair:'Medición incompleta',insufficient_attendance:'Asistencia insuficiente',decision_pending:'Decisión pendiente',methodological_review:'Revisión metodológica',
  };
  protected readonly stages: {key:keyof Flow;label:string}[] = [
    {key:'registered',label:'Participantes registrados'},{key:'authorized',label:'Autorizaciones vigentes'},
    {key:'pre_complete',label:'Pretest completo'},{key:'post_complete',label:'Postest completo'},
    {key:'complete_pairs',label:'Pares completos registrados'},{key:'authorized_pairs',label:'Pares completos autorizados'},
    {key:'attendance_sufficient',label:'10 asistencias o más'},{key:'eligible',label:'Elegibles'},
    {key:'confirmed',label:'Inclusión confirmada'},{key:'included',label:'Incluidos en esta ejecución'},
    {key:'excluded',label:'Excluidos en esta ejecución'},
  ];
  protected readonly translations: Record<string,string> = {
    insufficient:'Datos insuficientes',constant:'Diferencias constantes',not_rejected:'No se rechaza H0',
    rejected:'Evidencia contra normalidad',not_calculable:'Contraste no calculable',assumptions_review:'Supuestos por revisar',
    favorable:'Se rechaza H0 con cambio favorable',unfavorable:'Se rechaza H0 con cambio desfavorable',method_review:'Revisión metodológica pendiente',
    paired_t:'t pareada',wilcoxon:'Wilcoxon',exact_conditional:'Exacto condicional',asymptotic:'Aproximación normal',
    small_sample:'Muestra pequeña. Interpreta los supuestos con cautela.',constant_differences:'Todas las diferencias tienen el mismo valor.',
    outliers_retained:'Se conservaron los posibles atípicos.',asymmetry_review:'La asimetría requiere revisión.',
    small_asymptotic_sample:'La aproximación usa pocos pares con cambio.',p_z_discrepancy:'El p bilateral y el criterio Z discrepan.',
    small:'Pequeño',medium:'Mediano',large:'Grande',below_small:'Bajo la referencia pequeña',
    pending:'Pendiente',reviewed:'Revisado',changes_requested:'Cambios solicitados',passed:'Aprobado local',
    failed:'Fallido',partial:'Con pendientes',intermittent:'Intermitente',omitted:'Omitido',unrecorded:'Sin registro',
    institutional:'Registro institucional',warm:'Caliente',cold:'Frío',sequential:'Secuencial',concurrent:'Concurrente',distributed:'Distribuida',
    bajo:'Bajo',medio:'Medio',alto:'Alto',demo:'Demostración',
  };

  ngOnInit(): void { void this.work(async () => {
    const rows = await this.api.get<Study[]>('research/studies');
    this.studies.set(rows.filter(row => row.synthetic));
  }); }

  private async work(fn:()=>Promise<void>, text=''): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.status.set('');
    try { await fn(); if (text) this.status.set(text); }
    catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }

  private path(): string { return 'research/studies/'+this.study()?.id+'/cohorts/'+this.cohort()?.id+'/analysis'; }

  protected selectStudy(id:string): void { void this.work(async () => {
    this.study.set(null); this.cohort.set(null); this.preview.set(null); this.active.set(null); this.runs.set([]);
    this.tab.set('preparation');
    if (!id) return;
    const study = await this.api.get<StudyDetail>('research/studies/'+id);
    const eligible = study.cohorts.filter(row => row.kind==='demo' && row.track==='experimental');
    this.study.set({...study,cohorts:eligible});
    if (eligible[0] && study.can_read) await this.loadCohort(eligible[0].id);
  }); }

  protected selectCohort(id:string): void { void this.work(() => this.loadCohort(id)); }

  private async loadCohort(id:string): Promise<void> {
    this.cohort.set(this.study()?.cohorts.find(row => row.id===id) ?? null);
    this.active.set(null); this.preview.set(null); this.tab.set('preparation'); this.options.sensitivity=false;
    const [summary, history] = await Promise.all([this.api.get<Preview>(this.path()+'/preview'),this.api.get<RunHeader[]>(this.path()+'/runs')]);
    this.preview.set(summary); this.runs.set(history);
    this.options.release=summary.selected_release ?? '';
    if (history[0]) await this.loadRun(history[0].id);
  }

  private async loadRun(id:string): Promise<void> {
    this.active.set(null); this.latencyIndex=0;
    if (id) this.active.set(await this.api.get<Run>(this.path()+'/runs/'+id));
  }

  protected openTab(tab:string): void { this.tab.set(tab); }

  protected chooseRun(id:string): void { void this.work(() => this.loadRun(id)); }

  protected execute(): void { void this.work(async () => {
    const row = await this.api.post<Run>(this.path()+'/runs',{...this.options,release:this.options.release||null});
    this.active.set(row); this.runs.update(rows => [row,...rows]); this.latencyIndex=0;
  },'Ejecución guardada y vinculada a su informe.'); }

  protected saveReview(): void { void this.work(async () => {
    const current=this.active();
    if(!current) return;
    await this.api.post(this.path()+'/runs/'+current.id+'/review',{status:this.reviewState,reference:this.reference});
    await this.loadRun(current.id); this.reference='';
    this.runs.update(rows=>rows.map(row=>row.id===current.id ? {...row,review_state:this.reviewState}:row));
  },'Revisión registrada.'); }

  protected download(): void { void this.work(async () => {
    const current=this.active();
    if(!current) return;
    const response: HttpResponse<Blob> = await firstValueFrom(this.http.post('/api/'+this.path()+'/runs/'+current.id+'/download',
      {kind:this.downloadKind,purpose:this.purpose},{observe:'response',responseType:'blob'}));
    if(!response.body) return;
    const url=URL.createObjectURL(response.body);
    const link=document.createElement('a');
    link.href=url;
    link.download=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'ausubel-demo.'+this.downloadKind;
    link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }, 'Descarga registrada.'); }

  protected label(text:string|null|undefined):string { return text ? this.translations[text] ?? text : '—'; }
  protected number(value:number|null|undefined): string { return value==null?'—':new Intl.NumberFormat('es-PE',{maximumFractionDigits:3}).format(value); }
  protected p(value:number|null|undefined):string { return value!=null && value>0 && value<.001?'< 0,001':this.number(value); }
  protected keys<T>(value:Record<string,T>):string[] { return Object.keys(value); }
  protected effectPlot(run:Run, name:string):Point[] {
    return Object.values(run.result.variables).filter(row=>row.hypothesis && row.test.effect.name===name && row.test.effect.value!==null)
      .map((row,i)=>({x:i,y:row.test.effect.value!,label:row.hypothesis!}));
  }
}
