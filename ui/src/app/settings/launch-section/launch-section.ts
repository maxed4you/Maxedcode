import { Component, OnInit, inject } from '@angular/core';
import { LaunchPanel } from '../../launch/launch-panel/launch-panel';
import { Launcher } from '../../launch/launcher';
import { LanguagePipe } from '../../language/language-pipe';
import { ConnectionNow } from '../connection-now/connection-now';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';

/** Settings -> Start models: what the agent uses now, and starting a model on this PC (looked up fresh when opened). */
@Component({
  imports: [ConnectionNow, LanguagePipe, LaunchPanel, SectionHead, SettingsGroup],
  selector: 'mx-launch-section',
  templateUrl: './launch-section.html',
})
export class LaunchSection implements OnInit {
  private readonly launcher = inject(Launcher);

  ngOnInit(): void {
    void this.launcher.load();
  }
}
