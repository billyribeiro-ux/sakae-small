// A deliberately narrow review suggestion. Preserve the scoped GSAP reveal and its teardown.
const {parse}=require('svelte/compiler')
const source=require('node:fs').readFileSync(0,'utf8')
const print=(value)=>process.stdout.write(JSON.stringify(value))
function member(n,obj,key) {
  return n?.type==='MemberExpression'&&!n.computed&&n.object.name===obj&&n.property.name===key
}
function suggest(){
  if(/prefers-reduced-motion|prefersReducedMotion|\bmatchMedia\s*\(|motionScope|motionMedia|svelte-ignore/.test(source))return null
  const body=parse(source,{modern:true}).instance?.content?.body
  if(!body?.some(n=>n.type==='ImportDeclaration'&&n.source.value==='gsap'&&n.specifiers.some(s=>s.local.name==='gsap')))return null
  const effects=body.filter(n=>n.expression?.callee?.name==='$effect')
  if(effects.length!==1)return null
  const block=effects[0].expression.arguments[0]?.body?.body
  if(!block||block.length<3||block.length>4)return null
  const guard=block[0],declaration=block.at(-2),cleanup=block.at(-1)
  if(guard.type!=='IfStatement'||guard.test.operator!=='!'||guard.test.argument.type!=='Identifier'||
      guard.consequent.type!=='ReturnStatement'||guard.alternate)return null
  const scope=guard.test.argument.name
  if(block.length===4&&!member(block[1].expression?.callee,'gsap','registerPlugin'))return null
  if(declaration.type!=='VariableDeclaration'||declaration.kind!=='const'||declaration.declarations.length!==1)return null
  const ctx=declaration.declarations[0]
  if(ctx.id.type!=='Identifier'||!member(ctx.init?.callee,'gsap','context')||ctx.init.arguments[1]?.name!==scope)return null
  const fn=ctx.init.arguments[0],inner=fn?.body?.body
  if(fn.type!=='ArrowFunctionExpression'||fn.async||inner?.length!==1||
      !member(inner[0].expression?.callee,'gsap','from'))return null
  if(cleanup.type!=='ReturnStatement'||cleanup.argument?.type!=='ArrowFunctionExpression'||
     !member(cleanup.argument.body?.callee,ctx.id.name,'revert'))return null
  const indent=source.slice(source.lastIndexOf('\n',declaration.start)+1,declaration.start)
  if(indent.trim())return null
  const original=source.slice(declaration.start,cleanup.end)
  const replacement=[
    'const motionScope = '+scope+';',
    'const motionMedia = gsap.matchMedia(motionScope);',
    "motionMedia.add('(prefers-reduced-motion: no-preference)', () => {",
    '  const '+scope+' = motionScope;',
    '  '+original.replaceAll('\n','\n  '),
    '});',
    'return () => { motionMedia.revert(); };'
  ].join('\n'+indent)
  return source.slice(0,declaration.start)+replacement+source.slice(cleanup.end)
}
try{print(suggest())}catch(e){if(!e.code)throw e;print(null)}
