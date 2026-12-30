import { lazy, Suspense, useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, Route, Routes } from 'react-router-dom';
import { json, request, setApiLanguage, type Settings } from './api';
import { Demo, Language, Loading, Shell, type Lang } from './ui';
const Overview = lazy(() => import('./pages/Overview').then(m => ({default:m.Overview})));
const Products = lazy(() => import('./pages/Products').then(m => ({default:m.Products})));
const Profitability = lazy(() => import('./pages/Analysis').then(m => ({default:m.Profitability})));
const PricingPage = lazy(() => import('./pages/Analysis').then(m => ({default:m.PricingPage})));
const Scenarios = lazy(() => import('./pages/Analysis').then(m => ({default:m.Scenarios})));
const Imports = lazy(() => import('./pages/Workflows').then(m => ({default:m.Imports})));
const Reports = lazy(() => import('./pages/Workflows').then(m => ({default:m.Reports})));
const SettingsPage = lazy(() => import('./pages/Workflows').then(m => ({default:m.SettingsPage})));
const ScenarioReport = lazy(() => import('./pages/ScenarioReport').then(m => ({default:m.ScenarioReport})));

export default function App() {
  const [lang,setLangState]=useState<Lang>('tr'); const [initialized,setInitialized]=useState(false); const cache=useQueryClient();
  setApiLanguage(lang);
  const mode=useQuery({queryKey:['mode'],queryFn:()=>request<{demo:boolean;read_only:boolean}>('/api/v1/meta'),retry:false});
  const demo=mode.data?.demo ?? false;
  const settings=useQuery({queryKey:['settings'],queryFn:()=>request<Settings>('/api/v1/settings'),retry:false});
  useEffect(()=>{if(settings.data && !initialized){setLangState(settings.data.language);setInitialized(true);}},[settings.data,initialized]);
  const setLang=(value:Lang)=>{setLangState(value);setInitialized(true);if (!demo) request('/api/v1/settings',json('PATCH',{language:value})).then(()=>cache.invalidateQueries({queryKey:['settings']})).catch((error:Error)=>window.alert(error.message));};
  if (mode.isLoading) return <Loading/>;
  return <Demo.Provider value={demo}><Language.Provider value={{lang,setLang}}><Shell><Suspense fallback={<Loading/>}><Routes><Route path="/" element={<Navigate to="/dashboard" replace/>}/><Route path="/dashboard" element={<Overview/>}/><Route path="/products" element={demo ? <Navigate to="/pricing" replace/> : <Products/>}/><Route path="/profitability" element={<Profitability/>}/><Route path="/pricing" element={<PricingPage/>}/><Route path="/scenarios" element={<Scenarios/>}/><Route path="/imports" element={demo ? <Navigate to="/dashboard" replace/> : <Imports/>}/><Route path="/reports" element={<><Reports/>{!demo && <ScenarioReport/>}</>}/><Route path="/settings" element={demo ? <Navigate to="/dashboard" replace/> : <SettingsPage/>}/><Route path="*" element={<div className="state"><h1>404</h1><a href="/dashboard">{lang==='tr'?'Genel bakışa dön':'Return to overview'}</a></div>}/></Routes></Suspense></Shell></Language.Provider></Demo.Provider>;
}
