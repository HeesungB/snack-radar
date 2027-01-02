"""관심 표시를 기기끼리 맞춘다.

화면은 못 보낸 표시를 보내고, 서버는 규칙대로 합친 뒤 그 기기가 아직 못 본 것만 돌려준다.
비교하고 적는 일은 저장 공간 안에서 한 동작(SCRIPT)으로 끝나므로 다른 기기가 끼어들 수 없다.

어느 표시를 남길지 정하는 순서
  1. 이미 처리한 표시(기기마다 매긴 순서로 안다)는 다시 적지 않는다.
  2. 같은 기기에서 누른 것끼리는 나중 순서를 남긴다.
  3. 그 상품의 최신 번호를 보고 누른 것이면 그대로 적는다.
  4. 못 보고 누른 것이면 더 나중에 누른 것을 남긴다. 시각까지 같으면 기기 번호로 정한다.
누른 때는 '보낸 때에서 몇 초 전에 눌렀는지'로 계산한다. 보낸 때는 기기가 미리 재 둔 서버 시계로 적는다.
처음 이을 때 합치는 표시는 누른 때를 모르므로 서버에 없는 상품만 적는다.

적는 것은 세 가지다.
  p0001          관심 있음(yes), 관심 없음(no), 먹어봄(ate) 가운데 하나
  p0001~ate      12월 23일 하루 동안 먹어봄을 따로 적던 이름. 읽을 때는 먹어봄으로 보고, 다시 누르면 지운다
  p0001~r~주인   후기. 주인은 기기 번호를 되돌릴 수 없게 바꾼 글자라서, 그 기기만 고치고 지울 수 있다.
                 화면은 자기 후기를 p0001~r 로 보내고 받는다. 기기 번호는 다른 사람에게 알려 주지 않는다.
"""
import base64
import hashlib
import json
import os
import re
import secrets
import urllib.request
from http.server import BaseHTTPRequestHandler

SHARED = "snack-radar-shared-list-00000001"  # 모두가 함께 쓰는 목록. template.html 의 LIST 와 같아야 한다
ORIGINS = {"https://snack-radar-seoul.vercel.app", "https://heesungb.github.io"}  # 뒤의 것은 옛 주소다. 아직 못 보낸 표시를 받는다
KEEP = 365 * 24 * 3600  # 1년 동안 열지 않은 목록은 지워진다
PER_MINUTE = 60  # 한 곳에서 1분에 받는 요청 수
MAX_OPS, MAX_ITEMS, MAX_BODY = 200, 3000, 60_000
MAX_REVIEWS, MAX_TEXT = 1000, 300  # 후기 수와 후기 하나의 글자 수
MAX_AGE = 400 * 24 * 3600 * 1000
LATE = 60_000  # 보낸 때와 1분 넘게 차이 나면 적지 않고, 시계를 다시 맞춰 보내게 한다

SCRIPT = r"""
local q = cjson.decode(ARGV[1])
local list, gate = KEYS[1], KEYS[2]
local n = redis.call('INCR', gate)
if n == 1 then redis.call('EXPIRE', gate, 60) end
if n > q.limit then return '{"busy":true}' end

local now = q.now
if now == 0 then
  local t = redis.call('TIME')
  now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
end
if #q.ops > 0 and (q.sent == 0 or math.abs(now - q.sent) > q.late) then
  return cjson.encode({late = true, now = now})
end
local function said(k) return string.find(k, '~r~', 1, true) ~= nil end
local raw, h, count = redis.call('HGETALL', list), {}, {[true] = 0, [false] = 0}
for i = 1, #raw, 2 do
  h[raw[i]] = raw[i + 1]
  if string.sub(raw[i], 1, 2) == 'p:' then count[said(raw[i])] = count[said(raw[i])] + 1 end
end

local function int(x) return string.format('%.0f', x) end
local function unpack4(s)
  if not s then return nil end
  local m, rev, at, dev = string.match(s, '^([^,]*),(%d+),(%d+),(.*)$')
  return {m = m, rev = tonumber(rev), at = tonumber(at), dev = dev}
end
local function pack4(x) return x.m .. ',' .. int(x.rev) .. ',' .. int(x.at) .. ',' .. x.dev end

local g = h.g or q.fresh
local known = q.g == g
local since = known and q.since or 0
local v = tonumber(h.v or '0')
local wiped = unpack4(h.c)
local mine = 'd:' .. q.dev
local last = tonumber(h[mine] or '0')
local dirty = h.g == nil

for _, o in ipairs(q.ops) do
  if o.seq > last then
    last, dirty = o.seq, true
    local seen = known and o.seen or 0
    local at = o.age >= 0 and math.max(math.min(q.sent, now) - o.age, 1) or 0
    local function wins(x)
      return not x or x.rev <= seen or x.dev == q.dev or at > x.at or (at == x.at and q.dev > x.dev)
    end
    if o.id == '' then
      v = v + 1
      for k, s in pairs(h) do
        if string.sub(k, 1, 2) == 'p:' and s and wins(unpack4(s)) then
          h[k] = false
          count[said(k)] = count[said(k)] - 1
          redis.call('HDEL', list, k)
        end
      end
      local newer = wins(wiped)
      wiped = {m = '', rev = v, at = newer and at or wiped.at, dev = newer and q.dev or wiped.dev}
      redis.call('HSET', list, 'c', pack4(wiped))
    else
      local k = 'p:' .. o.id
      local old = unpack4(h[k] or nil)
      local ok
      if at == 0 then ok = not old else ok = wins(old) and wins(wiped) end
      local kind = said(k)
      if ok and (old or count[kind] < (kind and q.maxr or q.max)) then
        if not old then count[kind] = count[kind] + 1 end
        if old and at <= old.at then at = old.at + 1 end
        v = v + 1
        h[k] = pack4({m = o.m, rev = v, at = at, dev = q.dev})
        redis.call('HSET', list, k, h[k])
      end
    end
  end
end

if dirty then redis.call('HSET', list, 'g', g, 'v', int(v), mine, int(last)) end
redis.call('EXPIRE', list, q.keep)
local full = not known or (wiped ~= nil and wiped.rev > since)
local items = {}
for k, s in pairs(h) do
  if string.sub(k, 1, 2) == 'p:' and s then
    local x = unpack4(s)
    if full or x.rev > since then items[string.sub(k, 3)] = {x.m, x.rev} end
  end
end
return cjson.encode({now = now, g = g, v = v, ack = last, full = full, items = items})
"""


