"""Evidence-bound UI feature exercises built from training references only."""
import json,re,subprocess,random
from v4_patterns import WEB,require,load
from v4_patterns_art import build as bundle
from v4_variety_repairs import call

# Domain, collection heading, label for a quantity, object names, high-attention threshold.
DOMAINS={
 'fintech_ledger':('Settlement desk','unmatched invoices','Beacon,Elm,Quartz,Slate,East pier,Crossing',40),
 'cloud_deploy':('Release watch','pending checks','Edge proxy,Preview API,Build queue,Relay,Storage,Index',12),
 'erp_master_detail':('Approval inbox','open requests','Transport,Operations,Procurement,Finance,Dispatch,Field work',20),
 'auth_rbac_suite':('Access review','expiring grants','Maintainers,Reviewers,Support,Developers,Guests,Auditors',5),
 'ops_keyboard':('Triage board','active alerts','Database,Edge,Cache,Scheduler,Worker,Primary API',15),
 'collab_workspace':('Team capacity','unassigned hours','Studio,Research,Design,Editorial,Learning,Delivery',30),
 'ecom_admin':('Stock desk','unfilled orders','Bags,Lighting,Objects,Tables,Prints,Ceramics',50),
}
MODES=[
('an attention toggle that isolates entries above LIMIT and restores all on a second press',
 "let only=$state(false)","only?entries.filter(e=>e.count>LIMIT):entries",
 '<button aria-pressed={only} onclick={()=>only=!only}>Above LIMIT</button>','toggle','only=!only','only=false'),
('an incremental list that reveals two more at a time, initially showing the first two',
 "let limit=$state(2)","entries.slice(0,limit)",
 '<button disabled={limit>=entries.length} onclick={()=>limit+=2}>Show more</button>','more','limit+=2','limit+=0'),
('case-insensitive substring filtering with whitespace trimming and a clear action',
 "let query=$state('')","entries.filter(e=>e.name.toLowerCase().includes(query.trim().toLowerCase()))",
 '<label>Find <input type="search" bind:value={query}/></label><button onclick={()=>query=""}>Clear</button>','search','.includes(query.trim().toLowerCase())','.includes(query)'),
('a three-page carousel of two records per page, cycling back to page one',
 "let offset=$state(0)","entries.slice(offset,offset+2)",
 '<button onclick={()=>offset=(offset+2)%entries.length}>Next pair</button>','next','offset+2)%','offset+1)%'),
('a select that switches from original order to largest first, with alphabetical tie breaking',
 "let order=$state('manual')","order==='manual'?entries:entries.toSorted((a,b)=>b.count-a.count || a.name.localeCompare(b.name))",
 '<label>Order <select bind:value={order}><option value="manual">Initial</option><option value="high">Largest first</option></select></label>','sort','b.count-a.count','a.count-b.count'),
('a reversible local queue that sets aside the first visible record, one at a time, and undoes in reverse order',
 'let held=$state<string[]>([])','entries.filter(e=>!held.includes(e.name))',
 '<button disabled={!visible.length} onclick={()=>held.push(visible[0].name)}>Set aside</button><button disabled={!held.length} onclick={()=>held.pop()}>Undo</button>','hold','visible[0].name','visible.at(-1)!.name'),
('a slider from 0 through MAX for the inclusive minimum count, starting at zero',
 'let floor=$state(0)','entries.filter(e=>e.count>=floor)',
 '<label>At least {floor} <input type="range" min="0" max="MAX" bind:value={floor}/></label>','range','e.count>=floor','e.count>floor'),
('a first-in first-out rotation that keeps all records visible and moves the first one to the end',
 'let queue=$state(entries.slice())','queue',
 '<button onclick={()=>queue=[...queue.slice(1),queue[0]]}>Rotate queue</button>','rotate','queue.slice(1),queue[0]','queue.slice(1).reverse(),queue[0]'),
('a two-way switch between all entries and the three smallest values in ascending order',
 "let compact=$state(false)","compact?entries.toSorted((a,b)=>a.count-b.count).slice(0,3):entries",
 '<label><input type="checkbox" bind:checked={compact}/> Lowest three</label>','low','slice(0,3)','slice(0,2)'),
('a single-record inspector with a native jump menu, initially selecting the first record',
 'let choice=$state(0)','[entries[choice]]',
 '<label>Inspect <select bind:value={choice}>{#each entries as entry,i}<option value={i}>{entry.name}</option>{/each}</select></label>','jump','[entries[choice]]','[entries[0]]')]
