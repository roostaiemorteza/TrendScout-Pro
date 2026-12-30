export const baseUrl = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.PROD ? '' : 'http://127.0.0.1:8001')).replace(/\/$/, '');

let apiLanguage: 'tr' | 'en' = 'tr';
export function setApiLanguage(language: 'tr' | 'en') { apiLanguage = language; }
export class ApiError extends Error {
  constructor(message: string, public status = 0, public code = '', public diagnostics = '') { super(message); }
}
function safeError(status: number, code: string): string {
  const tr = apiLanguage === 'tr';
  if (!status) return tr ? 'Yerel sunucuya bağlanılamadı. Sunucunun çalıştığını kontrol edin.' : 'Cannot connect to the local server. Check that it is running.';
  if (status === 404) return tr ? 'İstenen kayıt bulunamadı.' : 'The requested record was not found.';
  if (status === 409) return tr ? 'İşlem mevcut verilerle çakışıyor. Seçimlerinizi kontrol edin.' : 'The operation conflicts with existing data. Check your selections.';
  if (status === 422 || code === 'INVALID_VALUE') return tr ? 'Girilen bilgileri kontrol edin; bazı değerler geçersiz.' : 'Check your inputs; some values are invalid.';
  return tr ? 'İşlem tamamlanamadı. Lütfen tekrar deneyin.' : 'The operation could not be completed. Please try again.';
}

function errorText(value: unknown): string {
  if (typeof value === 'string') return value;
  if (Array.isArray(value)) return value.map(errorText).filter(Boolean).join('; ');
  if (value && typeof value === 'object') {
    const item = value as Record<string, unknown>;
    const location = Array.isArray(item.loc) ? item.loc.map(String).join('.') : typeof item.field === 'string' ? item.field : '';
    const message = typeof item.message === 'string' ? item.message : typeof item.msg === 'string' ? item.msg : '';
    return [location, message].filter(Boolean).join(': ');
  }
  return '';
}

async function checked(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try { response = await fetch(`${baseUrl}${path}`, { ...init, signal: init.signal || AbortSignal.timeout(30000) }); }
  catch { throw new ApiError(safeError(0, ''), 0, 'NETWORK_ERROR'); }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const data = body as { error?: { code?: string; message?: unknown; details?: unknown }; detail?: unknown } | null;
    const details = errorText(data?.error?.details);
    const message = errorText(data?.error?.message) || errorText(data?.detail);
    const code = data?.error?.code || '';
    throw new ApiError(safeError(response.status, code), response.status, code, [message, details].filter(Boolean).join(' '));
  }
  return response;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await checked(path, init);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export function json(method: string, data: unknown): RequestInit { return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }; }
export async function download(path: string, fallback: string) {
  const response = await checked(path);
  const type = response.headers.get('content-type') || '';
  if (!type.includes('spreadsheetml') && !type.includes('text/csv')) throw new ApiError(safeError(response.status, 'DOWNLOAD_FORMAT'), response.status, 'DOWNLOAD_FORMAT');
  const match = response.headers.get('content-disposition')?.match(/filename="?([^";]+)"?/i);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = url; link.download = match?.[1] || fallback; link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface ProductInput { sku: string; product_name: string; marketplace: string; category: string; selling_price_gross: string; purchase_cost_net: string; shipping_cost_net: string; packaging_cost_net: string; other_cost_net: string; vat_rate: string; commission_rate: string; target_margin: string; quantity_sold: number | null }
export interface Product extends ProductInput { id: number; created_at: string; updated_at: string }
export interface ProductPage { items: Product[]; total: number; page: number; page_size: number }
export interface Pricing { net_revenue: string; vat_amount: string; commission_amount: string; total_fixed_unit_cost: string; contribution_profit: string; contribution_margin: string; break_even_price_gross: string | null; suggested_price_gross: string | null; projected_contribution_margin: string | null; profitability_status: string; recommendation_status: string; recommendation_reason: string }
export interface SummaryProduct { id: number; sku: string; product_name: string; marketplace: string; category: string; contribution_profit: string; contribution_margin: string }
export interface Dashboard { product_count: number; profitable_product_count: number; loss_making_product_count: number; break_even_product_count: number; unreachable_recommendation_count: number; products_requiring_review: number; median_contribution_margin: string | null; marketplace_breakdown: Record<string, number>; category_breakdown: Record<string, number>; margin_distribution: Record<string, number>; top_loss_making_products: SummaryProduct[]; highest_margin_products: SummaryProduct[]; recent_imports: ImportHistoryItem[]; quantity_coverage: { supplied: number; total: number }; sales_metrics: Record<string, string | null> | null }
export interface Settings { language: 'tr' | 'en'; currency: 'TRY'; default_vat_rate: string; default_target_margin: string; default_shipping_cost: string; default_commission_rate: string; default_packaging_cost: string; number_format: 'tr' | 'en'; page_size: number }
export interface ImportHistoryItem { batch_id: string; filename: string; status: string; created_at: string }
export interface ImportIssue { row: number; field: string; code: string; message: string }
export interface ImportPreview { batch_id: string; filename: string; status: string; columns: string[]; suggested_mappings: Record<string, number>; config: { mapping: Record<string, number>; defaults: Record<string, string>; number_format: 'tr' | 'en'; percentage_points: string[] }; mapping_conflicts: Record<string, number[]>; missing_required_mappings: string[]; total_rows: number; valid_rows: number; invalid_rows: number; duplicate_rows: number; existing_product_conflicts: number; row_preview: { row: number; values: string[]; valid: boolean; duplicate: boolean; existing_conflict: boolean; errors: ImportIssue[] }[]; errors: ImportIssue[] }
export interface ScenarioResult { product_count: number; aggregation_basis: string; baseline_contribution_profit: string; scenario_contribution_profit: string; contribution_profit_difference: string; margin_difference: string | null; products_becoming_loss_making: number; products_returning_to_profit: number; unreachable_target_count: number; products: { product_id: number; input: ProductInput; baseline: Pricing; scenario: Pricing }[] }
export interface ScenarioRecord { id: number; name: string; assumptions: { product_ids: number[]; target_margin: string | null; commission_rate: string | null; shipping_cost: string | null; shipping_increase: string | null; packaging_cost: string | null; other_cost: string | null; discount_rate: string | null }; result: ScenarioResult }
