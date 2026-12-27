import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TrustCard } from './trust-card';

describe('TrustCard', () => {
  let component: TrustCard;
  let fixture: ComponentFixture<TrustCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TrustCard],
    }).compileComponents();

    fixture = TestBed.createComponent(TrustCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('request', { folder: 'C:\\work', keys: ['hooks'] });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
