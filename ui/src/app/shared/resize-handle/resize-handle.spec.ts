import { TestBed } from '@angular/core/testing';
import { ResizeHandle } from './resize-handle';

describe('ResizeHandle', () => {
  it('should create an instance', () => {
    const directive = TestBed.runInInjectionContext(() => new ResizeHandle());
    expect(directive).toBeTruthy();
  });
});
