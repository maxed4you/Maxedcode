import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ConnectionSection } from './connection-section';

describe('ConnectionSection', () => {
  let component: ConnectionSection;
  let fixture: ComponentFixture<ConnectionSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ConnectionSection],
    }).compileComponents();

    fixture = TestBed.createComponent(ConnectionSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
