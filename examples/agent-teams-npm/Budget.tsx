import { cva } from 'class-variance-authority';
import { useState } from 'react';
import { remaining, statusFor } from './remaining.ts';

const total = cva('total', {
  variants: {
    state: {
      normal: null,
      low: 'low',
      empty: 'empty',
    },
  },
});

export default function Budget() {
  const [used, setUsed] = useState(0);
  const left = remaining(100, used);
  const status = statusFor(left);
  const message = status === 'low' ? 'Low balance' : status === 'empty' ? 'Budget exhausted' : '';

  return (
    <div role="group" aria-label="Budget controls" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem' }}>
      <output className={total({ state: status })} aria-label="Remaining budget" aria-live="polite">
        {left}
      </output>
      <div role="status" aria-live="polite">
        {message}
      </div>
      <button id="spend" type="button" disabled={left === 0} onClick={() => setUsed((current) => current + 25)}>
        Spend 25
      </button>
      <button id="reset" type="button" onClick={() => setUsed(0)}>
        Reset
      </button>
    </div>
  );
}
