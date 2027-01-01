// Parse only. Module text is never run here.
const acorn=require('../../toolchains/v4/web/node_modules/.pnpm/acorn@8.19.2/node_modules/acorn');
const options={ecmaVersion:'latest',sourceType:'module'};
function bind(source) {
  const body=acorn.parse(source,options).body;
  const edits=[];
  for(const decl of body){
    if(decl.type!=='ImportDeclaration')continue;
    if(decl.source.value==='three')continue;
    if(decl.source.value!=='gsap'||decl.specifiers.length!==1||decl.attributes?.length)return null;
    const item=decl.specifiers[0];
    if(!(item.type==='ImportDefaultSpecifier'||(item.type==='ImportSpecifier'&&item.imported.name==='gsap')))return null;
    if(!/^[a-zA-Z_$][\w$]*$/.test(item.local.name))return null;
    edits.push([decl.start,decl.end,'const '+item.local.name+' = globalThis.gsap;']);
  }
  if(edits.length && body.some(n=>n.type==='VariableDeclaration'&&n.declarations.some(d=>d.id.name==='globalThis')))return null;
  for(const [start,end,text] of edits.reverse())source=source.slice(0,start)+text+source.slice(end);
  acorn.parse(source,options);
  return source;
}
try{process.stdout.write(JSON.stringify(bind(require('node:fs').readFileSync(0,'utf8'))))}
catch(error){if(!(error instanceof SyntaxError))throw error;process.stdout.write('null')}
