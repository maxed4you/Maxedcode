import { TestBed } from '@angular/core/testing';
import { Launcher } from './launcher';

describe('Launcher', () => {
  let service: Launcher;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(Launcher);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
