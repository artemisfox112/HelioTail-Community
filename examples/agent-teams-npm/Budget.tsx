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

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem' }}>
      <output className={total({ state: statusFor(left) })} aria-live="polite">
        {left}
      </output>
      <button id="spend" type="button" disabled={left === 0} onClick={() => setUsed((current) => current + 25)}>
        Spend 25
      </button>
      <button id="reset" type="button" onClick={() => setUsed(0)}>
        Reset
      </button>
    </div>
  );
}
