// Shareable links: ?v=1&preset=..&seed=..&engine=..&p.<name>=<value>
// Only non-default params are encoded. Decoding never throws: unknown
// names are ignored, numbers are clamped to the schema range, and every
// adjustment is reported in `warnings` so the UI can tell the user.

export const SHARE_LINK_VERSION = 1;

export function encodeShareLink({ preset, seed, engine, params, defaults }) {
  const q = new URLSearchParams();
  q.set('v', String(SHARE_LINK_VERSION));
  if (preset) q.set('preset', preset);
  if (seed !== undefined && seed !== null && seed !== '') q.set('seed', String(seed));
  if (engine) q.set('eng', String(engine));
  for (const [name, value] of Object.entries(params || {})) {
    if (defaults && String(defaults[name]) === String(value)) continue;
    q.set(`p.${name}`, String(value));
  }
  return q.toString();
}

export function decodeShareLink(search, { presets = [], schema = [] } = {}) {
  const q = new URLSearchParams(search || '');
  const warnings = [];
  const out = { preset: null, seed: null, engine: q.get('eng'), params: {}, warnings };
  if (!q.has('v') && !q.has('preset') && !q.has('seed')) return out;
  const v = q.get('v');
  if (v !== null && v !== String(SHARE_LINK_VERSION)) {
    warnings.push(`link format v${v} is not supported; applying what is understood`);
  }
  const preset = q.get('preset');
  if (preset) {
    if (!presets.length || presets.includes(preset)) out.preset = preset;
    else warnings.push(`unknown preset "${preset}" ignored`);
  }
  const seed = q.get('seed');
  if (seed !== null) {
    const n = Number(seed);
    if (Number.isInteger(n)) out.seed = n;
    else warnings.push(`seed "${seed}" is not an integer; ignored`);
  }
  const byName = new Map(schema.map((p) => [p.name, p]));
  for (const [key, raw] of q.entries()) {
    if (!key.startsWith('p.')) continue;
    const name = key.slice(2);
    const p = byName.get(name);
    if (!p) { warnings.push(`unknown parameter "${name}" ignored`); continue; }
    if (p.type === 'bool') {
      if (raw === 'true' || raw === 'false') out.params[name] = raw === 'true';
      else warnings.push(`parameter "${name}" must be true/false; ignored`);
      continue;
    }
    const n = Number(raw);
    if (!Number.isFinite(n)) { warnings.push(`parameter "${name}" is not a number; ignored`); continue; }
    let value = p.type === 'int' ? Math.round(n) : n;
    if (typeof p.min === 'number' && value < p.min) { warnings.push(`parameter "${name}" clamped to ${p.min}`); value = p.min; }
    if (typeof p.max === 'number' && value > p.max) { warnings.push(`parameter "${name}" clamped to ${p.max}`); value = p.max; }
    out.params[name] = value;
  }
  return out;
}
