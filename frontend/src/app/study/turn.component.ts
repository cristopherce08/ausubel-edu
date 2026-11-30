import { Component, input, output } from '@angular/core';
import { Check, Turn, checks, strategies } from './study-api';

@Component({
  selector: 'ae-study-turn',
  template: `
    <article class="turn">
      @if (turn().input) {
        <div class="learner-idea"><span>{{ roleLabel() }}</span><p>{{ turn().input }}</p></div>
      }
      <div class="tutor-note">
        <div class="turn-tag">
          {{ labels[turn().strategy] || 'Orientación' }}
          @if (turn().hint_level > 0) { <span> · Pista {{ turn().hint_level }}</span> }
        </div>
        <p>{{ turn().message || (turn().status === 'running' ? 'Consulta en curso.' : 'Texto fuera del periodo de conservación.') }}</p>
        @if (turn().guiding_question) { <p class="guiding">{{ turn().guiding_question }}</p> }
        @if (turn().references.length) {
          <ul class="references" aria-label="Fuentes curriculares">
            @for (source of turn().references; track source.number) {
              <li><a [href]="source.url" (click)="sourceOpened.emit(source.url)" download>{{ source.title }}</a><br><small>v{{ source.version }} · {{ source.reference }}</small></li>
            }
          </ul>
        }
        @if (turn().verification && canCheck()) {
          @if (turn().comprehension; as state) { <p class="muted">Registraste «{{ answers[state] }}»</p> }
          @else {
            <div class="actions checks" aria-label="Autoevaluación breve">
              @for (state of choices; track state) {
                <button type="button" class="link-button" (click)="respond.emit(state)">{{ answers[state] }}</button>
              }
            </div>
          }
        }
      </div>
    </article>
  `,
  styles: `
    .turn { border-top: 1px solid var(--line); padding: 1rem 0; }
    .learner-idea { margin-bottom: .9rem; padding-left: .8rem; border-left: 1px solid var(--control-border); }
    .learner-idea span, .turn-tag { color: var(--muted); font-weight: 650; font-size: .8rem; }
    .learner-idea p { margin-bottom: 0; }
    .tutor-note { border-left: 3px solid var(--line-dark); padding: .1rem 0 .1rem .8rem; }
    .tutor-note > p { margin: .4rem 0 0; white-space: pre-line; }
    .guiding { font-size: 1.25rem; font-family: var(--font-display); line-height: 1.24; font-weight: 600; }
    .references { list-style: none; padding: 0; margin: .6rem 0 0; }
    .references li { padding: .4rem 0; border-top: 1px solid var(--line); font-size: .85rem; }
    .references a { text-underline-offset: .2em; color: var(--primary); }
    .checks { margin-top: .5rem; align-items: center; font-size: .83rem; }
  `,
})
export class StudyTurnComponent {
  readonly turn = input.required<Turn>();
  readonly roleLabel = input('Tu consulta');
  readonly canCheck = input(false);
  readonly respond = output<Check>();
  readonly sourceOpened = output<string>();
  protected readonly labels = strategies;
  protected readonly answers = checks;
  protected readonly choices: Check[] = ['clear', 'practice', 'question'];
}
