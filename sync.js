// 관심 표시를 기기에 먼저 저장하고 서버와 맞추는 규칙. 화면(template.html)과 시험(tests/sync_sim.mjs)이 함께 쓴다.
// 상태 s: code 링크 번호, dev 기기 번호, seq 이 기기에서 누른 순서, g 서버 목록의 이름, v 여기까지 본 번호, gap 서버 시계와의 차이(rtt 잴 때 걸린 시간, timed 잰 때),
//         표시의 이름은 상품(관심 있음, 관심 없음, 먹어봄 가운데 하나), 상품~r(내 후기), 상품~r~주인(다른 사람 후기, 받기만 한다)이다
//         srv 서버에서 받은 표시 {상품:[표시,번호]}, out 못 보낸 표시 {상품:[순서,표시,본 번호,누른 때]}, wipe 못 보낸 모두 지우기
const Sync={
 start(code,dev,marks){const s={code,dev,seq:0,g:'',v:0,gap:null,rtt:0,timed:0,srv:{},out:{},wipe:null};
  for(const id in marks)if(!id.includes('~r'))s.out[id]=[++s.seq,marks[id],0,null];return s}, // 누른 때를 모르는 표시는 서버에 없을 때만 들어간다
 press(s,id,m,now){s.out[id]=[++s.seq,m,s.v,now]},
 clear(s,now){s.out={};s.wipe=[++s.seq,'',s.v,now]},
 left(s){return Object.keys(s.out).length+(s.wipe?1:0)},
 view(s){const o={};if(!s.wipe)for(const id in s.srv)if(s.srv[id][0])o[id]=s.srv[id][0];
  for(const id in s.out)if(s.out[id][1])o[id]=s.out[id][1];else delete o[id];return o},
 ask(s,now){const all=Object.entries(s.out);if(s.wipe)all.push(['',s.wipe]);
  const ops=[];let size=0; // 후기가 많이 밀려도 서버가 받는 크기를 넘지 않게 누른 순서대로 나눠 보낸다
  for(const[id,[seq,m,seen,at]]of all.sort((a,b)=>a[1][0]-b[1][0])){size+=60+m.length*3;if(ops.length===200||size>40000)break;
   ops.push([seq,id,m,seen,at===null?-1:Math.max(0,Math.round(now-at))])}
  return{code:s.code,dev:s.dev,g:s.g,since:s.v,sent:s.gap===null?0:Math.max(0,Math.round(now+s.gap)),ops}},
 take(s,r,from,to){ // from 보낸 때, to 받은 때. 늦어서 적지 않았다고 하면 시계만 맞추고 false 를 준다
  // 빨리 돌아온 답일수록 시계 차이가 정확하다. 더 빠른 답이 오거나 1시간이 지났거나 서버가 늦었다고 할 때만 다시 잰다
  if(to-from<=10000&&(r.late||s.gap===null||to-from<=s.rtt||Math.abs(to-s.timed)>3600000)){s.gap=Math.round(r.now-(from+to)/2);s.rtt=to-from;s.timed=to}
  if(r.late)return false;
  for(const id in s.out)if(s.out[id][0]<=r.ack)delete s.out[id]; // 보내는 동안 새로 누른 것은 순서가 더 뒤라 남는다
  if(s.wipe&&s.wipe[0]<=r.ack)s.wipe=null;
  if(r.g===s.g&&r.v<s.v)return true; // 늦게 도착한 옛날 답
  const old=s.g&&r.g!==s.g&&!s.wipe?s.srv:{}; // 서버 목록이 오래돼 지워졌으면 이 기기의 것을 다시 올린다
  s.srv=r.full?r.items:{...s.srv,...r.items};s.g=r.g;s.v=r.v;
  for(const id in old)if(old[id][0]&&!s.srv[id]&&!s.out[id]&&!id.includes('~r~'))s.out[id]=[++s.seq,old[id][0],0,null];
  return true}
};
