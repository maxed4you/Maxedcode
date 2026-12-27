import { TestBed } from '@angular/core/testing';
import { FakeServerApi } from '../server/fake-server-api';
import { fakeServer } from '../server/fake-server';
import { ServerApi } from '../server/server-api';
import { WindowSettings } from './window-settings';

describe('WindowSettings', () => {
  let settings: WindowSettings;
  let server: FakeServerApi;

  beforeEach(async () => {
    TestBed.configureTestingModule({ providers: [fakeServer({ '/api/app-config': { theme: 'light', fontSize: 16 } })] });
    settings = TestBed.inject(WindowSettings);
    server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    await settings.load();
  });

  it('reads the settings file, a missing setting is its default', () => {
    expect(settings.get('theme', 'dark')).toBe('light');
    expect(settings.get('fontSize', 14)).toBe(16);
    expect(settings.get('lang', 'en')).toBe('en');
  });

  it('saves one setting at a time; null removes it', async () => {
    await settings.set('lang', 'ru');
    expect(settings.get('lang', 'en')).toBe('ru');
    await settings.set('theme', null);
    expect(settings.get('theme', 'dark')).toBe('dark');
    expect(server.posted).toEqual([
      { path: '/api/app-config', body: { key: 'lang', value: 'ru' } },
      { path: '/api/app-config', body: { key: 'theme', value: null } },
    ]);
  });
});
