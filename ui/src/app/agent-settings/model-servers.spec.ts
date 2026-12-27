import { TestBed } from '@angular/core/testing';
import { ModelServers } from './model-servers';

describe('ModelServers', () => {
  let service: ModelServers;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(ModelServers);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
