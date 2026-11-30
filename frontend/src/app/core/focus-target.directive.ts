import { DOCUMENT, Directive, inject, input } from '@angular/core';

@Directive({
  selector: 'a[aeFocusTarget]',
  host: {
    '[attr.href]': 'targetHref()',
    '(click)': 'focusTarget($event)',
  },
})
export class FocusTargetDirective {
  private readonly document = inject(DOCUMENT);
  readonly aeFocusTarget = input.required<string>();

  protected targetHref(): string {
    const { pathname, search } = this.document.location;
    return `${pathname}${search}#${this.aeFocusTarget()}`;
  }

  protected focusTarget(event: MouseEvent): void {
    const target = this.document.getElementById(this.aeFocusTarget());
    if (!target || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'start' });
  }
}
