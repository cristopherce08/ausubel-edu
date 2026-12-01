import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { Activity, AlertTriangle, BookOpen, CircleCheck, CircleMinus, Clock, House, LogOut, LucideAngularModule, Play, RefreshCw } from 'lucide-angular';
import { BrandService } from '../core/brand.service';
import { FocusTargetDirective } from '../core/focus-target.directive';
import {
  AutomationOverview,
  AutomationStatus,
  ServiceName,
  ServiceStatus,
  SessionService,
  TutorRuntimeStatus,
} from '../core/session.service';
import { AcademicComponent } from '../learning/academic.component';
import { GroupsComponent } from '../learning/groups.component';
import { LabComponent } from '../learning/lab.component';
import { LibraryComponent } from '../learning/library.component';
import { PlannerComponent } from '../learning/planner.component';
import { StudyComponent } from '../study/study.component';
import { PedagogyComponent } from '../study/pedagogy.component';
import { ReflectionComponent } from '../study/reflection.component';
import { TrajectoryComponent } from '../study/trajectory.component';
import { FollowupComponent } from '../study/followup.component';
import { ProgramComponent } from '../study/program.component';
import { ResearchComponent } from '../research/research.component';
import { QuestionnaireComponent } from '../research/questionnaire.component';
import { StatisticalLabComponent } from '../research/analysis/analysis.component';
import { features } from '../learning/navigation';
import { roleIcons, workspaceCopy } from './workspace-content';

@Component({
  selector: 'ae-workspace',
  imports: [DatePipe, FocusTargetDirective, LucideAngularModule, RouterLink, RouterLinkActive, AcademicComponent, GroupsComponent, LabComponent, LibraryComponent, PlannerComponent, StudyComponent, PedagogyComponent, ReflectionComponent, TrajectoryComponent, FollowupComponent, ProgramComponent, ResearchComponent, QuestionnaireComponent, StatisticalLabComponent],
  templateUrl: './workspace.component.html',
  styleUrl: './workspace.component.scss',
})
export class WorkspaceComponent implements OnInit {
  private readonly session = inject(SessionService);
  private readonly router = inject(Router);
  protected readonly feature = inject(ActivatedRoute).snapshot.data['feature'] as string;
  protected readonly features = features;
  protected readonly brand = inject(BrandService).identity;
  protected readonly account = this.session.account;
  protected readonly content = computed(() => workspaceCopy[this.account()?.role ?? 'student']);
  protected readonly icons = { Activity, AlertTriangle, BookOpen, CircleCheck, CircleMinus, Clock, House, LogOut, Play, RefreshCw, roles: roleIcons };
  protected readonly checks: { key: ServiceName; label: string }[] = [
    { key: 'postgres', label: 'PostgreSQL' },
    { key: 'qdrant', label: 'Qdrant' },
    { key: 'ollama', label: 'Ollama' },
    { key: 'models', label: 'Modelos configurados' },
  ];
  protected readonly statuses = signal<Record<ServiceName, ServiceStatus> | null>(null);
  protected readonly tutorRuntime = signal<TutorRuntimeStatus | null>(null);
  protected readonly automations = signal<AutomationOverview | null>(null);
  protected readonly checking = signal(false);
  protected readonly warming = signal(false);
  protected readonly runningWorkflow = signal<string | null>(null);
  protected readonly closing = signal(false);
  protected readonly servicesError = signal('');
  protected readonly preheatMessage = signal('');
  protected readonly automationsError = signal('');
  protected readonly automationMessage = signal('');
  protected readonly logoutError = signal('');

  ngOnInit(): void {
    if (!this.feature && this.account()?.role === 'admin') void this.refresh();
  }

