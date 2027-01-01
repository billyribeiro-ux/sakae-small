// No identifiers, labels, operators or constants are included in a statement profile.
const {parse}=require('svelte/compiler')
const input=JSON.parse(require('node:fs').readFileSync(0,'utf8'))

function statements(node) {
  if (!node) return null
  switch(node.type) {
    case 'Program': case 'BlockStatement': return node.body.map(statements)
    case 'ExportNamedDeclaration': return statements(node.declaration)
    case 'VariableDeclaration': return ['declare',...node.declarations.map(d=>d.init?.type==='ArrowFunctionExpression'?['lambda',statements(d.init.body)]:d.id.type)]
    case 'FunctionDeclaration': return [node.generator?'generate':'function',statements(node.body)]
    case 'IfStatement': return ['branch',statements(node.consequent),statements(node.alternate)]
    case 'ForStatement': case 'ForOfStatement': case 'WhileStatement': return [node.type,statements(node.body)]
    default: return node.type.endsWith('Statement')?node.type:'expression'
  }
}
function template(node) {
  if (!node) return null
  if (node.nodes) return node.nodes.filter(n=>!['Text','Comment','ExpressionTag'].includes(n.type)).map(template)
  return [node.name??node.type,...['fragment','body','consequent','alternate','fallback'].filter(k=>node[k]).map(k=>template(node[k]))]
}
function profile(items) {
  const groups=new Map()
  for (const x of items) {
    const key=JSON.stringify(x)
    groups.set(key,1+(groups.get(key)??0))
  }
  const sizes=Array.from(groups.values()).sort((a,b)=>b-a)
  return {tasks:items.length,profiles:sizes.length,sizes,sharedPairs:sizes.reduce((n,x)=>n+x*(x-1)/2,0)}
}
const result={}
for(const [name,source] of Object.entries(input)){
  const component=name.startsWith('scenes')||name==='panels'
  const ast=source.map(s=>parse(component?s:'<script lang="ts">'+s+'</script>',{modern:true}))
  result[name]={statements:profile(ast.map(doc=>statements(doc.instance.content)))}
  if(component){
    result[name].elements=profile(ast.map(doc=>template(doc.fragment)))
    // Property sequence only. Exclude color values, selectors and all measurements.
    const layout=/^(?:display|position|inset|grid.*|flex.*|align.*|justify.*|order|columns|float|place.*)$/
    function properties(node) {
      if(node.type==='Declaration')return layout.test(node.property)?node.property:null
      const nested=(node.block?.children??node.children??[]).map(properties).filter(Boolean)
      return nested.length?[node.type,nested]:null
    }
    result[name].layout=profile(ast.map(doc=>properties(doc.css)))
  }
}
process.stdout.write(JSON.stringify(result))

