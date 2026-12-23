// 가상의 기기 여러 대로 관심 표시 맞추기를 시험한다. redis-server 가 있어야 한다.
//   node tests/sync_sim.mjs [번수] [씨앗]
import {spawn, execFileSync} from 'node:child_process';
import {readFileSync, mkdtempSync, rmSync} from 'node:fs';
import {connect} from 'node:net';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';
const root = new URL('..', import.meta.url).pathname;
const Sync = new Function(readFileSync(root + 'sync.js', 'utf8') + ';return Sync')();
const SCRIPT = execFileSync('python3', ['-c', 'import sys;sys.path.insert(0,"api");import marks;sys.stdout.write(marks.SCRIPT)'], {cwd: root}).toString();
const runs = +(process.argv[2] || 3000), seed0 = +(process.argv[3] || 1);

const dir = mkdtempSync(tmpdir() + '/marks-'), sock = dir + '/r.sock';
const server = spawn('redis-server', ['--port', '0', '--unixsocket', sock, '--save', '', '--appendonly', 'no', '--dir', dir], {stdio: 'ignore'});
process.on('exit', () => { server.kill(); rmSync(dir, {recursive: true, force: true}) });
let io; for (let i = 0; i < 50 && !io; i++) { await new Promise(r => setTimeout(r, 100)); io = await new Promise(r => { const c = connect(sock, () => r(c)); c.on('error', () => r(null)) }) }
let buf = Buffer.alloc(0); const wait = [];
io.on('data', d => { buf = Buffer.concat([buf, d]); for (;;) { const e = buf.indexOf('\r\n'); if (e < 0) return; const t = String.fromCharCode(buf[0]), s = buf.subarray(1, e).toString();
  if (t === '$' && +s >= 0) { if (buf.length < e + 4 + +s) return; const v = buf.subarray(e + 2, e + 2 + +s).toString(); buf = buf.subarray(e + 4 + +s); wait.shift()[0](v) }
  else { buf = buf.subarray(e + 2); t === '-' ? wait.shift()[1](new Error(s)) : wait.shift()[0](t === '$' ? null : s) } } });
const cmd = (...a) => new Promise((ok, no) => { wait.push([ok, no]); io.write(`*${a.length}\r\n` + a.map(x => `$${Buffer.byteLength(String(x))}\r\n${x}\r\n`).join('')) });
const sha = await cmd('SCRIPT', 'LOAD', SCRIPT);
let made = 0;
// 화면이 만든 요청을 서버의 검사가 받아들이는 모양인지도 함께 본다
const call = async (b, now, limit = 1e9) => JSON.parse(await cmd('EVALSHA', sha, 2, 'list:' + b.code, 'gate:' + b.code, JSON.stringify({
  g: b.g, since: b.since, sent: b.sent, late: 60000, dev: b.dev, ops: b.ops.map(([seq, id, m, seen, age]) => ({seq, id, m, seen, age})), limit, now, fresh: (++made).toString(16).padStart(16, '0'), max: 3000, maxr: 5, keep: 1000})));
// 기기 시계는 서버와 off 만큼 다르다
const sync = async (s, now, off = 0) => { for (let i = 0; i < 3; i++) if (Sync.take(s, await call(Sync.ask(s, now + off), now), now + off, now + off)) return; assert.fail('시계를 맞추지 못함') };
const first = async (s, now) => { await sync(s, now); return s }; // 시계를 재 둔 기기
const same = (a, b, m = '값이 다름') => assert.deepEqual(a, b, `${m}\n나온 값 ${JSON.stringify(a)}\n바른 값 ${JSON.stringify(b)}`);
let list = 0; const fresh = () => 'L' + (++list) + '_' + process.pid;
const dev = (c, n, marks = {}) => Sync.start(c, 'device-' + n, marks);