BADGES=[
 ('total','visible.reduce((n,e)=>n+e.count,0)'),
 ('largest value','Math.max(0,...visible.map(e=>e.count))'),
 ('number of groups above LIMIT','visible.filter(e=>e.count>LIMIT).length'),
 ('rounded mean','visible.length?Math.round(visible.reduce((n,x)=>x.count+n,0)/visible.length):0'),
 ('spread','visible.length?Math.max(...visible.map(e=>e.count))-Math.min(...visible.map(e=>e.count)):0'),
 ('sum of all excess above LIMIT','visible.reduce((n,e)=>n+Math.max(0,e.count-LIMIT),0)'),
 ('count of active groups','visible.reduce((n,e)=>n+Number(e.count>0),0)'),
 ('sum of the top two','visible.map(e=>e.count).toSorted((a,b)=>b-a).slice(0,2).reduce((x,y)=>x+y,0)')]
VIEWS=[
 ('a horizontal bar chart with an individual scale up to MAX',
  '<span>{e.name}</span><strong>{e.count}</strong><i style:width={100*e.count/MAX+"%"}></i>',
  'li{display:grid;grid-template-columns:1fr auto}i{grid-column:1/-1;background:var(--tone);height:.4rem}'),
 ('a ranked editorial list with two-digit list positions and dotted separators',
  '<small>{String(i+1).padStart(2,"0")}</small><span>{e.name}</span><b>{e.count}</b>',
  'li{display:flex;gap:1rem;align-items:baseline;border-bottom:1px dotted}b{font:2rem Georgia;margin-left:auto}'),
 ('a responsive tile wall with a proportional ring in each tile',
  '<span>{e.name}</span><b style:--arc={360*e.count/MAX+"deg"}>{e.count}</b>',
  'ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(12rem,100%),1fr));gap:1rem}li{border:1px solid;text-align:center}b{display:grid;place-items:center;aspect-ratio:1;width:6rem;margin:1rem auto;border-radius:50%;font-size:1.5rem;background:radial-gradient(closest-side,var(--paper) 83%,transparent 85%),conic-gradient(var(--tone) var(--arc),transparent 0)}'),
 ('segmented five-step meters using nearest-step rounding relative to MAX',
  '<span>{e.name} · {e.count}</span><div aria-hidden="true">{#each Array(5) as _,j}<i class={{active:j<Math.round(5*e.count/MAX)}}></i>{/each}</div>',
  'div{display:flex;gap:4px}i{flex:1;height:.7rem;border:1px solid var(--tone)}.active{background:var(--tone)}'),
 ('a ledger with a signed difference from LIMIT in its last column',
  '<span>{e.name}</span><strong>{e.count}</strong><small>{e.count>LIMIT?"+":""}{e.count-LIMIT} vs goal</small>',
  'li{display:grid;grid-template-columns:minmax(0,1fr) 3rem 6rem;align-items:center;border-bottom:1px solid}small{text-align:end}'),
 ('a dot plot on a common 0–MAX scale, with a reference line at LIMIT',
  '<span>{e.name} / {e.count}</span><div aria-hidden="true"><i style:left={100*e.count/MAX+"%"}></i></div>',
  'div{position:relative;height:2px;background:currentColor;margin:1rem .6rem .25rem}div:before{content:"";position:absolute;left:50%;height:1rem;top:-.5rem;border-left:2px dashed}i{position:absolute;top:-.5rem;transform:translateX(-50%);width:1rem;height:1rem;border-radius:50%;background:var(--tone)}'),
 ('a responsive card grid using native meters with a low threshold of LIMIT',
  '<strong>{e.count}</strong><span>{e.name}</span><meter aria-label={e.name} value={e.count} min="0" low="LIMIT" max="MAX"></meter>',
  'ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(13rem,100%),1fr));gap:.7rem}li{display:grid;gap:.5rem;outline:1px solid;padding:1rem}meter{width:100%}strong{font-size:2rem}'),
 ('a status list with a text warning above LIMIT and an inline count',
  '<span>{e.name} ({e.count})</span>{#if e.count>LIMIT}<b>Attention</b>{:else}<small>In range</small>{/if}',
  'li{display:flex;justify-content:space-between;align-items:baseline;gap:.75rem;flex-wrap:wrap}b{border:1px solid;padding:.2rem .5rem;border-radius:2rem}')]

