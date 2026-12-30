import { useContext, type KeyboardEvent, type PointerEvent } from 'react';
import { percentToRate, rateToPercent } from './rates';
import { Language, useText } from './ui';

const MAX = 99.9999;
const polar = (angle: number, radius: number) => {
  const radians = (angle - 90) * Math.PI / 180;
  return [100 + radius * Math.cos(radians), 100 + radius * Math.sin(radians)];
};

export function MarginDial({value, onChange, disabled = false}: {value: string; onChange: (value: string) => void; disabled?: boolean}) {
  const t = useText(); const {lang} = useContext(Language);
  const display = value === '' ? '' : rateToPercent(value);
  const parsed = Number(display.replace(',', '.'));
  const valid = display !== '' && Number.isFinite(parsed) && parsed >= 0 && parsed <= MAX;
  const position = valid ? parsed : 0;
  const set = (n: number) => onChange(percentToRate(String(Math.max(0, Math.min(MAX, Math.round(n * 10) / 10)))));
  const pointer = (event: PointerEvent<HTMLDivElement>) => {
    if (disabled) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - rect.left - rect.width / 2;
    const y = event.clientY - rect.top - rect.height / 2;
    let angle = Math.atan2(y, x) * 180 / Math.PI + 90;
    if (angle < 0) angle += 360;
    let delta = (angle - 225 + 360) % 360;
    if (delta > 270) delta = delta < 315 ? 270 : 0;
    set(delta / 270 * MAX);
  };
  const keys = (event: KeyboardEvent<HTMLDivElement>) => {
    if (disabled) return;
    const key = event.key;
    const step = event.shiftKey ? 5 : 1;
    if (!['ArrowUp','ArrowRight','ArrowDown','ArrowLeft','Home','End','PageUp','PageDown'].includes(key)) return;
    event.preventDefault();
    if (key === 'Home') set(0);
    else if (key === 'End') onChange(percentToRate('99.9999'));
    else set(position + (['ArrowUp','ArrowRight','PageUp'].includes(key) ? step : -step));
  };
  const [px,py] = polar(225 + 270 * position / MAX, 64);
  return <div className="dial-layout"><div className={`margin-dial ${disabled ? 'is-disabled' : ''}`} role="slider" tabIndex={disabled ? -1 : 0} aria-label={t('Hedef marj ayarı','Target margin dial')} aria-valuemin={0} aria-valuemax={MAX} aria-valuenow={position} aria-valuetext={valid ? `${new Intl.NumberFormat(lang === 'tr' ? 'tr-TR' : 'en-US', {maximumFractionDigits:4}).format(position)}%` : t('Ayarlanmadı','Not set')} aria-disabled={disabled} onKeyDown={keys} onPointerDown={event=>{if (!disabled) {event.currentTarget.setPointerCapture(event.pointerId); pointer(event);}}} onPointerMove={event=>{if (event.currentTarget.hasPointerCapture(event.pointerId)) pointer(event);}}>
    <svg viewBox="0 0 200 200" aria-hidden="true" className="dial-svg"><defs><linearGradient id="dialShell" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#ffffff"/><stop offset=".55" stopColor="#e1dcfa"/><stop offset="1" stopColor="#beb4ed"/></linearGradient><linearGradient id="dialCenter" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#fff"/><stop offset="1" stopColor="#eeebff"/></linearGradient></defs><circle cx="100" cy="100" r="96" className="dial-rim"/><circle cx="100" cy="100" r="90" className="dial-housing"/><path d="M 44.85 155.15 A 78 78 0 1 1 155.15 155.15" className="dial-track" pathLength="100"/><path d="M 44.85 155.15 A 78 78 0 1 1 155.15 155.15" className="dial-progress" pathLength="100" strokeDasharray={`${position / MAX * 100} 100`}/>{Array.from({length: 19},(_,i)=>{const [x1,y1]=polar(225+i*15,70);const [x2,y2]=polar(225+i*15,i%3===0?61:65);return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} className="dial-tick"/>;})}<circle cx="100" cy="100" r="58" className="dial-recess"/><circle cx="100" cy="100" r="54" className="dial-face"/><line x1="100" y1="100" x2={px} y2={py} className="dial-pointer"/><circle cx={px} cy={py} r="8" className="dial-handle-base"/><circle cx={px} cy={py} r="5" className="dial-handle"/><circle cx="100" cy="100" r="5" className="dial-hub"/></svg>
    <div className="dial-value" aria-hidden="true"><strong>{valid ? new Intl.NumberFormat(lang === 'tr' ? 'tr-TR' : 'en-US', {maximumFractionDigits:4}).format(position) : '—'}{valid && <small>%</small>}</strong><span>{t('HEDEF MARJ','TARGET MARGIN')}</span></div>
  </div><div className="dial-scale" aria-hidden="true"><span>0%</span><span>100% −</span></div></div>;
}
