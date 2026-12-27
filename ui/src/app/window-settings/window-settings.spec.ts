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

  it('takes over once what the older window kept in its storage; the file wins', async () => {
    localStorage.clear();
    localStorage.setItem('mx.theme', '"dark"');
    localStorage.setItem('mx.folders', '["C:/work"]');
    localStorage.setItem('mx.mode', '"auto"'); // from before the four modes: it meant something else
    await settings.load();
    expect(settings.get('theme', '')).toBe('light');
    expect(settings.get('folders', [])).toEqual(['C:/work']);
    expect(settings.get('mode', 'plan')).toBe('plan');
    expect(server.posted).toEqual([{ path: '/api/app-config', body: { key: 'folders', value: ['C:/work'] } }]);
    localStorage.setItem('mx.lang', '"ru"');
    await settings.load();
    expect(settings.get('lang', 'en')).toBe('en');
    localStorage.clear();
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