def controller(action,decl,read,control):
    # Separate event handlers for reversible actions. Derived selectors keep the
    # original order available for reset, including when the result is empty.
    if action=='hold':
        decl+='''
  function holdFirst(){
    if(visible.length) held.push(visible[0].name)
  }
  function restore(){held.pop()}'''
        control=control.replace('()=>held.push(visible[0].name)','holdFirst').replace('()=>held.pop()','restore')
    if action=='next':
        decl+='\n  function advance(){offset=(offset+2)%entries.length}'
        control=control.replace('()=>offset=(offset+2)%entries.length','advance')
    if action=='more':
        decl+='\n  const expand=()=>{if(limit<entries.length) limit+=2}'
        control=control.replace('()=>limit+=2','expand')
    if action=='rotate':
        decl+='\n  function rotate(){\n    if(queue.length<2)return\n    queue=[...queue.slice(1),queue[0]]\n  }'
        control=control.replace('()=>queue=[...queue.slice(1),queue[0]]','rotate')
    if action=='sort':
        decl+='\n  function rank(a:typeof entries[number],b:typeof entries[number]){return b.count-a.count || a.name.localeCompare(b.name)}'
        read="order==='manual'?entries:entries.toSorted(rank)"
    if action=='range':
        decl+='\n  const meetsFloor=(e:typeof entries[number])=>e.count>=floor'
        read='entries.filter(meetsFloor)'
    if action=='search':
        decl+='\n  const clear=()=>{query=""}'
        control=control.replace('()=>query=""','clear')
    return decl,read,control


def statistics(ba,measure):
    return [
        'let summary=$derived(MEASURE)',
        '''function peak(){
    let largest=0
    for(const item of visible) if(item.count>largest)largest=item.count
    return largest
  }
  let summary=$derived(peak())''',
        '''const above=(e:typeof entries[number])=>e.count>LIMIT
  let summary=$derived(visible.filter(above).length)''',
        '''let total=$derived(visible.reduce((sum,row)=>sum+row.count,0))
  let summary=$derived(visible.length?Math.round(total/visible.length):0)''',
        '''function spread(items:typeof entries){
    if(!items.length)return 0
    const series=items.map(e=>e.count)
    return Math.max(...series)-Math.min(...series)
  }
  let summary=$derived(spread(visible))''',
        '''function excess(){
    let result=0
    for(const item of visible) result+=Math.max(0,item.count-LIMIT)
    return result
  }
  let summary=$derived(excess())''',
        '''const active=(items:typeof entries)=>items.reduce((n,e)=>n+Number(e.count>0),0)
  let summary=$derived(active(visible))''',
        '''function leadingPair(){
    let first=0,second=0
    for(const {count} of visible){
      if(count>=first){second=first;first=count}
      else if(count>second)second=count
    }
    return first+second
  }
  let summary=$derived(leadingPair())'''
    ][ba].replace('MEASURE',measure)


