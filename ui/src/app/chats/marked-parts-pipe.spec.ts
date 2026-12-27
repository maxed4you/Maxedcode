import { TestBed } from '@angular/core/testing';
import { MarkedPartsPipe } from './marked-parts-pipe';

describe('MarkedPartsPipe', () => {
  it('create an instance', () => {
    const pipe = TestBed.runInInjectionContext(() => new MarkedPartsPipe());
    expect(pipe).toBeTruthy();
  });
});
