// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Language } from '../ui';
import { BatchPricing } from './BatchPricing';

const api = vi.hoisted(() => ({request: vi.fn()}));
vi.mock('../api', () => ({request: api.request, json: (method: string, data: unknown) => ({method, body: JSON.stringify(data)})}));

afterEach(() => { cleanup(); api.request.mockReset(); });

describe('batch pricing workflow', () => {
  it('previews the supplied selection without fetching or changing products', async () => {
    api.request.mockResolvedValue({items: []});
    const client = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
    render(<QueryClientProvider client={client}><Language.Provider value={{lang: 'en', setLang: () => undefined}}><BatchPricing productIds={[2, 9]}/></Language.Provider></QueryClientProvider>);
    expect(screen.queryByLabelText('Search products')).toBeNull();
    fireEvent.click(screen.getByRole('button', {name: 'Calculate recommendations'}));
    await waitFor(() => expect(api.request).toHaveBeenCalledWith('/api/v1/pricing/batch', expect.objectContaining({body: JSON.stringify({product_ids: [2, 9], target_margin: '0.30'})})));
    expect(api.request).toHaveBeenCalledTimes(1);
  });
  it('requires a product, sends the target as a string and shows the returned recommendation', async () => {
    api.request.mockImplementation((path: string) => path.startsWith('/api/v1/products')
      ? Promise.resolve({items: [{id: 1, sku: '0001', product_name: 'Sample'}], total: 1, page: 1, page_size: 100})
      : Promise.resolve({items: [{product_id: 1, pricing: {break_even_price_gross: '100.00', suggested_price_gross: '140.00', projected_contribution_margin: '0.30', recommendation_status: 'AVAILABLE'}}]}));
    const client = new QueryClient({defaultOptions: {queries: {retry: false}, mutations: {retry: false}}});
    render(<QueryClientProvider client={client}><Language.Provider value={{lang: 'en', setLang: () => undefined}}><BatchPricing/></Language.Provider></QueryClientProvider>);
    const button = screen.getByRole('button', {name: 'Calculate recommendations'}) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(await screen.findByRole('checkbox', {name: /0001/}));
    fireEvent.click(button);
    await waitFor(() => expect(api.request).toHaveBeenCalledWith('/api/v1/pricing/batch', expect.objectContaining({body: JSON.stringify({product_ids: [1], target_margin: '0.30'})})));
    expect(await screen.findByRole('cell', {name: /140/})).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Target margin (%)'), {target: {value: '40'}});
    expect(screen.getByText('Inputs changed; recalculate the results.')).toBeTruthy();
  });
});