def interface(title,unit,theme,entries,limit,order):
    mo,vi,ba=order
    desc,decl,read,control,action,original,fault=MODES[mo]
    decl,read,control=controller(action,decl,read,control)
    label,view,style=VIEWS[vi]
    count,measure=BADGES[ba]
    palette='--paper:#121d27;--ink:#e1edf5;--tone:#73dbbb' if theme=='dark' else '--paper:#fffaf1;--ink:#232131;--tone:#aa4226'
    spec=f'Extend the {theme} {title} with a local Svelte 5 panel for {unit}. Use {label} and {desc}. Announce the {count} across the visible entries (zero when empty).'
    src="""<script lang="ts">
  const entries=DATA
  DECL
  let visible=$derived(READ)
  STATISTICS
</script>
<section>
  <header><h2>TITLE</h2><p>UNIT</p></header>
  <nav aria-label="TITLE controls">CONTROL</nav>
  <output aria-live="polite">BADGE · {summary}</output>
  <ul>
    {#each visible as e,i (e.name)}
      <li data-name={e.name}>VIEW</li>
    {/each}
  </ul>
  {#if !visible.length}<p>No matches</p>{/if}
</section>
<style>
  section{PALETTE;color:var(--ink);background:var(--paper);padding:clamp(1rem,4vw,3rem);font:1rem/1.5 system-ui;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
  h2{font-size:clamp(1.8rem,5vw,4rem);line-height:1.02;letter-spacing:-.045em;margin:0}
  nav{display:flex;align-items:center;flex-wrap:wrap;gap:1rem;border-block:1px solid;padding:1rem .5rem}
  nav :global(:is(input,select,button)){font:inherit;accent-color:var(--tone);color:var(--ink);background:var(--paper);min-height:44px;max-width:100%;box-sizing:border-box}
  nav :global(button){padding:.4rem 1rem;border-radius:2rem;border:1px solid;cursor:pointer}
  nav :global(:focus-visible){outline:3px solid var(--tone);outline-offset:3px}
  output{display:block;padding-block:1rem;font-weight:650;color:var(--tone)}
  ul{padding:0;list-style:none;margin:0}li{padding-block:.65rem}
  STYLE
  @media(prefers-reduced-motion:no-preference){li{animation:enter .24s ease-out}@keyframes enter{from{opacity:0;transform:translateY(.4rem)}}}
</style>"""
    if action=='low':
        style+='nav label{display:flex;gap:.75rem;align-items:center;cursor:pointer}'
    elif '<label>' in control:
        style+='nav label{display:grid;gap:.65rem;flex:1 1 12rem;min-width:0}nav label :global(:is(select,input)){width:100%;margin:0;min-width:0}'
    if '<select' in control:
        style+='nav select{height:max(44px,2.75rem)}'
    if vi in (0,3,6):
        # A fixed-width rail gives controls a stable location as the result changes.
        start=src.index('  <header>')
        end=src.index('  <ul>')
        src=src[:start]+'  <aside>\n'+src[start:end]+'  </aside>\n'+src[end:]
        style+='@media(min-width:840px){section{display:grid;grid-template-columns:minmax(16rem,1fr) 2fr;gap:1rem 4vw}aside{min-width:0}h2{font-size:clamp(2rem,3.25vw,4rem)}}'
        spec+=' Group title, controls and readout in a side rail on wide screens.'
    if vi in (1,4):
        badge='  <output aria-live="polite">BADGE · {summary}</output>'
        src=src.replace(badge,'').replace('</ul>','</ul>\n  <footer>'+badge.strip()+'</footer>')
        style+='footer{border-block-start:3px double;text-align:right}h2{font-family:Georgia,serif;font-weight:400}'
        spec+=' Set a serif headline and place the live result below the records.'
    if vi in (2,5):
        badge='  <output aria-live="polite">BADGE · {summary}</output>'
        src=src.replace(badge,'').replace('</header>',badge.strip()+'</header>')
        style+='header{display:flex;align-items:baseline;justify-content:space-between;gap:1rem;flex-wrap:wrap}output{margin-left:auto}'
        spec+=' Keep the live result in a wrapping masthead.'
    for key,value in dict(DATA=json.dumps(entries,separators=(',',':')),DECL=decl,READ=read,CONTROL=control,PALETTE=palette,
            STATISTICS=statistics(ba,measure),TITLE=title,UNIT=unit,VIEW=view,BADGE=count.capitalize(),STYLE=style).items():
        src=src.replace(key,value)
    def sub(s):return s.replace('MAX',str(limit*2)).replace('LIMIT',str(limit))
    require(src.count(original)==1,original)
    return sub(spec),sub(src),sub(src.replace(original,fault)),action


def oracle(act,values,names,L):
    i=list(range(len(values)))
    if act=='toggle':return [j for j,v in enumerate(values) if v>L]
    if act=='more':return i[:4]
    if act=='search':return [1]
    if act=='next':return [2,3]
    if act=='sort':return sorted(i,key=lambda j:-values[j])
    if act=='hold':return i[1:]
    if act=='range':return [j for j in i if values[j]>=L]
    if act=='rotate':return i[1:]+[0]
    if act=='low':return sorted(i,key=lambda j:values[j])[:3]
    return [2]

