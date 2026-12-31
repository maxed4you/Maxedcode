import { Component, computed, inject, signal } from '@angular/core';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PickOption } from '../../shared/pick-button/interfaces/pick-option';
import { PickButton } from '../../shared/pick-button/pick-button';
import { makeRule } from './make-rule';

const KINDS = ['allow', 'ask', 'deny'];
/** Whole kinds of tools a rule can name instead of one tool (permissions.kind). */
const WIDE = ['run', 'write', 'read'];
/** The tools whose rule can name a command. */
const SHELLS = ['powershell', 'bash', 'run'];
/** Commands offered to pick from. */
const COMMANDS = ['git status', 'git diff', 'git commit', 'git push', 'npm run', 'npm install', 'pip install', 'python -m pytest'];
const BY_HAND = '__by_hand__';

/** A new permission rule, picked and not written: what to do, the tool, and for a shell how the command begins. */
@Component({
  imports: [LanguagePipe, PickButton],
  selector: 'mx-rule-form',
  styleUrl: './rule-form.scss',
  templateUrl: './rule-form.html',
})
export class RuleForm {
  private readonly language = inject(Language);
  private readonly folderCli = inject(FolderCli);

  protected readonly commands = COMMANDS;
  protected readonly byHand = BY_HAND;
  protected readonly kind = signal('allow');
  /** The shell of this system comes first: most rules are about commands. */
  protected readonly tool = signal('run');
  /** How the command begins; with "by hand", the whole rule. */
  protected readonly text = signal('');
  /** "Any command" was picked. Until it is, or a command is named, there is no rule: one click too many must not allow everything. */
  protected readonly any = signal(false);

  protected readonly kindOptions = computed<PickOption[]>(() => KINDS.map((kind) => ({ value: kind, label: this.language.text('ruleDo_' + kind) })));
  protected readonly toolOptions = computed<PickOption[]>(() => {
    const t = (key: string) => this.language.text(key);
    const own = (this.folderCli.data()?.tools ?? []).map(({ name }) => ({
      value: name,
      label: this.language.has('tool.' + name) ? `${name} · ${t('tool.' + name)}` : name,
    }));
    return [...WIDE.map((kind) => ({ value: kind, label: t('ruleFor_' + kind) })), ...own, { value: BY_HAND, label: t('ruleByHand') }];
  });
  protected readonly withCommand = computed(() => SHELLS.includes(this.tool()));
  protected readonly rule = computed(() => {
    if (this.tool() === BY_HAND) return this.text().trim();
    if (this.withCommand() && !this.any() && !this.text().trim()) return '';
    return makeRule(this.kind(), this.tool(), this.withCommand() ? this.text() : '');
  });

  protected pickTool(tool: string): void {
    this.tool.set(tool);
    this.pickCommand('');
  }

  protected pickCommand(command: string, any = false): void {
    this.text.set(command);
    this.any.set(any);
  }

  protected async add(): Promise<void> {
    if (this.rule() && (await this.folderCli.act({ do: 'rule-add', kind: this.kind(), rule: this.rule() }))) this.pickCommand('');
  }
}
