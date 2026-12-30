import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, json, request } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('API client', () => {
  it('sends decimal strings without converting them to floating-point numbers', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ok: true}), {status: 200}));
    vi.stubGlobal('fetch', fetchMock);
    await request('/api/v1/pricing/calculate', json('POST', {target_margin: '0.30'}));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({target_margin: '0.30'});
  });

  it('turns structured validation details into a safe message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({error: {code: 'INVALID_PRODUCT', message: 'Invalid product', details: [{field: 'sku', message: 'Required'}]}}), {status: 422})));
    await expect(request('/test')).rejects.toMatchObject({message: 'Girilen bilgileri kontrol edin; bazı değerler geçersiz.', diagnostics: 'Invalid product sku: Required', status: 422, code: 'INVALID_PRODUCT'});
  });

  it('handles Pydantic-style error arrays without crashing', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({detail: [{loc: ['body', 'sku'], msg: 'Required'}]}), {status: 422})));
    await expect(request('/test')).rejects.toMatchObject({diagnostics: 'body.sku: Required', status: 422});
  });

  it('reports an unavailable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network error')));
    await expect(request('/health')).rejects.toBeInstanceOf(ApiError);
  });
});
