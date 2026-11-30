import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { GroupSession, duration, phases } from '../study/study-api';
import { Context, Course, LearningApi, message } from './api';

interface Roster { courses: Course[]; students: string[] }

@Component({
  selector: 'ae-teaching-groups',
  imports: [FormsModule, RouterLink],
  template: `
    <section class="feature">
      <header class="feature-heading"><h1>Mis grupos</h1><p>Consulta las secciones y el currículo que tienes asignados.</p></header>
      @if (error()) { <p class="form-error" role="alert">{{ error() }}</p> }
      @if (loading()) { <p role="status">Consultando grupos…</p> }
      @if (groups().length) {
        <label>Grupo
          <select aria-label="Grupo" [ngModel]="section" (ngModelChange)="selectGroup($event)">
            @for (group of groups(); track group.section_id) {
              <option [value]="group.section_id">{{ group.grade }} · {{ group.section }} · {{ group.period }}</option>
            }
          </select>
        </label>
      } @else if (!loading()) { <p class="feature-empty">Aún no tienes asignaciones activas.</p> }
      @if (roster(); as group) {
        <div class="group-columns">
          <section><h2>Asignaturas del grupo</h2>
            @for (course of group.courses; track course.offering_id) {
              <h3>{{ course.subject }}</h3>
              @for (unit of context(course)?.units ?? []; track unit.id) {
                <details><summary>{{ unit.name }}</summary><ul>@for (topic of unit.topics; track topic.id) { <li>{{ topic.name }}</li> } @empty { <li>Sin temas registrados</li> }</ul></details>
              } @empty { <p class="muted">Sin unidades registradas.</p> }
            }
            <a class="button button--quiet" routerLink="/espacio/teacher/biblioteca">Abrir biblioteca curricular</a>
          </section>
          <section class="roster"><h2>Estudiantes</h2>
            <ul>@for (code of group.students; track code) { <li>{{ code }}</li> } @empty { <li>Sin matrículas activas</li> }</ul>
          </section>
        </div>
        <section class="group-monitor" aria-labelledby="group-sessions">
          <h2 id="group-sessions">Sesiones del grupo</h2>
          @if (sessions().length) {
            <div class="data-scroll"><table class="data-table">
              <thead><tr><th>Estudiante y meta</th><th>Fase</th><th>Inicio de sesión</th><th>Actividad</th><th>Pistas</th><th>Incidencias</th></tr></thead>
              <tbody>
                @for (entry of sessions(); track entry.id) {
                  <tr>
                    <td><strong>{{ entry.student_code }}</strong>
                      <details><summary>{{ entry.title }}</summary>
                        <ul>@for (step of entry.subgoals; track $index) { <li>{{ step.title }} · {{ step.done ? 'Hecha' : 'Pendiente' }}</li> }</ul>
                      </details>
                    </td>
                    <td>{{ labels[entry.phase] }}{{ entry.paused ? ' · Pausada' : '' }}</td>
                    <td>{{ entry.attendance === 'registered' ? 'Registrado' : 'Sin registro' }}</td>
                    <td>{{ duration(entry.times.active_ms) }}</td>
                    <td>{{ entry.hints }}</td><td>{{ entry.technical_incidents }}</td>
                  </tr>
                }
              </tbody>
            </table></div>
          } @else { <p class="feature-empty">Todavía no hay sesiones registradas para estos cursos.</p> }
        </section>
      }
    </section>
  `,
  styles: `
    .group-columns { display: grid; grid-template-columns: 1.55fr 1fr; gap: var(--space-5); margin-top: var(--space-4); }
    .group-columns h2 { margin-top: 0; }
    details { border-bottom: 1px solid var(--line); padding: .65rem 0; }
    summary { cursor: pointer; }
    .group-columns a { margin-top: var(--space-4); }
    .group-monitor { margin-top: var(--space-5); }
    .group-monitor td details { padding: 0; border: 0; }
    .roster { background: var(--mist); border-top: 3px solid var(--primary); padding: var(--space-4); }
    @media(max-width: 650px) { .group-columns { grid-template-columns: 1fr; } }
  `,
})
export class GroupsComponent implements OnInit {
  private readonly api = inject(LearningApi);
  protected readonly groups = signal<Course[]>([]);
  protected readonly contexts = signal<Context[]>([]);
  protected readonly roster = signal<Roster | null>(null);
  protected readonly sessions = signal<GroupSession[]>([]);
  protected readonly labels = phases;
  protected readonly duration = duration;
  protected readonly loading = signal(true);
  protected readonly error = signal('');
  protected section = '';

  async ngOnInit(): Promise<void> {
    try {
      const [courses, contexts] = await Promise.all([
        this.api.get<Course[]>('academic/courses'), this.api.get<Context[]>('academic/contexts'),
      ]);
      this.groups.set([...new Map(courses.map(course => [course.section_id, course])).values()]);
      this.contexts.set(contexts);
      if (this.groups()[0]) await this.selectGroup(this.groups()[0].section_id);
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async selectGroup(section: string): Promise<void> {
    this.section = section;
    this.roster.set(null);
    this.sessions.set([]);
    this.error.set('');
    try {
      const [roster, sessions] = await Promise.all([
        this.api.get<Roster>(`academic/sections/${section}/roster`),
        this.api.get<GroupSession[]>(`study/teacher/sections/${section}/sessions`),
      ]);
      if (this.section === section) {
        this.roster.set(roster);
        this.sessions.set(sessions);
      }
    } catch (error) {
      if (this.section === section) this.error.set(message(error));
    }
  }

  protected context(course: Course): Context | undefined {
    return this.contexts().find(item => item.id === course.grade_subject_id);
  }
}