class Bad(Exception):
    pass


def number(x, low, high):
    if type(x) is not int or not low <= x <= high:
        raise Bad("숫자가 맞지 않음")
    return x


def word(x, shape):
    if not isinstance(x, str) or not re.fullmatch(shape, x):
        raise Bad("글자가 맞지 않음")
    return x


def review(x):
    """후기는 거절하지 않고 다듬는다. 거절하면 그 기기의 다른 표시까지 못 보내게 된다."""
    if not isinstance(x, str):
        raise Bad("글자가 맞지 않음")
    x = re.sub("[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", x).encode("utf-8", "ignore").decode()
    x = re.sub(r"\n{3,}", "\n\n", x.strip())[:MAX_TEXT].strip()
    return base64.urlsafe_b64encode(x.encode()).decode()


def owner(dev):
    return hidden("review:" + dev)[:12]


def check(body):
    """정해 둔 모양의 요청만 받는다."""
    big = 2 ** 50
    if not isinstance(body, dict) or not isinstance(body.get("ops"), list) or len(body["ops"]) > MAX_OPS:
        raise Bad("모양이 맞지 않음")
    dev, ops = word(body.get("dev"), r"[A-Za-z0-9_-]{8,16}"), []
    for o in body["ops"]:
        if not isinstance(o, list) or len(o) != 5:
            raise Bad("모양이 맞지 않음")
        seq, pid, mark, seen, age = o
        word(pid, r"(p\d{4,8}(~ate|~r)?)?")
        if pid.endswith("~r"):
            pid, mark = pid + "~" + owner(dev), review(mark)
        else:
            word(mark, "(yes)?" if pid.endswith("~ate") else "(yes|no|ate)?")
        ops.append({"seq": number(seq, 1, big), "id": pid, "m": mark,
                    "seen": number(seen, 0, big), "age": min(number(age, -1, big), MAX_AGE)})
    if any(a["seq"] >= b["seq"] for a, b in zip(ops, ops[1:])):
        raise Bad("순서가 맞지 않음")
    if body.get("code") == SHARED and any(not o["id"] for o in ops):
        raise Bad("함께 쓰는 목록은 한 번에 지울 수 없음")
    return word(body.get("code"), r"[A-Za-z0-9_-]{32}"), {
        "g": word(body.get("g"), r"[a-f0-9]{0,16}"), "since": number(body.get("since"), 0, big), "sent": number(body.get("sent"), 0, big),
        "dev": dev, "ops": ops}


def redis(*args):
    url = os.environ.get("KV_REST_API_URL") or os.environ["UPSTASH_REDIS_REST_URL"]
    key = os.environ.get("KV_REST_API_TOKEN") or os.environ["UPSTASH_REDIS_REST_TOKEN"]
    req = urllib.request.Request(url, json.dumps(args).encode(), {"Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read())["result"]


def hidden(x):
    return hashlib.sha256(x.encode()).hexdigest()


def merge(body, ip, now=0):
    code, q = check(body)
    q.update(limit=PER_MINUTE, now=now, fresh=secrets.token_hex(8), max=MAX_ITEMS, maxr=MAX_REVIEWS, keep=KEEP, late=LATE)
    # 링크 번호와 접속 주소는 그대로 적지 않고 되돌릴 수 없는 글자로 바꾼다
    out = json.loads(redis("EVAL", SCRIPT, "2", "list:" + hidden(code), "gate:" + hidden(ip), json.dumps(q)))
    if "items" in out:
        items, me = {}, "~" + owner(q["dev"])
        for k, (m, rev) in (out["items"] or {}).items():  # Upstash 는 빈 목록을 [] 로 준다
            if "~r~" in k:
                k, m = k.removesuffix(me), base64.urlsafe_b64decode(m).decode()
            items[k] = [m, rev]
        out["items"] = items
    return out


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        origin = self.headers.get("Origin", "")
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if origin not in ORIGINS:
                code, out = 403, {"error": "허용하지 않은 곳"}
            elif not 0 < size <= MAX_BODY:
                code, out = 413, {"error": "크기가 맞지 않음"}
            else:
                out = merge(json.loads(self.rfile.read(size)), self.headers.get("X-Real-Ip", ""))
                code = 429 if out.get("busy") else 200
        except (Bad, ValueError) as e:
            code, out = 400, {"error": str(e)[:80] if isinstance(e, Bad) else "모양이 맞지 않음"}
        except Exception as e:
            print("저장 공간 오류:", type(e).__name__)  # 주소나 내용은 기록에 남기지 않는다
            code, out = 503, {"error": "저장 공간을 쓸 수 없음"}
        raw = json.dumps(out, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Vary", "Origin")
        if origin in ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.end_headers()
        self.wfile.write(raw)
