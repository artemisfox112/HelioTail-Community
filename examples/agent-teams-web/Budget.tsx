import { useState } from 'react';
import { remaining } from './remaining.ts';

export default function Budget() {
  const [used, setUsed] = useState(0);

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem' }}>
      <output>{remaining(100, used)}</output>
      <button id="spend" type="button" onClick={() => setUsed((current) => current + 25)}>
        Spend 25
      </button>
      <button id="reset" type="button" onClick={() => setUsed(0)}>
        Reset
      </button>
    </div>
  );
}
