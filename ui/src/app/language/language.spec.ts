import { TestBed } from '@angular/core/testing';
import { FakeServerApi } from '../server/fake-server-api';
import { fakeServer } from '../server/fake-server';
import { ServerApi } from '../server/server-api';
import { fillIn } from './fill-in';
import { Language } from './language';
import { LanguagePipe } from './language-pipe';

const TEXTS = {
  '/api/texts?lang=ru': {
    lang: 'ru',
    texts: { newChat: 'Новый чат', moreChats: 'Ещё {n}' },
    languages: [
      { code: 'en', name: 'English' },
      { code: 'ru', name: 'Русский' },
    ],
  },
  '/api/texts?lang=en': {
    lang: 'en',
    texts: { newChat: 'New chat', moreChats: 'More {n}' },
    languages: [
      { code: 'en', name: 'English' },
      { code: 'ru', name: 'Русский' },
    ],
  },
};

describe('Language', () => {
  let language: Language;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [fakeServer(TEXTS)] });
    language = TestBed.inject(Language);
  });

  it('fills in placeholders', () => {
    expect(fillIn('{n} of {of}', { n: 1, of: 4 })).toBe('1 of 4');
    expect(fillIn('no placeholders')).toBe('no placeholders');
  });

  it('shows the texts of the language it uses', async () => {
    await language.use('ru');
    expect(language.text('newChat')).toBe('Новый чат');
    expect(language.text('moreChats', { n: 3 })).toBe('Ещё 3');
    expect(language.choices().map((choice) => choice.code)).toEqual(['en', 'ru']);
  });

  it('shows the key itself when texts.csv has no such row', async () => {
    await language.use('en');
    expect(language.text('no.such.key')).toBe('no.such.key');
  });

  it('keeps a chosen language in the settings file and tells the server', async () => {
    await language.choose('ru');
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(server.posted).toContainEqual({ path: '/api/app-config', body: { key: 'lang', value: 'ru' } });
    expect(server.posted).toContainEqual({ path: '/api/lang', body: { lang: 'ru' } });
  });

  it('the language pipe follows a change of language', async () => {
    const pipe = TestBed.runInInjectionContext(() => new LanguagePipe());
    await language.use('en');
    expect(pipe.transform('newChat')).toBe('New chat');
    await language.use('ru');
    expect(pipe.transform('newChat')).toBe('Новый чат');
    expect(pipe.transform('moreChats', { n: 2 })).toBe('Ещё 2');
  });
});
