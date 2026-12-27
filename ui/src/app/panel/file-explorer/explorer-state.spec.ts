import { TestBed } from '@angular/core/testing';
import { ExplorerState } from './explorer-state';

describe('ExplorerState', () => {
  let service: ExplorerState;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(ExplorerState);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
