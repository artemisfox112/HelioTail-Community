export function remaining(limit:number, used:number):number { return Math.max(0, limit - used); }

export function statusFor(left:number): 'normal'|'low'|'empty' {
  if (left <= 0) return 'empty';
  if (left >= 1 && left <= 25) return 'low';
  return 'normal';
}
