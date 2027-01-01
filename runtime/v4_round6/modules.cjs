// Parse inline modules only. No JS from the document runs in this process.
'use strict';
const acorn = require('../../toolchains/v4/web/node_modules/.pnpm/acorn@8.19.2/node_modules/acorn');
const options = {ecmaVersion:'latest', sourceType:'module'};
const cdn = /^https:\/\/(?:cdn\.jsdelivr\.net\/npm|unpkg\.com)\/(gsap|three)@\d+\.\d+\.\d+\/(.+)$/;
const paths = {three:['build/three.module.js','build/three.module.min.js','+esm'], gsap:['index.js','+esm']};
function moduleName(url) {
  if (url === 'three' || url === 'gsap') return url;
  const hit = cdn.exec(url);
  return hit && paths[hit[1]].includes(hit[2]) ? hit[1] : null;
}
function localize({source,imports}) {
  for (const [key,url] of Object.entries(imports)) {
    if (typeof url !== 'string' || !url.startsWith('https://')) return null;
    // Ignore an unused prefix only. Any actual add-on import aborts the conversion.
    if (key === 'three/addons/' && /^https:\/\/(?:cdn\.jsdelivr\.net\/npm|unpkg\.com)\/three@\d+\.\d+\.\d+\/examples\/jsm\/$/.test(url)) continue;
    if (key !== moduleName(url)) return null;
  }
  const tree = acorn.parse(source,options);
  const stack = [tree];
  while (stack.length) {
    const value = stack.pop();
    if (!value || typeof value !== 'object') continue;
    if (value.type === 'ImportExpression' || value.type?.startsWith('Export') ||
        (value.type === 'Identifier' && value.name === 'globalThis')) return null;
    for (const v of Object.values(value)) if (v && typeof v==='object') stack.push(v);
  }
  const edits=[];
  let used=false;
  for(const node of tree.body) {
    if(node.type!=='ImportDeclaration') continue;
    const lib=moduleName(node.source.value);
    if(!lib || !node.specifiers.length || node.attributes?.length) return null;
    used=true;
    if(lib==='three') {
      if(node.source.value!=='three') edits.push([node.source.start,node.source.end,"'three'"]);
      continue;
    }
    if(node.specifiers.length!==1) return null;
    const [s]=node.specifiers;
    if(!(s.type==='ImportDefaultSpecifier'||(s.type==='ImportSpecifier'&&s.imported.name==='gsap')))return null;
    if(!/^[a-zA-Z_$][\w$]*$/.test(s.local.name))return null;
    edits.push([node.start,node.end,'const '+s.local.name+' = globalThis.gsap;']);
  }
  if(!used) return null;
  for(const [start,end,text] of edits.reverse())source=source.slice(0,start)+text+source.slice(end);
  acorn.parse(source,options);
  return source;
}
try { process.stdout.write(JSON.stringify(localize(JSON.parse(require('node:fs').readFileSync(0,'utf8'))))); }
catch(err) { if (!(err instanceof SyntaxError || err instanceof RangeError)) throw err; process.stdout.write('null'); }
