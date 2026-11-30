import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { Activity, BookOpen, CircleCheck, CircleMinus, House, LogOut, LucideAngularModule, RefreshCw } from 'lucide-angular';
import { BrandService } from '../core/brand.service';
import { FocusTargetDirective } from '../core/focus-target.directive';
import { ServiceName, ServiceStatus, SessionService } from '../core/session.service';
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
  imports: [FocusTargetDirective, LucideAngularModule, RouterLink, RouterLinkActive, AcademicComponent, GroupsComponent, LabComponent, LibraryComponent, PlannerComponent, StudyComponent, PedagogyComponent, ReflectionComponent, TrajectoryComponent, FollowupComponent, ProgramComponent, ResearchComponent, QuestionnaireComponent, StatisticalLabComponent],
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
  protected readonly icons = { Activity, BookOpen, CircleCheck, CircleMinus, House, LogOut, RefreshCw, roles: roleIcons };
  protected readonly checks: { key: ServiceName; label: string }[] = [
    { key: 'postgres', label: 'PostgreSQL' },
    { key: 'qdrant', label: 'Qdrant' },
    { key: 'ollama', label: 'Ollama' },
    { key: 'models', label: 'Modelos configurados' },
  ];
  protected readonly statuses = signal<Record<ServiceName, ServiceStatus> | null>(null);
  protected readonly checking = signal(false);
  protected readonly closing = signal(false);
  protected readonly servicesError = signal('');
  protected readonly logoutError = signal('');

  ngOnInit(): void {
    if (!this.feature && this.account()?.role === 'admin') void this.refresh();
  }

  protected async refresh(): Promise<void> {
    this.checking.set(true);
    this.servicesError.set('');
    try {
      this.statuses.set(await this.session.checkServices());
    } catch (error) {
      this.statuses.set(null);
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
