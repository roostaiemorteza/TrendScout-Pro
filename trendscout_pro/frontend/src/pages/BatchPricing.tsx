import { RateInput } from '../rates';
import { useContext, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { json, request, type Pricing, type ProductPage } from '../api';
import { Badge, Card, Language, Loading, State, money, percent, useText } from '../ui';

interface BatchResult { items: { product_id: number; pricing: Pricing }[] }

export function BatchPricing({ productIds }: { productIds?: number[] } = {}) {
  const t = useText();
  const { lang } = useContext(Language);
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<number[]>(productIds ?? []);
  const [target, setTarget] = useState('0.30');
  const [snapshot, setSnapshot] = useState('');
  const products = useQuery({queryKey: ['batch-products', search], queryFn: () => request<ProductPage>(`/api/v1/products?page_size=100&search=${encodeURIComponent(search)}`), enabled: !productIds});
  const calculate = useMutation({mutationFn: (body: string) => request<BatchResult>('/api/v1/pricing/batch', json('POST', JSON.parse(body))), onSuccess: (_, body) => setSnapshot(body)});
  const body = JSON.stringify({product_ids: selected, target_margin: target});
  return <Card title={t('Toplu fiyatlandırma', 'Batch pricing')} subtitle={t('Seçilen ürünler için hedef marjı hesaplayın; kayıtlı fiyatlar değişmez.', 'Calculate a target margin for selected products; saved prices are unchanged.')}>
    {!productIds && <><label className="field">{t('Ürün ara', 'Search products')}<input value={search} onChange={e => setSearch(e.target.value)}/></label>
    {products.isLoading ? <Loading/> : products.isError ? <State error={products.error} retry={() => products.refetch()}/> : <div className="select-list">{products.data?.items.map(product => <label key={product.id}><input type="checkbox" checked={selected.includes(product.id)} onChange={e => setSelected(e.target.checked ? [...selected, product.id] : selected.filter(id => id !== product.id))}/>{product.sku} · {product.product_name}</label>)}</div>}</>}
    <p className="hint">{selected.length} {productIds ? t('ürün seçildi.', 'products selected.') : t('ürün seçildi. Arama en fazla 100 sonuç gösterir.', 'products selected. Search displays up to 100 results.')}</p>
    <label className="field">{t('Hedef marj (%)', 'Target margin (%)')}<RateInput value={target} onChange={setTarget}/></label>
    <button className="button primary" disabled={!selected.length || !target || calculate.isPending} onClick={() => calculate.mutate(body)}>{t('Önerileri hesapla', 'Calculate recommendations')}</button>
    {calculate.isError && <p className="error-text" role="alert">{calculate.error.message}</p>}
    {calculate.data && <>{snapshot !== body && <p className="error-text">{t('Girdiler değişti; sonuçları yenileyin.', 'Inputs changed; recalculate the results.')}</p>}<div className="table-scroll batch-desktop-table"><table><thead><tr><th>{t('Ürün kimliği', 'Product ID')}</th><th>{t('Başabaş fiyatı', 'Break-even price')}</th><th>{t('Önerilen fiyat', 'Suggested price')}</th><th>{t('Öngörülen marj', 'Projected margin')}</th><th>{t('Durum', 'Status')}</th></tr></thead><tbody>{calculate.data.items.map(item => <tr key={item.product_id}><td>{item.product_id}</td><td>{money(item.pricing.break_even_price_gross, lang)}</td><td>{money(item.pricing.suggested_price_gross, lang)}</td><td>{percent(item.pricing.projected_contribution_margin, lang)}</td><td><Badge value={item.pricing.recommendation_status}/></td></tr>)}</tbody></table></div><div className="mobile-cards">{calculate.data.items.map(item=><article className="product-card" key={item.product_id}><b>{t('Ürün kimliği','Product ID')}: {item.product_id}</b><dl className="details"><div><dt>{t('Başabaş fiyatı','Break-even price')}</dt><dd>{money(item.pricing.break_even_price_gross,lang)}</dd></div><div><dt>{t('Önerilen fiyat','Suggested price')}</dt><dd>{money(item.pricing.suggested_price_gross,lang)}</dd></div><div><dt>{t('Öngörülen marj','Projected margin')}</dt><dd>{percent(item.pricing.projected_contribution_margin,lang)}</dd></div></dl><Badge value={item.pricing.recommendation_status}/></article>)}</div></>}
  </Card>;
}
