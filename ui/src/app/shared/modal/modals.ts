import { Service, inject, signal } from '@angular/core';
import { Language } from '../../language/language';
import { ModalAnswer } from './interfaces/modal-answer';
import { ModalChoice } from './interfaces/modal-choice';
import { ModalRequest } from './interfaces/modal-request';

interface Open {
  request: ModalRequest;
  answer: (answer: ModalAnswer) => void;
}

/**
 * The window's own dialogs (ModalHost draws them): a question with buttons, a confirmation, a field to type in.
 * One at a time; a second one waits for the first. Never the browser's confirm() or prompt().
 */
@Service()
export class Modals {
  private readonly language = inject(Language);
  private readonly waiting: Open[] = [];

  /** The dialog shown now. */
  readonly current = signal<Open | null>(null);

  /** Any question: the answer is the button picked (request.cancel for Esc) and the field's text. */
  ask(request: ModalRequest): Promise<ModalAnswer> {
    return new Promise((resolve) => {
      this.waiting.push({ request, answer: resolve });
      if (!this.current()) this.next();
    });
  }

  /** The button picked ('' or cancel for Esc). */
  async choose(title: string, text: string, choices: ModalChoice[], cancel = ''): Promise<string> {
    return (await this.ask({ title, text, choices, cancel })).choice;
  }

  /** Yes or no: true for the button that does it. */
  async confirm(text: string, options: { title?: string; ok?: string; danger?: boolean } = {}): Promise<boolean> {
    const choices: ModalChoice[] = [
      { id: 'no', label: this.language.text('cancel') },
      { id: 'yes', label: options.ok ?? this.language.text('modal.ok'), primary: true, danger: options.danger },
    ];
    return (await this.choose(options.title ?? '', text, choices, 'no')) === 'yes';
  }

  /** A line to type: its text, or null when the dialog was left. */
  async prompt(title: string, value = '', ok?: string): Promise<string | null> {
    const choices: ModalChoice[] = [
      { id: 'no', label: this.language.text('cancel') },
      { id: 'yes', label: ok ?? this.language.text('modal.ok'), primary: true },
    ];
    const answer = await this.ask({ title, input: value, choices, cancel: 'no' });
    return answer.choice === 'yes' ? answer.value : null;
  }

  /** The dialog shown now was answered: the next one, if any. */
  answer(choice: string, value = ''): void {
    const open = this.current();
    if (!open) return;
    this.current.set(null);
    open.answer({ choice, value });
    this.next();
  }

  private next(): void {
    const open = this.waiting.shift();
    if (open) this.current.set(open);
  }
}
