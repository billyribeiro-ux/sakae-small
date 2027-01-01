"""Mechanical and product illustration studies, each with a physical transformation."""
solids=[
('tram','Table railway','Send cart','End stop','Model a red mine cart on sleepers with steel tracks, four charcoal wheels and a heap of ore. Roll it to the opposite side.',"""
for(let i=-4;i<=4;i++) box(.25,.2,2.4,0x884c32,i,-1.18,0)
for(const z of [-.76,.76])box(9,.18,.16,0x546175,0,-.99,z)
const tram=new T.Group()
scene.add(tram)
box(2.5,1.12,1.72,0xd23b18,0,-.02,0,tram)
box(2.65,.15,1.85,0x92291e,0,.54,0,tram)
for(const x of [-.8,.8])for(const z of [-.76,.76]){
  const w=part(new T.CylinderGeometry(.34,.34,.24,24),0x182d3b,x,-.57,z,tram)
  w.rotation.x=Math.PI/2
}
for(let i=0;i<5;i++)part(new T.DodecahedronGeometry(.47),0x4f5765,.43*i-.86,.54,.25*Math.sin(i*4),tram)""",
"tram.position.x=-2.8+5.6*p"),
('hinge','Signal board','Flip panel','Green side','Build a double-sided railway semaphore on a slate post. Turn the red panel around its vertical axis to show its green back.',"""
block([4,.4,2],0x233549,[0,-2,0])
block([.36,2.5,.36],0x384350,[0,-.7,0])
const hinge=new T.Group()
scene.add(hinge)
hinge.position.y=.68
block([4.6,2.2,.21],0xfcf0cd,[0,0,0],hinge)
block([4.3,1.9,.12],0xbd332c,[0,0,.16],hinge)
block([3,.48,.12],0xfff4df,[0,0,.26],hinge)
block([4.3,1.9,.12],0x007748,[0,0,-.16],hinge)
block([.42,1.53,.13],0xfff8da,[0,0,-.26],hinge)""",
"hinge.rotation.y=Math.PI*p"),
('stack','Stacking rings','Lift rings','Separated','Arrange three lacquered rings on a vertical wooden spindle. Spread them into an exploded product diagram.',"""
disk(2.8,.5,0x964725,0,-2,0)
disk(.22,4.8,0xd6a46b,0,.24,0)
const stack=[0x244887,0x008366,0xe5502b].map((c,i)=>{
  const hoop=mesh(new T.TorusGeometry(1.75-.37*i,.29,24,64),c,0,0,0)
  hoop.rotation.x=Math.PI/2
  return hoop
})""",
"stack.forEach((ring,i)=>ring.position.y=-1.4+i*(.6+.86*p)+.14*p)"),
('lid','Treasure chest','Open chest','Gold revealed','Make a blue treasure box with a brass clasp, inset coins and a lid that pivots around its rear edge.',"""
box(4.1,.26,2.5,0x162a51,0,-1.5,0)
for(const z of [-1.2,1.2])box(4,1.35,.16,0x15428a,0,-.8,z)
for(const x of [-1.94,1.94])box(.15,1.35,2.3,0x193878,x,-.8,0)
for(let i=-2;i<=2;i++)part(new T.CylinderGeometry(.44,.25,1.2,20),0xf9ad22,i*.68,-.78,.26*Math.sin(i))
const lid=new T.Group()
scene.add(lid)
lid.position.set(0,-.125,-1.25)
box(4.2,.28,2.6,0x155bbb,0,.14,1.25,lid)
box(.64,.57,.18,0xffbd32,0,-.09,2.59,lid)""",
"lid.rotation.x=-1.3*p"),
('lever','Bench switch','Throw switch','Circuit on','Put a chrome lever with a vermilion knob on a dark housing around a visible pivot. Tilt it from left to right.',"""
block([5,1.1,2.9],0x243240,[0,-1.46,0])
block([4,.08,.6],0x0a1018,[0,-.86,0])
const lever=new T.Group()
lever.position.y=-.85
scene.add(lever)
add(new T.SphereGeometry(.38),0xa0abb4,[0,-.85,0])
add(new T.CylinderGeometry(.11,.11,2.8),0xadb3b9,[0,1.3,0],lever)
add(new T.SphereGeometry(.6,32,24),0xf23819,[0,2.72,0],lever)""",
"lever.rotation.z=.73-1.46*p"),
('lift','Moon rover','Raise antenna','Link established','Build a six-wheel rover with a copper antenna that rises from its body.',"""
mesh(new T.BoxGeometry(4.6,1.2,2.2),0xe09738,0,-.68,0)
for(const x of [-1.58,0,1.58])for(const z of [-1.15,1.15]){
  disk(.68,.44,0x273340,x,-1.22,z).rotation.x=Math.PI/2
}
mesh(new T.BoxGeometry(1.3,.44,1.7),0x264773,-1.38,.12,0)
const lift=new T.Group()
lift.position.x=1.25
scene.add(lift)
disk(.08,1.64,0x993c15,0,-.82,0,lift)
mesh(new T.SphereGeometry(.31),0xec4a25,0,0,0,lift)""",
"lift.position.y=.34+1.45*p"),
('spool','Thread guide','Wind thread','Guide moved','Model a horizontal spool of red thread on a brass axle. Traverse a blue guide collar from left to right.',"""
const shaft=part(new T.CylinderGeometry(.16,.16,8),0xba833a,0,0,0)
shaft.rotation.z=Math.PI/2
for(const x of [-2.8,2.8])part(new T.CylinderGeometry(1.8,1.8,.25,48),0x9d4f21,x,0,0).rotation.z=Math.PI/2
for(let i=-12;i<=12;i++)part(new T.CylinderGeometry(1.16,1.16,.19,36),0xbe332b,i*.205,0,0).rotation.z=Math.PI/2
const spool=part(new T.TorusGeometry(1.36,.22,24,48),0x0d4375,0,0,0)
spool.rotation.y=Math.PI/2""",
"spool.position.x=-2.3+4.6*p"),
('gate','Twin shutters','Part shutters','Window open','Create a window with twin teal shutters on rails that slide apart to reveal a golden sphere on a shelf.',"""
block([8,.23,2],0x483627,[0,-1.71,0])
block([8,.16,.33],0x483627,[0,1.86,1.12])
add(new T.SphereGeometry(1.17,40,30),0xffad09,[0,-.41,-.36])
const gate=[-1,1].map(s=>{
  const side=new T.Group()
  scene.add(side)
  block([2,3.32,.16],0x087e70,[0,0,1.11],side)
  for(let j=-2;j<=2;j++)block([1.64,.18,.18],0x20a391,[0,j*.49,1.26],side)
  return side
})""",
"gate.forEach((side,i)=>side.position.x=(2*i-1)*(1+1.94*p))"),
('tower','Kiln wheel','Stack cup','Cup stacked','Set a smaller coral pot above a blue one on a wood turntable and lower it to rest on the rim.',"""
disk(2.5,.45,0xbd853e,0,-1.8,0)
mesh(new T.CylinderGeometry(1.54,1,1.6,36),0x214c83,0,-.78,0)
disk(1.28,.09,0x122443,0,.03,0)
const tower=mesh(new T.CylinderGeometry(1.18,.74,1.26,40),0xe34829,0,2,0)""",
"tower.position.y=2.15-1.44*p"),
('boom','Yard crane','Slew crane','Load moved','Rotate a yellow crane boom around a vertical tower while a suspended block follows it.',"""
box(3,.28,3,0x333c42,0,-2,0)
box(.51,3.7,.51,0xf29617,0,-.14,0)
const boom=new T.Group()
scene.add(boom)
box(5.3,.42,.44,0xffbc1a,.9,1.83,0,boom)
box(1,.75,1,0x2d4658,-1.24,1.54,0,boom)
box(.08,2.1,.08,0x24242d,3.1,.8,0,boom)
box(1.08,1,1,0xda4220,3.1,-.62,0,boom)""",
"boom.rotation.y=2.53*p"),
('liftbar','Weight room','Press bar','Rep finished','Move an Olympic barbell with matching pairs of black plates vertically above a red mat.',"""
block([8,.21,3],0xad253b,[0,-2,0])
const liftbar=new T.Group()
scene.add(liftbar)
add(new T.CylinderGeometry(.11,.11,8),0xabaeb1,[0,0,0],liftbar).rotation.z=Math.PI/2
for(const x of [-3.2,-2.7,2.7,3.2])add(new T.CylinderGeometry(.99,.99,.39,48),0x20212a,[x,0,0],liftbar).rotation.z=Math.PI/2""",
"liftbar.position.y=-.86+2.36*p"),
('stone','Orbit lesson','Half orbit','Far side','Animate a little green satellite along a half circle around a large ochre planet.',"""
mesh(new T.SphereGeometry(1.34,48,32),0xd59138,0,0,0)
const path=mesh(new T.TorusGeometry(3.2,.035,12,72),0x413456,0,0,0)
path.rotation.x=Math.PI/2
const stone=mesh(new T.IcosahedronGeometry(.57),0x017557,0,0,0)""",
"stone.position.set(3.2*Math.cos(p*Math.PI),0,3.2*Math.sin(p*Math.PI))"),
('book','Book display','Turn cover','Page shown','Open the scarlet front cover of a book on a dark slab. Rotate about the spine.',"""
box(8,.34,5,0x243746,0,-.99,0)
box(3.3,.52,4,0xffe1ab,1.65,-.54,0)
const book=new T.Group()
scene.add(book)
book.position.y=-.21
box(3.35,.14,4.1,0xb62231,1.675,0,0,book)
box(2,.05,1.1,0xf5be4e,1.67,.08,-.65,book)""",
"book.rotation.z=Math.PI*p"),
('rack','Ink samples','Show colors','Palette expanded','Fan five thin rectangular paint chips around a common brass pin.',"""
const rack=[0x17344a,0x228172,0xedd398,0xe87643,0xb22938].map(c=>{
  const pivot=new T.Group()
  scene.add(pivot)
  block([1.4,.12,4.2],c,[0,0,-1.68],pivot)
  return pivot
})
add(new T.CylinderGeometry(.25,.25,1,32),0xd49d31,[0,0,1.6])""",
"rack.forEach((part,i)=>{part.position.set(0,.13*i-.26,1.6);part.rotation.y=(i-2)*.68*p})"),
('peg','Peg puzzle','Move disc','Peg changed','Move a ring between two wooden pins, lifting it over their tops before lowering.',"""
mesh(new T.BoxGeometry(7,.36,3),0x8e4d2b,0,-1.54,0)
for(const x of [-2,2])disk(.18,2.15,0xf2b645,x,-.32,0)
const peg=mesh(new T.TorusGeometry(.84,.26,24,48),0x1f597c,0,0,0)
peg.rotation.x=Math.PI/2""",
"peg.position.set(4*p-2,-1.08+2.75*Math.min(1,4*p,4-4*p),0)"),
('shuttle','Sorting line','Transfer parcel','Parcel received','Move a taped parcel down a blue conveyor with a row of steel rollers.',"""
for(const z of [-1.29,1.29])box(8.6,.47,.24,0x193874,0,-.93,z)
for(let i=-6;i<=6;i++)part(new T.CylinderGeometry(.31,.31,2.6,24),0xb7bec5,.65*i,-.86,0).rotation.x=Math.PI/2
const shuttle=new T.Group()
scene.add(shuttle)
box(1.96,1.92,1.9,0xc78542,0,.41,0,shuttle)
box(.39,1.95,1.93,0xf3d17d,0,.41,0,shuttle)""",
"shuttle.position.x=2.84-5.68*p")
]
