// Pilot evaluation: retrieval hit@k + latency over the test question set.
// Runs in one warm process (models loaded once), like a running MCP server.
import { createStore } from '@tobilu/qmd'
import { readFileSync, writeFileSync } from 'node:fs'

const [dbPath, qPath, outPath, modesArg] = process.argv.slice(2)
const questions = JSON.parse(readFileSync(qPath, 'utf8'))
const store = await createStore({ dbPath })
const DEFAULT = ['kanon', 'robocze']
const ALL = ['kanon', 'robocze', 'archiwum']

const MODES = {
  bm25: (q) => store.searchLex(q.lex, { limit: 10, collection: DEFAULT }),
  vector: (q) => store.searchVector(q.q, { limit: 10, collection: DEFAULT }),
  hybrid: (q) => store.search({ queries: [{ type: 'lex', query: q.lex }, { type: 'vec', query: q.q }], collections: DEFAULT, limit: 10, rerank: false }),
  hybrid_rerank20: (q) => store.search({ queries: [{ type: 'lex', query: q.lex }, { type: 'vec', query: q.q }], collections: DEFAULT, limit: 10, rerank: true, candidateLimit: 20 }),
  hybrid_rerank40: (q) => store.search({ queries: [{ type: 'lex', query: q.lex }, { type: 'vec', query: q.q }], collections: DEFAULT, limit: 10, rerank: true, candidateLimit: 40 }),
  nocuration_hybrid: (q) => store.search({ queries: [{ type: 'lex', query: q.lex }, { type: 'vec', query: q.q }], collections: ALL, limit: 10, rerank: false }),
  nocuration_vector: (q) => store.searchVector(q.q, { limit: 10, collection: ALL }),
  vector_lexfirst: (q) => store.search({ queries: [{ type: 'vec', query: q.q }, { type: 'lex', query: q.lex }], collections: DEFAULT, limit: 10, rerank: false }),
}
const modes = (modesArg || Object.keys(MODES).join(',')).split(',')

const docOf = (r) => (r.file || r.filepath || r.path || '').split('/').pop().replace(/\.md$/, '')
const uniqDocs = (rs) => [...new Set(rs.map(docOf))]
const matches = (doc, keys) => keys.some((k) => doc.startsWith(k))

// warm-up (loads models)
if (modes.some((m) => m !== 'bm25')) await MODES.hybrid_rerank20({ q: 'rozgrzewka modeli warm up' }).catch(() => {})
if (modes.some((m) => m !== 'bm25')) await store.searchVector('warm up', { limit: 1 }).catch(() => {})

const out = {}
for (const mode of modes) {
  const rows = []
  for (const q of questions) {
    const t0 = performance.now()
    const res = await MODES[mode](q)
    const ms = performance.now() - t0
    const docs = uniqDocs(res)
    const rank = docs.findIndex((d) => matches(d, q.expected))
    const staleTop5 = q.stale ? docs.slice(0, 5).filter((d) => matches(d, q.stale)) : []
    rows.push({ id: q.id, lang: q.lang, ms: Math.round(ms), rank: rank < 0 ? null : rank + 1, top5: docs.slice(0, 5), staleTop5 })
  }
  const lat = rows.map((r) => r.ms).sort((a, b) => a - b)
  const pct = (p) => lat[Math.min(lat.length - 1, Math.ceil((p / 100) * lat.length) - 1)]
  const hit = (k, lang) => { const rs = rows.filter((r) => !lang || r.lang === lang); return rs.filter((r) => r.rank && r.rank <= k).length / rs.length }
  const mrr = rows.reduce((s, r) => s + (r.rank ? 1 / r.rank : 0), 0) / rows.length
  out[mode] = {
    hit1: hit(1), hit3: hit(3), hit5: hit(5), hit5_pl: hit(5, 'pl'), hit5_en: hit(5, 'en'), mrr,
    p50_ms: pct(50), p95_ms: pct(95), max_ms: lat[lat.length - 1],
    stale_in_top5: rows.filter((r) => r.staleTop5.length).map((r) => r.id), rows,
  }
  const s = out[mode]
  console.log(`${mode.padEnd(20)} hit@1 ${(s.hit1*100).toFixed(0)}% hit@5 ${(s.hit5*100).toFixed(0)}% (PL ${(s.hit5_pl*100).toFixed(0)} / EN ${(s.hit5_en*100).toFixed(0)}) MRR ${s.mrr.toFixed(2)} p50 ${s.p50_ms}ms p95 ${s.p95_ms}ms stale ${s.stale_in_top5.join(',') || '-'}`)
}
writeFileSync(outPath, JSON.stringify(out, null, 2))
await store.close()
