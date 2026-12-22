"""Offline translation regression checks. Requires the app test environment and Node."""
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'platform'))
import app

studio = app.APP_HTML
pricing = app._pricing_page()
pages = [studio, app.LIBRARY_HTML, app.AUTH_HTML, app._localize_info(app.GALLERY_HTML, 'en'),
         app._localize_pricing(pricing, 'en')]
for page in pages:
    assert page.count('const mfUi =') == 1
source = re.search(r'<h1[^>]*>.*?</h1>\s*<p>(.*?)</p>', pricing, re.S)[1]
numbers = re.findall(r'\d+', source)
translations = {}
for lang, replacements in app._PRICING_TPL.items():
    translated = app._localize_pricing(pricing, lang)
    paragraph = re.search(r'<h1[^>]*>.*?</h1>\s*<p>(.*?)</p>', translated, re.S)[1]
    assert numbers == re.findall(r'\d+', paragraph) and 'make video.' not in paragraph
    translations[lang] = [paragraph, re.sub(r'\\(\d)', r'$\1', replacements[0])]

def part(a, b):
    start = studio.index(a)
    return studio[start:studio.index(b, start)]

payload = {
    'scripts': [s for page in pages for s in re.findall(r'<script[^>]*>(.*?)</script>', page, re.S)],
    'labels': part('const mfUi =', 'function mfApplyLang()'),
    'prompts': part('const TASK_PLACEHOLDERS =', 'function promptCap()'),
    'renderer': part('function renderComposerLabels()', 'function improve()'),
    'event': part("document.addEventListener('mf:language',", '  loadSurprisePools();'),
    'page': app._I18N_CLIENT_SCRIPT.split('>', 1)[1].split('</script>')[0],
    'source': source, 'translations': translations, 'pattern': app._PRICING_SRC_PATTERNS[0],
}
assert "document.dispatchEvent(new Event('mf:language'))" in studio
test = r"""
const assert=require('node:assert/strict'), vm=require('node:vm');
const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
for (const script of data.scripts) new vm.Script(script);
const node={nodeType:3,nodeValue:'Video Models'};
const item={childNodes:[node],getAttributeNode:()=>null};
const listeners={};
const document={
  cookie:'mf_lang=fr', documentElement:{}, body:{},
  querySelectorAll:s=>s.includes('.foot-head')?[item]:[],
  querySelector:()=>null,addEventListener:(name,fn)=>listeners[name]=fn
};
const localStorage={getItem:()=> 'en'};
const ctx=vm.createContext({document,localStorage,MutationObserver:class{},assert});
vm.runInContext(data.labels + data.prompts + data.renderer + `
  let mode=0,editorOpen=false,redraws=0;
  const MODES=['Video','Image','Audio'], s={task:3}, entry=()=>({}),
    p={value:'Characters',setAttribute(){}}, modes={},
    $=name=>name==='#prompt'?p:modes, ic=()=>'', btn=(k,t)=>t,flag=()=>'',esc=x=>x;
  function improve() {}
  function extras() {}
  function strip() {}
  function toolbar(){redraws++}
` + data.event,ctx);
for(const [lang,expected] of Object.entries({es:'Imagen',fr:'Image',de:'Bild',pt:'Imagem',en:'Image'})){
  ctx.nextLang=lang;
  vm.runInContext('mfLang=nextLang;mfUi.apply(mfLang)',ctx);
  for (const mode of [0,1,2]){
    vm.runInContext('mode='+mode,ctx);
    listeners['mf:language']();
    assert(vm.runInContext('modes.innerHTML',ctx).includes(expected));
    assert.equal(vm.runInContext('p.value',ctx),'Characters');
    assert.equal(vm.runInContext('p.placeholder===promptsFor()',ctx),lang==='en');
  }
  assert.equal(node.nodeValue==='Video Models',lang==='en');
  assert.equal(vm.runInContext("mfSetT('Create a character')==='Create a character'",ctx),lang==='en');
}
assert.equal(vm.runInContext('redraws',ctx),15);
(async()=>{
  for(const [lang,[target,repl]] of Object.entries(data.translations)){
    let count=0;
    const n={nodeValue:data.source,parentElement:{closest:()=>null}};
    document.createTreeWalker=()=>({currentNode:n,nextNode:()=>++count===1});
    vm.runInNewContext(data.page,{
      NodeFilter:{SHOW_TEXT:4},document,MutationObserver:class{},
      window:{localStorage:{getItem:()=>lang}},
      fetch:async()=>({json:()=>({dict:{},pricing:[[data.pattern,repl]]})})
    });
    await new Promise(setImmediate);
    assert.equal(n.nodeValue,target);
  }
  console.log('PASS: shell syntax, live language event, draft preservation, English reset, pricing parity');
})().catch(err=>{console.error(err);process.exitCode=1});
"""
subprocess.run(['node', '-e', test], input=json.dumps(payload), text=True, check=True)
