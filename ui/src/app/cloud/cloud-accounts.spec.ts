import { TestBed } from '@angular/core/testing';
import { CloudAccounts } from './cloud-accounts';

describe('CloudAccounts', () => {
  let service: CloudAccounts;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(CloudAccounts);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