// 1. 정해 둔 상황
const cases = {
  async '늦게 도착한 것이 아니라 늦게 누른 것이 남는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); Sync.press(b, 'p0001', 'no', 2000); await sync(b, 2000); await sync(a, 3000); await sync(b, 3001); same(Sync.view(a), {p0001: 'no'}); same(Sync.view(b), Sync.view(a)) },
  async '답을 못 받아 다시 보내도 한 번만 적는다'() { const c = fresh(), a = await first(dev(c, 'a'), 900); Sync.press(a, 'p0001', 'yes', 1000); const r1 = await call(Sync.ask(a, 1000), 1000); await sync(a, 9000); same(a.v, r1.v); same(Sync.left(a), 0) },
  async '다시 보낸 옛 표시가 그사이 바뀐 것을 덮지 않는다'() { const c = fresh(), a = await first(dev(c, 'a'), 900), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); await call(Sync.ask(a, 1000), 1000); await sync(b, 1100); Sync.press(b, 'p0001', 'no', 1200); await sync(b, 1200); await sync(a, 9000); same(Sync.view(a), {p0001: 'no'}) },
  async '최신을 보고 눌렀으면 시계가 틀려도 남는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 5000); await sync(a, 5000); await sync(b, 5001); Sync.press(b, 'p0001', 'no', 5002); const q = Sync.ask(b, 5002); q.ops[0][4] = 4000; Sync.take(b, await call(q, 5002), 5002, 5002); same(Sync.view(b), {p0001: 'no'}); await sync(a, 6000); same(Sync.view(a), {p0001: 'no'}) },
  async '보내는 동안 또 누른 것은 지워지지 않는다'() { const c = fresh(), a = await first(dev(c, 'a'), 900); Sync.press(a, 'p0001', 'yes', 1000); const r = await call(Sync.ask(a, 1000), 1000); Sync.press(a, 'p0001', 'no', 1001); Sync.take(a, r, 1000, 1001); same(Sync.view(a), {p0001: 'no'}); await sync(a, 1002); same(Sync.view(a), {p0001: 'no'}); same(Sync.left(a), 0) },
  async '지운 표시가 되살아나지 않는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); await sync(a, 1000); await sync(b, 1001); Sync.press(a, 'p0001', '', 1002); await sync(a, 1002); await sync(b, 1003); same(Sync.view(b), {}) },
  async '모두 지우기 전에 누른 것은 버리고 뒤에 누른 것은 받는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); await sync(a, 1000); await sync(b, 1000); Sync.press(b, 'p0002', 'yes', 1500); Sync.clear(a, 2000); same(Sync.view(a), {}); await sync(a, 2000); Sync.press(b, 'p0003', 'no', 2500); await sync(b, 3000); await sync(a, 3001); same(Sync.view(b), {p0003: 'no'}); same(Sync.view(a), Sync.view(b)) },
  async '끊긴 채 모두 지웠어도 그 뒤 다른 기기에서 누른 것은 남는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); await sync(a, 1000); Sync.clear(a, 2000); Sync.press(b, 'p0002', 'yes', 2500); await sync(b, 2500); await sync(a, 9000); await sync(b, 9001); same(Sync.view(a), {p0002: 'yes'}); same(Sync.view(b), Sync.view(a)) },
  async '처음 이을 때 합치고 겹치면 서버 것을 따른다'() { const c = fresh(), a = dev(c, 'a', {p0001: 'yes'}), b = dev(c, 'b', {p0001: 'no', p0002: 'no'}); await sync(a, 1000); await sync(b, 2000); await sync(a, 3000); same(Sync.view(a), {p0001: 'yes', p0002: 'no'}); same(Sync.view(b), Sync.view(a)) },
  async '늦게 온 옛날 답은 버린다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); await sync(a, 1); const old = await call(Sync.ask(a, 2), 2); Sync.press(b, 'p0001', 'yes', 3); await sync(b, 3); await sync(a, 4); Sync.take(a, old, 2, 4); same(Sync.view(a), {p0001: 'yes'}) },
  async '오래돼 지워진 목록은 기기에 남은 것으로 되살린다'() { const c = fresh(), a = dev(c, 'a'); Sync.press(a, 'p0001', 'yes', 1000); Sync.press(a, 'p0002', 'no', 1001); await sync(a, 1002); await cmd('DEL', 'list:' + c); Sync.press(a, 'p0002', 'yes', 2000); await sync(a, 2000); same(Sync.view(a), {p0001: 'yes', p0002: 'yes'}); await sync(a, 2001); const b = dev(c, 'b'); await sync(b, 3000); same(Sync.view(b), {p0001: 'yes', p0002: 'yes'}) },
  async '많이 쌓이면 나눠 보내도 빠지지 않는다'() { const c = fresh(), m = {}; for (let i = 1; i <= 450; i++) m['p' + String(i).padStart(4, '0')] = i % 2 ? 'yes' : 'no'; const a = dev(c, 'a', m); let n = 0; while (Sync.left(a)) { await sync(a, 1000); n++ } same(n, 3); const b = dev(c, 'b'); await sync(b, 2000); same(Sync.view(b), m) },
  async '바뀐 것이 없으면 아무것도 보내지 않는다'() { const c = fresh(), a = dev(c, 'a'); Sync.press(a, 'p0001', 'yes', 1); await sync(a, 1); const r = await call(Sync.ask(a, 2), 2); same(r.items, {}); same(r.full, false) },
  async '한참 뒤에 도착한 요청은 적지 않고 다시 보내면 적는다'() { const c = fresh(), a = await first(dev(c, 'a'), 900); Sync.press(a, 'p0001', 'yes', 1000); const q = Sync.ask(a, 1000); const r = await call(q, 200000); same(r.late, true); same(await cmd('HGET', 'list:' + c, 'p:p0001'), null); await sync(a, 200001); same(Sync.left(a), 0) },
  async '기기 시계가 몇 시간 틀려도 나중에 누른 것이 남는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'), H = 3 * 3600e3, T = 1e9; await sync(a, T, -H); await sync(b, T, H); Sync.press(b, 'p0001', 'no', T + 1000 + H); Sync.press(a, 'p0001', 'yes', T + 2000 - H); await sync(a, T + 2500, -H); await sync(b, T + 9000, H); same(Sync.view(b), {p0001: 'yes'}) },
  async '두 사람이 관심 있음과 먹어봄을 누르면 나중 것 하나만 남는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'ate', 2000); Sync.press(b, 'p0001', 'yes', 1000); await sync(a, 2001); await sync(b, 2002); await sync(a, 2003); same(Sync.view(a), {p0001: 'ate'}); same(Sync.view(b), Sync.view(a)) },
  async '예전에 따로 적은 먹어봄도 받는다'() { const c = fresh(), a = dev(c, 'a'), b = dev(c, 'b'); Sync.press(a, 'p0001', 'yes', 1000); Sync.press(b, 'p0001~ate', 'yes', 1001); await sync(a, 1002); await sync(b, 1003); await sync(a, 1004); same(Sync.view(a), {p0001: 'yes', 'p0001~ate': 'yes'}); Sync.press(a, 'p0001', '', 1005); await sync(a, 1005); await sync(b, 1006); same(Sync.view(b), {'p0001~ate': 'yes'}) },
  async '후기가 가득 차도 관심 표시는 적는다'() { const c = fresh(), a = dev(c, 'a'); for (let i = 1; i <= 7; i++) Sync.press(a, `p000${i}~r~x`, 'aGk=', 1000 + i); Sync.press(a, 'p0001', 'yes', 1010); await sync(a, 1011); const b = dev(c, 'b'); await sync(b, 1012); same(Object.keys(Sync.view(b)).length, 6); same(Sync.view(b).p0001, 'yes') },
  async '긴 후기가 많이 밀려도 나눠 보낸다'() { const a = dev(fresh(), 'a'), len = b => Buffer.byteLength(JSON.stringify(b)); for (let i = 0; i < 100; i++) Sync.press(a, 'p' + (1000 + i) + '~r', '가'.repeat(300), 1000 + i); const q = Sync.ask(a, 2000); assert(q.ops.length > 20 && len(q) < 60000); same(q.ops.map(o => o[0]), q.ops.map((_, i) => i + 1)) },
  async '목록이 지워져도 다른 사람의 후기를 내 것으로 올리지 않는다'() { const a = dev(fresh(), 'a'); await sync(a, 1000); a.srv = {'p0001~r~x': ['남의 후기', 1], 'p0001~r': ['내 후기', 2], 'p0001~ate': ['yes', 3]}; a.g = 'ff'; Sync.take(a, {g: 'aa', v: 1, ack: 0, full: true, items: {}, now: 1}, 1, 1); same(Object.keys(a.out).sort(), ['p0001~ate', 'p0001~r']) },
  async '요청이 너무 많으면 막는다'() { const a = dev(fresh(), 'a'); for (let i = 0; i < 3; i++) assert(!(await call(Sync.ask(a, 1), 1, 3)).busy); assert((await call(Sync.ask(a, 1), 1, 3)).busy) },
  async '서버 시계와 보관 기간을 쓴다'() { const c = fresh(), a = dev(c, 'a'); await first(a, Date.now()); Sync.press(a, 'p0001', 'yes', Date.now()); Sync.take(a, await call(Sync.ask(a, Date.now()), 0), Date.now(), Date.now()); const at = +(await cmd('HGET', 'list:' + c, 'p:p0001')).split(',')[2]; assert(Math.abs(at - Date.now()) < 5000); assert(+(await cmd('TTL', 'list:' + c)) > 900) },
};
for (const [k, f] of Object.entries(cases)) await f().catch(e => { console.log('실패:', k); throw e });
console.log(`정해 둔 상황 ${Object.keys(cases).length}가지 통과`);

