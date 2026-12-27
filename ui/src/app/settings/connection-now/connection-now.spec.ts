import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ConnectionNow } from './connection-now';

describe('ConnectionNow', () => {
  let component: ConnectionNow;
  let fixture: ComponentFixture<ConnectionNow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ConnectionNow],
    }).compileComponents();

    fixture = TestBed.createComponent(ConnectionNow);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
