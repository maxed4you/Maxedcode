import { TestBed } from '@angular/core/testing';
import { LanguagePipe } from './language-pipe';

describe('LanguagePipe', () => {
  it('create an instance', () => {
    const pipe = TestBed.runInInjectionContext(() => new LanguagePipe());
    expect(pipe).toBeTruthy();
  });
});
