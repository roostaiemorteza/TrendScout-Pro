// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { Language } from '../ui';
import { PricingPage } from './Analysis';

const api = vi.hoisted(() => ({request: vi.fn()}));
vi.mock('../api', () => ({request: api.request, json: (method: string, data: unknown) => ({method,body:JSON.stringify(data)})}));
afterEach(() => {cleanup();api.request.mockReset();});

describe('pricing dial workflow', () => {
  it('calculates only on demand and sends the exact target string', async () => {
    const product={id:5,sku:'DEMO-0005',product_name:'Lamp',selling_price_gross:'360',target_margin:'0.25'};
    api.request.mockImplementation((path:string) => {
      if (path.startsWith('/api/v1/products?')) return Promise.resolve({items:[product],total:1});
      if (path === '/api/v1/products/5') return Promise.resolve(product);
      if (path === '/api/v1/pricing/calculate') return Promise.resolve({suggested_price_gross:'487.85',break_even_price_gross:'379.92',contribution_profit:'-15',contribution_margin:'-0.05',projected_contribution_margin:'0.20',recommendation_status:'AVAILABLE'});
      throw new Error(`Unexpected ${path}`);
    });
    const client=new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}});
    render(<QueryClientProvider client={client}><MemoryRouter><Language.Provider value={{lang:'en',setLang:()=>undefined}}><PricingPage/></Language.Provider></MemoryRouter></QueryClientProvider>);
    await screen.findByRole('option',{name:'DEMO-0005 · Lamp'});
    fireEvent.change(screen.getByLabelText('Select product'),{target:{value:'5'}});
    fireEvent.change(screen.getByLabelText('Target margin (%, optional)'),{target:{value:'20'}});
    fireEvent.click(screen.getByRole('button',{name:'30%'}));
    expect((screen.getByLabelText('Target margin (%, optional)') as HTMLInputElement).value).toBe('30');
    fireEvent.click(screen.getByRole('button',{name:'20%'}));
    fireEvent.keyDown(screen.getByRole('slider',{name:'Target margin dial'}),{key:'ArrowUp'});
    fireEvent.keyDown(screen.getByRole('slider',{name:'Target margin dial'}),{key:'ArrowDown'});
    expect((screen.getByLabelText('Target margin (%, optional)') as HTMLInputElement).value).toBe('20');
    expect(api.request.mock.calls.some(([path])=>path === '/api/v1/pricing/calculate')).toBe(false);
    fireEvent.click(screen.getByRole('button',{name:/^Calculate$/}));
    await waitFor(()=>expect(api.request).toHaveBeenCalledWith('/api/v1/pricing/calculate',expect.objectContaining({body:expect.stringContaining('"target_margin":"0.20"')})));
    expect(await screen.findAllByText(/487/)).toHaveLength(2);
    expect(screen.getByRole('img',{name:/Saved price:.*360.*Suggested price:.*487/})).toBeTruthy();
    expect(screen.getByText(/127\.85/)).toBeTruthy();
  });
  it('locks the input and dial while a calculation is in flight', async () => {
    const product={id:5,sku:'DEMO-0005',product_name:'Lamp',selling_price_gross:'360',target_margin:'0.25'};
    let complete!: (value: unknown) => void;
    const pending=new Promise(resolve=>{complete=resolve;});
    api.request.mockImplementation((path:string) => {
      if(path.startsWith('/api/v1/products?')) return Promise.resolve({items:[product],total:1});
      if(path === '/api/v1/products/5') return Promise.resolve(product);
      if(path === '/api/v1/pricing/calculate') return pending;
      throw new Error(`Unexpected ${path}`);
    });
    const client=new QueryClient({defaultOptions:{queries:{retry:false},mutations:{retry:false}}});
    render(<QueryClientProvider client={client}><MemoryRouter><Language.Provider value={{lang:'en',setLang:()=>undefined}}><PricingPage/></Language.Provider></MemoryRouter></QueryClientProvider>);
    await screen.findByRole('option',{name:'DEMO-0005 · Lamp'});
    fireEvent.change(screen.getByLabelText('Select product'),{target:{value:'5'}});
    fireEvent.click(screen.getByRole('button',{name:/^Calculate$/}));
    await screen.findByRole('button',{name:'Calculating…'});
    expect((screen.getByLabelText('Target margin (%, optional)') as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByRole('slider',{name:'Target margin dial'}).getAttribute('aria-disabled')).toBe('true');
    complete({suggested_price_gross:'525.14',break_even_price_gross:'379.92',contribution_profit:'-15',contribution_margin:'-0.05',projected_contribution_margin:'0.25',recommendation_status:'AVAILABLE'});
    expect(await screen.findAllByText(/525/)).toHaveLength(2);
  });
});
