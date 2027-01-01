from lessons import *
SPEC='Use the project example for its programming pattern, but design the new subject. Deliver a concise complete page, including JS, within 2100 tokens. Use the exact button and heading text. Use one paused GSAP tween of a numeric playhead from 0 to 1, a single update function and a live output. No external URLs or imports except three. Avoid repetitive code. Use loops for similar shapes.'
def panel():
    out=[]
    for key,track,title,action,end,design in read(HERE/'briefs.json'):
        extra=('Use Three.js with a perspective camera, bare three import, at least three distinct meshes, and render on demand only.' if track=='3d' else 'Draw the artwork in one responsive inline SVG.')
        prompt=f'{design} {extra} Set h1 to {title}. The native button {action} must move the subject over 680 ms via preloaded window.gsap. Display {end} only on arrival and hide it otherwise. Another press reverses smoothly even partway through. Reduced motion must jump immediately. Fit 360 pixels. Return one offline html code fence.'
        out.append(dict(id=key,track=track,prompt=prompt,oracle=dict(title=title,button=action,output=end,atEnd=True,exact=True)))
    need(len(out)==len({t['id'] for t in out})==8,'fresh coverage')
    return out
def messages(task):
    ref='studio8_'+('tram' if task['track']=='3d' else 'balloon')
    sample=next(x for x in delta()[0] if x['id']==ref)
    return [dict(role='system',content=SPEC),*sample['messages'],dict(role='user',content=task['prompt'])]