def panel(r,style,context):
    rid=r['id']
    family=re.search(r'vlm_(?:build|audit)_(.*)_\d+$',rid)[1]
    theme='dark' if '_dark_' in r['images'][-1] else 'light'
    title,unit,labels,L=DOMAINS[family]
    names=labels.split(',')
    values=[L-2,L+2,1,L*2,L,0]
    entries=[dict(name=k,count=n) for k,n in zip(names,values)]
    spec,src,failure,act=interface(title,unit,theme,entries,L,style)
    indexes=oracle(act,values,names,L)
    vals=[values[j] for j in indexes]
    summary=[sum(vals),max(vals),sum(v>L for v in vals),int(sum(vals)/len(vals)+.5),max(vals)-min(vals),sum(max(0,v-L) for v in vals),sum(v>0 for v in vals),sum(sorted(vals)[-2:])][style[2]]
    expected=[names[j] for j in indexes]
    meta=dict(title=title,study=[title,VIEWS[style[1]][0],act],control=act,expected=expected,summary=summary,limit=L,search=names[1])
    path='src/lib/'+''.join(title.split())+'.svelte'
    filename=path.split('/')[-1]
    task=('Take the final two screenshots as desktop and mobile design references. '+spec+
          ' Use keyed entries, keyboard-accessible controls, visible focus and an entrance animation only with no motion preference. '
          f'Create {path} with a single write_file call and stop. Use this ordered fixture '+json.dumps(entries,ensure_ascii=False))
    # Use genuine project files as read-only context for the largest multimodal case.
    system='The requested path is new. Use strict TypeScript, native controls and scoped CSS. The screenshots illustrate design direction, not verification of the new panel.'
    if rid.endswith('workspace_541'):
        system+='\nLegacy collaboration apps for migration review. These are read-only snapshots. Preserve both applications. Use their visual hierarchy as context while writing only the new component.'
        for x in context:
            if 'build_collab_workspace' not in x['id'] or not x['id'].endswith(('_541','_525')):continue
            for msg in x['messages']:
                for tool in msg.get('tool_calls',[]):
                    args=tool['function']['arguments']
                    if 'content' in args and args.get('path','').startswith('src/'):
                        system+='\n--- '+x['id'].split('_')[-1]+'/'+args['path']+' ---\n'+args['content']
    u=dict(role='user',content=[*[dict(type='image',image=f) for f in r['images']],dict(type='text',text=task)])
    row=dict(id=rid,pillar='interface_build',mode='instruct',tools=[t for t in r['tools'] if t['function']['name']=='write_file'],
             images=r['images'],messages=[dict(role='system',content=system),u,call('panel','write_file',path=path,content=src)])
    return row,(src,failure,meta)

def prepare(rows):
    # Select unique control-view, view-measure and control-measure pairs.
    # A shuffled Latin rectangle gives independent variation on all three axes.
    from v4_arch import peers
    from v4_variety import text_only
    from v4_similarity import near
    from collections import Counter
    rng=random.Random(5007)
    for _ in range(250):
        controls=rng.sample(range(10),10)
        views=rng.sample(range(8),8)
        stats=rng.sample(range(8),8)
        offsets=rng.sample(range(10),8)
        slots=[[controls[(offsets[i]+j)%10],views[i],stats[j]] for i in range(8) for j in range(8)]
        rng.shuffle(slots)
        slots=slots[:len(rows)]
        if any(max(n.values())>9 or min(n.values())<3 or len(n)!=size
               for n,size in zip(map(Counter,zip(*slots)),(10,8,8))):continue
        book={r['id']:style for r,style in zip(rows,slots,strict=True)}
        out,_=generate(rows,book)
        if not any(peers(out.values()).values()) and not list(near([text_only(r) for r in out.values()])):
            return book
    raise ValueError('insufficient panel coverage')

def generate(rows,book):
    out={}
    items=[]
    for r in rows:
        rid=r['id']
        if rid not in book:continue
        out[rid],item=panel(r,book[rid],rows)
        items.append(item)
    return out,items

def exercise(items,folder):
    folder.mkdir(exist_ok=False)
    bundle(items,folder,isolate=True)
    subprocess.run(['node',WEB/'panels.cjs',folder.resolve()],check=True)
    return load(folder/'panels.json')

