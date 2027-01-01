"""Post-review flags for a single connected subject. Never redefine an earlier verdict."""
import itertools,math
from skill8 import parse

def bounds(shape,mesh):
    kind,*a=shape
    if mesh:
        rx,ry,rz=map(math.radians,a.pop() if isinstance(a[-1],list) else (0,0,0))
        x,y,z,*size=a[:-1]
        if kind=='box':w,h,d=(u/2 for u in size)
        elif kind=='sphere':w=h=d=size[0]
        else:w=d=size[0];h=size[1]/2
        points=[]
        # Three.js intrinsic XYZ Euler rotation. Enclose curved solids in their local boxes.
        def pair(x,y,t):
            return x*math.cos(t)-y*math.sin(t),x*math.sin(t)+y*math.cos(t)
        for i,j,k in itertools.product((-w,w),(-h,h),(-d,d)):
            i,j=pair(i,j,rz)
            k,i=pair(k,i,ry)
            j,k=pair(j,k,rx)
            points.append((i+x,j+y,k+z))
    elif kind=='line':
        x,y,u,v,w,_=a
        return [(min(p,q)-w/2,max(p,q)+w/2) for p,q in ((x,u),(y,v))]
    elif kind=='triangle':points=[a[:2],a[2:4],a[4:6]]
    elif kind=='rect':points=[a[:2],[a[0]+a[2],a[1]+a[3]]]
    else:
        x,y,u=a[:3]
        v=a[3] if kind=='ellipse' else u
        points=[(x-u,y-v),(x+u,y+v)]
    return [(min(v),max(v)) for v in zip(*points,strict=True)]

def flags(spec):
    mesh=len(spec['start'])==3
    shapes=spec['moving']
    boxes=[bounds(a,mesh) for a in shapes]
    def touch(a,b):
        return all(max(u,x)<=min(v,y)+1e-6 for (u,v),(x,y) in zip(a,b,strict=True))
    rest=set(range(len(boxes)))
    parts=0
    while rest:
        parts+=1
        stack=[rest.pop()]
        while stack:
            i=stack.pop()
            more={j for j in rest if touch(boxes[i],boxes[j])}
            rest-=more
            stack.extend(more)
    notes=[]
    if parts>1:notes.append(f'Moving parts split into {parts} disconnected groups.')
    lines=set()
    for k,x,y,u,*v in shapes:
        if k!='line':continue
        key=tuple(sorted(((x,y),(u,v[0]))))+(v[1],)
        if key in lines:notes.append('A line retraces an existing stroke.')
        lines.add(key)
    return list(dict.fromkeys(notes))

def inspect_answer(text,track):
    try:spec=parse(text,track)
    except (ValueError,TypeError,RecursionError,OverflowError):return []
    return flags(spec)
