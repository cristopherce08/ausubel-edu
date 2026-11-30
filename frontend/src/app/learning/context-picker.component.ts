import { Component, computed, input, model } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Context } from './api';

@Component({
  selector: 'ae-context-picker',
  imports: [FormsModule],
  template: `
    <div class="form-grid">
      <label>Asignatura y grado
        <select aria-label="Asignatura y grado" [ngModel]="contextId()" (ngModelChange)="changeContext($event)">
          <option value="">{{ all() ? 'Todas las asignaturas' : 'Seleccionar asignatura' }}</option>
          @for (context of contexts(); track context.id) { <option [value]="context.id">{{ context.subject }} · {{ context.grade }}</option> }
        </select>
      </label>
      <label>Unidad
        <select aria-label="Unidad" [ngModel]="unitId()" (ngModelChange)="changeUnit($event)" [disabled]="!contextId()">
          <option value="">Todas las unidades</option>
          @for (unit of units(); track unit.id) { <option [value]="unit.id">{{ unit.name }}</option> }
        </select>
      </label>
      <label>Tema
        <select aria-label="Tema" [ngModel]="topicId()" (ngModelChange)="topicId.set($event)" [disabled]="!unitId()">
          <option value="">Todos los temas</option>
          @for (topic of topics(); track topic.id) { <option [value]="topic.id">{{ topic.name }}</option> }
        </select>
      </label>
    </div>
  `,
})
export class ContextPickerComponent {
  readonly contexts = input.required<Context[]>();
  readonly contextId = model('');
  readonly unitId = model('');
  readonly topicId = model('');
  readonly all = input(false);
  protected readonly units = computed(() => this.contexts().find(item => item.id === this.contextId())?.units ?? []);
  protected readonly topics = computed(() => this.units().find(item => item.id === this.unitId())?.topics ?? []);

  protected changeContext(key: string): void {
    this.topicId.set('');
    this.unitId.set('');
    this.contextId.set(key);
  }

  protected changeUnit(key: string): void {
    this.topicId.set('');
    this.unitId.set(key);
  }
}
