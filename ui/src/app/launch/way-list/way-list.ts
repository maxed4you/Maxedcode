import { Component, computed, inject, input } from '@angular/core';
import { shortAddress } from '../../agent-settings/model-names';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { SettingsGroup } from '../../settings/settings-group/settings-group';
import { Icon } from '../../shared/icon/icon';
import { ChosenStart } from '../interfaces/chosen-start';
import { LaunchServer } from '../interfaces/launch-server';
import { LaunchWay } from '../interfaces/launch-way';
import { Launcher } from '../launcher';
import { WayForm } from '../way-form/way-form';
import { waysListed } from '../ways-listed';

/**
 * The ways a program starts, a row each: its own start (a model and a context), a script found on the disks, a
 * way of the user's own. Only shown when there is a choice; "+ Add a way" opens the form for an own one.
 */
@Component({
  imports: [Icon, LanguagePipe, SettingsGroup, WayForm],
  selector: 'mx-way-list',
  styleUrl: './way-list.scss',
  templateUrl: './way-list.html',
})
export class WayList {
  protected readonly launcher = inject(Launcher);
  private readonly language = inject(Language);

  readonly server = input.required<LaunchServer>();
  readonly chosen = input.required<ChosenStart>();

  protected readonly listed = computed(() => waysListed(this.server()));
  /** An own engine's only way is its start: no way of the user's own is added to it. */
  protected readonly canAdd = computed(() => !(this.server().engine && this.server().ways[0]?.source === 'engine'));
  protected readonly editing = computed(() => this.launcher.wayDraft()?.kind === this.server().kind);

  protected title(way: LaunchWay): string {
    if (way.config) return this.language.text('engConfig') + ' ' + way.name;
    return way.type === 'builtin' ? this.language.text('wayBuiltin') : way.name ?? '';
  }

  protected sub(way: LaunchWay): string {
    if (way.type === 'builtin') return this.language.text('wayBuiltinSub');
    return (way.command ?? '') + (way.base && way.source === 'own' ? ' → ' + shortAddress(way.base) : '');
  }

  protected tagKey(way: LaunchWay): string {
    return way.source === 'found' ? 'wayFound' : way.source === 'own' ? 'wayOwn' : '';
  }

  protected pick(way: LaunchWay): void {
    this.launcher.choose(this.server().kind, { way: way.id });
    this.launcher.wayDraft.set(null);
  }

  protected edit(way: LaunchWay): void {
    this.launcher.wayDraft.set({ kind: this.server().kind, id: way.id, name: way.name ?? '', command: way.command ?? '', base: way.base ?? '' });
  }

  protected remove(way: LaunchWay): void {
    void this.launcher.change({ do: 'way-remove', id: way.id });
  }

  protected add(): void {
    this.launcher.wayDraft.set({ kind: this.server().kind, name: '', command: '', base: '' });
  }
}
