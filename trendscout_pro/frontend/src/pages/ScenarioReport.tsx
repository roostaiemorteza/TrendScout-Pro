import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { download, request } from '../api';
import { Card, Loading, State, useText } from '../ui';

export function ScenarioReport() {
  const t = useText();
  const [selected, setSelected] = useState('');
  const [error, setError] = useState('');
  const scenarios = useQuery({queryKey: ['scenarios'], queryFn: () => request<{items: {id: number; name: string}[]}>('/api/v1/scenarios')});
  return <Card title={t('Senaryo Excel raporu', 'Scenario Excel report')} subtitle={t('Kaydedilen karşılaştırma ve ürün verileri', 'Saved comparison and product data')}>
    {scenarios.isLoading ? <Loading/> : scenarios.isError ? <State error={scenarios.error} retry={() => scenarios.refetch()}/> : <>
      <label className="field">{t('Senaryo seçin', 'Select a scenario')}<select value={selected} onChange={event => setSelected(event.target.value)}><option value="">—</option>{scenarios.data?.items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <button className="button secondary" disabled={!selected} onClick={() => {setError(''); download(`/api/v1/reports/scenarios/${selected}.xlsx`, `scenario-${selected}.xlsx`).catch((reason: Error) => setError(reason.message));}}>{t('Senaryoyu indir', 'Download scenario')}</button>
      {error && <p className="error-text" role="alert">{error}</p>}
    </>}
  </Card>;
}