  protected async refresh(): Promise<void> {
    this.checking.set(true);
    this.servicesError.set('');
    this.automationsError.set('');
    try {
      const [services, runtime, automations] = await Promise.all([
        this.session.checkServices(),
        this.session.checkTutorRuntime(),
        this.session.getAutomations(),
      ]);
      this.statuses.set(services);
      this.tutorRuntime.set(runtime);
      this.automations.set(automations);
    } catch (error) {
      this.statuses.set(null);
      this.automations.set(null);
      if (error instanceof HttpErrorResponse && error.status === 401) {
        this.session.account.set(null);
        await this.router.navigate(['/acceso'], { queryParams: { estado: 'sesion' } });
      } else {
        this.servicesError.set('No se pudo consultar el estado. Vuelve a intentar.');
      }
    } finally {
      this.checking.set(false);
    }
  }

  protected async preheat(): Promise<void> {
    if (this.warming()) return;
    this.warming.set(true);
    this.servicesError.set('');
    this.preheatMessage.set('');
    try {
      const runtime = await this.session.preheatModels();
      this.tutorRuntime.set(runtime);
      this.preheatMessage.set(
        runtime.elapsed_ms != null
          ? `Modelos preparados en ${runtime.elapsed_ms} ms.`
          : 'Modelos preparados en memoria.',
      );
      this.statuses.set(await this.session.checkServices());
    } catch (error) {
      if (error instanceof HttpErrorResponse && error.status === 401) {
        this.session.account.set(null);
        await this.router.navigate(['/acceso'], { queryParams: { estado: 'sesion' } });
      } else {
        this.servicesError.set(
          error instanceof HttpErrorResponse && typeof error.error?.detail === 'string'
            ? error.error.detail
            : 'No se pudo preparar Ollama en este momento.',
        );
      }
    } finally {
      this.warming.set(false);
    }
  }

  protected async runAutomation(code: string): Promise<void> {
    if (this.runningWorkflow()) return;
    this.runningWorkflow.set(code);
    this.automationsError.set('');
    this.automationMessage.set('');
    try {
      const run = await this.session.triggerAutomation(code);
      this.automationMessage.set(
        `Flujo ${code} ejecutado (${this.automationStatusLabel(run.status)}${run.duration_ms != null ? ` · ${run.duration_ms} ms` : ''}).`,
      );
      await this.refresh();
    } catch (error) {
      if (error instanceof HttpErrorResponse && error.status === 401) {
        this.session.account.set(null);
        await this.router.navigate(['/acceso'], { queryParams: { estado: 'sesion' } });
      } else {
        this.automationsError.set(
          error instanceof HttpErrorResponse && typeof error.error?.detail === 'string'
            ? error.error.detail
            : `No se pudo ejecutar el flujo ${code}.`,
        );
        try {
          this.automations.set(await this.session.getAutomations());
        } catch {
          // Mantiene el último estado visible si el panel está sin respuesta.
        }
      }
    } finally {
      this.runningWorkflow.set(null);
    }
  }

  protected automationStatusLabel(status: AutomationStatus): string {
    const labels: Record<AutomationStatus, string> = {
      success: 'Exitoso',
      warning: 'Con advertencia',
      error: 'Con error',
      blocked: 'Bloqueado',
      running: 'En curso',
    };
    return labels[status];
  }

  protected triggerLabel(source: string): string {
    const labels: Record<string, string> = {
      n8n_schedule: 'Programado (n8n)',
      n8n_manual: 'Manual (n8n)',
      admin_manual: 'Panel admin',
      test: 'Verificación',
    };
    return labels[source] ?? source;
  }

  protected preparationLabel(state: TutorRuntimeStatus['preparation_state']): string {
    const labels: Record<TutorRuntimeStatus['preparation_state'], string> = {
      ready: 'Modelos en memoria',
      cold: 'En espera (frío)',
      warming: 'Preparando modelos…',
      incident: 'Con incidencia',
    };
    return labels[state];
  }

  protected async logout(): Promise<void> {
    this.closing.set(true);
    this.logoutError.set('');
    try {
      await this.session.logout();
      await this.router.navigateByUrl('/ingreso');
    } catch {
      this.logoutError.set('No pudimos cerrar tu sesión. Vuelve a intentar.');
    } finally {
      this.closing.set(false);
    }
  }
}
