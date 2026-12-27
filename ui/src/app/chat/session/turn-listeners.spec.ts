import { TestBed } from '@angular/core/testing';
import { TurnListeners } from './turn-listeners';

describe('TurnListeners', () => {
  let service: TurnListeners;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(TurnListeners);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
