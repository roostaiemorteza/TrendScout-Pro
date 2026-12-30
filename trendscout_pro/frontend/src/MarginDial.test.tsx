// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { MarginDial } from './MarginDial';
import { RateInput } from './rates';
import { Language } from './ui';

afterEach(cleanup);
function Harness({onValue}: {onValue: (value: string) => void}) {
  const [value,setValue] = useState('');
  const change = (next: string) => {setValue(next);onValue(next);};
  return <Language.Provider value={{lang:'en',setLang:()=>undefined}}><MarginDial value={value} onChange={change}/><label>Exact target<RateInput value={value} onChange={change}/></label></Language.Provider>;
}
describe('margin dial', () => {
  it('synchronizes locale decimal input, zero and keyboard changes as decimal strings', () => {
    const onValue=vi.fn(); render(<Harness onValue={onValue}/>);
    const dial=screen.getByRole('slider', {name:'Target margin dial'});
    expect(dial.getAttribute('aria-valuetext')).toBe('Not set');
    fireEvent.change(screen.getByLabelText('Exact target'),{target:{value:'7,5'}});
    expect(onValue).toHaveBeenLastCalledWith('0.075');
    expect(dial.getAttribute('aria-valuenow')).toBe('7.5');
    fireEvent.keyDown(dial,{key:'ArrowUp'});
    expect(onValue).toHaveBeenLastCalledWith('0.085');
    expect((screen.getByLabelText('Exact target') as HTMLInputElement).value).toBe('8.5');
    fireEvent.keyDown(dial,{key:'Home'});
    expect(onValue).toHaveBeenLastCalledWith('0.00');
    fireEvent.keyDown(dial,{key:'End'});
    expect(onValue).toHaveBeenLastCalledWith('0.999999');
  });
  it('does not change a disabled dial', () => {
    const change=vi.fn(); render(<MarginDial value="0.20" onChange={change} disabled/>);
    const dial=screen.getByRole('slider'); fireEvent.keyDown(dial,{key:'ArrowUp'});
    expect(change).not.toHaveBeenCalled(); expect(dial.getAttribute('aria-disabled')).toBe('true');
  });
});