// 2. 무작위 상황. late 가 0 이면 정답(가장 나중에 누른 것)과 비교하고, 아니면 모두 같아지는지만 본다
async function random(seed, late) {
  let x = seed * 2654435761 >>> 0 || 1; const R = n => { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; return x % n };
  const c = fresh(), D = Array.from({length: 2 + R(3)}, (_, i) => dev(c, i)), ids = ['p0001', 'p0002', 'p0003', 'p0004'];
  const log = [], air = [], used = []; let t = 1e9; const off = D.map(() => R(7200e3) - 3600e3);
  const arrive = async () => { air.sort((a, b) => a.due - b.due); while (air.length && air[0].due <= t) { const m = air.shift(); if (m.r) Sync.take(D[m.d], m.r, m.from, m.due + off[m.d]); else { const r = await call(m.q, m.due); if (R(4) && (late || !m.dup)) air.push({due: m.due + (late ? R(late) : 0), d: m.d, r, from: m.from}); air.sort((a, b) => a.due - b.due) } } };
  for (let i = 0; i < 60; i++) {
    t += 1 + R(500); await arrive(); const d = R(D.length), k = R(20);
    if (k < 9) { const id = ids[R(4)], m = ['yes', 'no', 'ate', ''][R(4)]; Sync.press(D[d], id, m, t + off[d]); log.push([t, id, m, d]) }
    else if (k === 9) { Sync.clear(D[d], t + off[d]); log.push([t, '', '', d]) }
    else if (k < 17) { const q = structuredClone(Sync.ask(D[d], t + off[d])); used.push([d, q, t + off[d]]); if (R(4)) air.push({due: t + (late ? R(late) : 0), d, q, from: t + off[d]}); await arrive() } // 네 번에 한 번은 요청이 사라진다
    else if (used.length) { const [e, q, from] = used[R(used.length)]; air.push({due: t + (late ? R(late) : 0), d: e, q, from, dup: true}); await arrive() } // 같은 요청이 또 도착한다. 지연이 없는 시험에서는 그 답을 화면이 받지 않는다
  }
  t += 1e5; await arrive();
  for (let k = 0; k < 2; k++) for (const [i, s] of D.entries()) { t += 5; await sync(s, t, off[i]) }
  for (const s of D) { same(Sync.left(s), 0); same(Sync.view(s), Sync.view(D[0]), `씨앗 ${seed}: 기기마다 다름`) }
  const right = {}; for (const [, id, m] of log) if (!id) for (const k in right) delete right[k]; else if (m) right[id] = m; else delete right[id];
  if (!late) same(Sync.view(D[0]), right, `씨앗 ${seed}: 정답과 다름`);
  else { const only = D.map((_, d) => d).filter(d => log.every(l => l[3] === d)); if (only.length) same(Sync.view(D[0]), right) }
  return JSON.stringify(Sync.view(D[0])) === JSON.stringify(right) || Object.keys(right).every(k => Sync.view(D[0])[k] === right[k]) && Object.keys(right).length === Object.keys(Sync.view(D[0])).length;
}
const t0 = Date.now(); let ok = 0;
for (let i = 0; i < runs; i++) await random(seed0 + i, 0);
console.log(`끊김, 사라짐, 두 번 도착 ${runs}번: 모든 기기가 같고 정답과 같음`);
for (let i = 0; i < runs; i++) ok += await random(seed0 + i, 3000);
console.log(`최대 3초씩 늦어지고 순서가 뒤바뀜 ${runs}번: 모든 기기가 같음. 가장 나중에 누른 것과도 같은 경우 ${ok}번`);
console.log(`${((Date.now() - t0) / 1000).toFixed(1)}초`);
process.exit(0);
