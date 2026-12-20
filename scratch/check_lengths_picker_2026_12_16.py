import pathlib,sys
sys.path.insert(0,'platform'); import app
src=pathlib.Path('platform/app.py').read_text(); f=[]
def c(x,m):
 if not x:f.append(m)
c(app.UNIVERSAL_LONG_LENGTHS==(30,45,60,90,120),'standard lengths')
c(app.duration_plan('hailuo23',30,resolution='1080p')['segments']==[6]*5,'Hailuo 1080 chain')
c(45 not in app.offered_lengths('veo3') and 30 in app.offered_lengths('veo3'),'Veo exact')
c(app.duration_plan('luma_ray32',30)['segments']==[5]*6,'Luma 5s chain')
c(max(app.duration_plan('ltx25_fast',30,resolution='4K')['segments'])<=10,'LTX high size')
c(app.offered_lengths('vidu_q4',resolution='720p')[:13]==list(range(3,16)),'Q4 low bounds')
c(app.offered_lengths('omni12',resolution='4K')[0]==5,'Omni 4K min')
for m in ('grok15_lite','magi2','grok_unc'): c(m not in app.CHAIN_CONTINUATION_MODELS,m+' exception')
c(app.MODEL_PROVIDER_MODE_OVERRIDES.get('kling3')=={'text':'toapis','image':'toapis'},'prior Kling routing')
c('chain_index' in src and 'chain_cost_segments' in src,'chain idempotency/cost')
# Exact composer re-pin (2026-12-19): the catalog search and
# group controls are the composer's picker sheet now (pickList
# with its search input); the Free Templates group still leads
# the template entries.
c("Free Templates and Tools" in src and "function pickList(" in src and 'id="query" type="search"' in src,'picker')
c('length_options' in src,'config length options')
if f: print('FAIL',f);raise SystemExit(1)
print('ALL LENGTH PICKER CHECKS PASSED')
