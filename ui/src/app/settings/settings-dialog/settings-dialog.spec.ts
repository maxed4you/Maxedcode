import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Layout } from '../../layout/layout';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { SettingsDialog } from './settings-dialog';

describe('SettingsDialog', () => {
  let component: SettingsDialog;
  let fixture: ComponentFixture<SettingsDialog>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsDialog],
      providers: [fakeServer({ '/api/app-config': {} })],
    }).compileComponents();

    fixture = TestBed.createComponent(SettingsDialog);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('reads the settings files again when it opens and when another section is picked', async () => {
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    const layout = TestBed.inject(Layout);
    const read = () => server.got.filter((path) => /^[/]api[/](cli|settings|app-config|texts)\b/.test(path)).length;
    layout.settingsOpen.set(true);
    await fixture.whenStable();
    const opened = read();
    expect(opened).toBeGreaterThanOrEqual(4);
    layout.settingsSection.set('mcp');
    await fixture.whenStable();
    expect(read()).toBe(opened * 2);
  });
});
