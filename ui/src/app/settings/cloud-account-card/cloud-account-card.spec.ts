import { ComponentFixture, TestBed } from '@angular/core/testing';
import { CloudAccountCard } from './cloud-account-card';

describe('CloudAccountCard', () => {
  let component: CloudAccountCard;
  let fixture: ComponentFixture<CloudAccountCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CloudAccountCard],
    }).compileComponents();

    fixture = TestBed.createComponent(CloudAccountCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('account', { id: 'a1', label: 'OpenAI', base_url: 'https://api.openai.com/v1', has_key: true, model: 'gpt-5', models: ['gpt-5'] });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
