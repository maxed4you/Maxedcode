import { Component, input, model } from '@angular/core';
import { SettingsTab } from '../interfaces/settings-tab';

/** The tabs of a long settings section: one part of it is shown at a time. What is put inside stands at the line's end. */
@Component({
  selector: 'mx-settings-tabs',
  templateUrl: './settings-tabs.html',
  styleUrl: './settings-tabs.scss',
})
export class SettingsTabs {
  readonly tabs = input.required<SettingsTab[]>();
  /** The key of the tab shown. */
  readonly shown = model.required<string>();
}
