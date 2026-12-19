import {test} from 'node:test';
import assert from 'node:assert/strict';
import {ideas, createSurprise} from './Surprise.mjs';
for (const [key,values] of Object.entries(ideas)) {
  test(key+' stays compatible and cycles without immediate repeats',()=>{
    const next=createSurprise(()=>0.45);
    const args=key==='reference'?{mode:'image',visualReference:true}:['music','sound','speech'].includes(key)?{mode:'audio',audioKind:key}:{mode:key};
    const seen=new Set();
    let current='';
    for(let i=0;i<75;i++){
      const out=next({...args,current});
      assert.ok(values.includes(out));
      assert.notEqual(out,current);
      if(i<values.length) seen.add(out);
      current=out;
    }
    assert.equal(seen.size,values.length);
  });
}
test('limits and filters cannot be bypassed',()=>{
  const next=createSurprise();
  assert.equal(next({mode:'video',maxLength:2}),null);
  assert.equal(next({mode:'image',eligible:()=>false}),null);
  assert.equal(next({mode:'audio',audioKind:'speech',eligible:s=>s===ideas.speech[0],current:ideas.speech[0]}),null);
  assert.throws(()=>next({mode:'bad'}));
});
