"""Independent, executable software examples and exact regressions. Never read an evaluation answer."""
from pathlib import Path
from dataclasses import dataclass
import hashlib,json,sys
from v4_quality import ROOT
HERE=ROOT/'pipeline/v4_workshop'
@dataclass(frozen=True)
class Unit:
    name:str
    path:str
    brief:str
    tests:tuple
    @property
    def source(self):
        f=ROOT/'runtime/references/Orbit.svelte' if self.name=='Orbit' else HERE/self.path
        return f.read_text().strip()
    def mutated(self,n):
        identifier,good,bad,issue,check=self.tests[n]
        if self.source.count(good)!=1 or self.source.replace(good,bad).count(bad)!=1:
            raise ValueError(f'Nonunique edit {self.name}/{identifier}')
        return self.source.replace(good,bad)

def ui(name,brief,*tests):
    return Unit(name,'ui/'+name+'.svelte',brief,tests)
FRONT=[
 ui('Reef','Design a nocturnal interactive coral exhibit. Arrange 432 instanced polyps in a sunflower spiral, use directional and hemisphere lighting, and frame the colony on narrow screens. Include a 45° rotation control, pause, a static illustration when motion is reduced or GL unavailable, and release all instance, material, geometry and renderer resources.',
 ('instance_count','InstancedMesh(shape,surface,432)','InstancedMesh(shape,surface,431)','The last polyp is absent from the instanced draw.','Inspect the WebGL instance count on the first populated draw and require 432.'),
 ('instance_release','reef.dispose()','scene.remove(reef)','Removing the mesh leaves its instance buffers allocated.','Unmount the viewer and require exactly one InstancedMesh disposal.')),
 ui('Mineral','Build a warm museum material viewer with an interwoven torus knot. Use the Three.js WebGPU renderer with the WebGL backend, TSL grooves, an edge highlight and a uniform that switches between rust and cobalt. Handle asynchronous initialization, resize and teardown.',
 ('glaze','hue.value=cool?1:0','hue.value=cool?0:1','The displayed cobalt state leaves the rust uniform in place.','Compare the actual canvas before and after the first Cobalt glaze click.'),
 ('knot_release','form.dispose()','form.computeBoundingBox()','The generated knot buffer survives route teardown.','Track TorusKnotGeometry disposal through unmount.')),
 ui('Orbit','Illustrate an orbital science article. Render a copper torus and a pearl with a signed-distance field, local still art and user-controlled playback. Handle shader build errors, context recovery, reduced motion at runtime and resource cleanup.',
 ('clock_pause','if (!paused) frame = requestAnimationFrame(draw)','if (live) frame = requestAnimationFrame(draw)','Pause keeps scheduling expensive GPU draws.','After pausing, let the pending frame settle and verify that the draw count stops changing.'),
 ('poster','if (!node || media.matches) return','if (!node || media.media.length === 0) return','Reduced-motion readers start the animated renderer.','Mount with reduced motion and require a loaded visible poster and no draws.')),
 ui('Passage','Create an editorial print selector using a roving tab stop and keyboard arrows, Home and End. Use native view transitions with a custom reveal, newest-intent wins, focus continuity, and a fallback that works without that API or with reduced motion.',
 ('last_tab','End:total-1','End:total-2','End selects the penultimate print.','Activate End from the first tab and verify Nocturne receives focus and selection.'),
 ('previous','ArrowLeft:(at+total-1)%total','ArrowLeft:(at+total+1)%total','Moving left advances instead of wrapping backwards.','Start at Harbour, press ArrowLeft and require Nocturne.')),
 ui('Contact','Make a print proof contact sheet switch between a responsive mosaic and a single column. Use GSAP Flip, cancel superseded layout work, preserve focus, respect reduced motion and finish active timelines when leaving.',
 ('capture','const before=matchMedia','const before=true || matchMedia','The animation branch never captures geometry.','Toggle the arrangement with motion enabled and observe exactly one Flip.from call.'),
 ('layout','columns=!columns','columns=Boolean(columns)','The grid toggle does not change the layout.','After toggling, check the grid has a single computed track.')),
 ui('Ribbon','Art-direct a full-page horizontal paper-flight narrative. Translate four illustrations over vertical scrolling with ScrollTrigger, Lenis and one clock. Make the final panel reachable even after resize. Reduced motion requires an ordinary linear reading order. Release all subscriptions.',
 ('milliseconds','scroller.raf(seconds*1000)','scroller.raf(seconds*100)','The smooth scroller receives deciseconds instead of milliseconds.','Compare at least three Lenis timestamps with GSAP seconds multiplied by 1000.'),
 ('destination','track.scrollWidth-story.clientWidth','track.scrollWidth-story.clientWidth*2','The end of the pinned story stops one panel early.','Scroll to the document end and require the last panel to align with the viewport.')),
 ui('Beacon','Compose a typography-first radio programme index. Animate the heading and chapter numbers with a scoped GSAP intro. A replay button should restart the sequence and increment its counter. Keep the list visible if motion is disabled.',
 ('replay','intro.restart();run++','intro.restart();run+=2','The replay count advances twice per activation.','Click Replay once and assert the counter equals one.'),
 ('preference',"(prefers-reduced-motion: no-preference)","(prefers-reduced-motion: reduce)",'Decoration runs only for people who asked for less motion.','Measure the first heading opacity under reduced motion and require full visibility.'))
]


def api(name,contract,*tests):
    return Unit(name,'server/'+name+'.ts',contract,tests)
BACK=[
 api('Publish','POST a publication with an editor-only, owner-scoped compare-and-swap from draft. Require a quoted revision and write an outbox record in the same transaction. Return an updated ETag.',
 ('rollback','await tx.update(jobs)','await db.update(jobs)','The publication bypasses the transaction boundary.','Force a failed event write and require an unchanged job.'),
 ('etag',"""etag:'"'+saved.revision""","""etag:'"'+revision""",'The response validator identifies the prior revision.','Publish revision three and check that the ETag is the quoted revision four.')),
 api('Title','Implement the rename form action with single-value form fields, Unicode NFC normalization, a limit of 64 code points and typed validation failures. An editor can update only an owned draft with a matching revision.',
 ('duplicate','titles.length!==1','titles.length<1','Repeated title fields are silently reduced to the first value.','Submit two title fields with the current revision and require status 400.'),
 ('normalization',"value.normalize('NFC').trim()","value.normalize('NFD').trim()",'The persisted title is decomposed despite the canonical storage contract.','Submit a decomposed accented vowel and verify the returned title uses NFC.')),
 api('Digest','Build GET for a private feed of published jobs in the authenticated tenant. Return id and title only. Use an exclusive after cursor, one-row lookahead and bounded canonical decimal parameters.',
 ('isolation','gt(jobs.id,after)','gt(jobs.id,after-1)','An inclusive page boundary repeats the previous item.','Page past the fourth record and require the fifth alone.'),
 ('caching',"'private, no-store'","'private, max-age=3600'",'Clients may reuse a private list after the active tenant changes.','Check Cache-Control on a successful page is private, no-store.')),
 api('Reserve','Write an editor PATCH route to reserve whole draft credits with a single guarded update. Reject bad JSON and insufficient balances. Emit one event per successful decrement with atomic rollback.',
 ('quantity','!Number.isInteger(amount)','!Number.isSafeInteger(Math.trunc(amount))','Fractional credits can reach an integer write.','Submit 1.5 credits and expect 422 without a write.'),
 ('race','gte(jobs.credits,amount)','gte(jobs.credits,1)','Concurrent approvals may overdraw the same balance.','Race two reservations of four against six and require one success and one conflict.')),
 api('Discard','Delete exactly one owned draft using a strong If-Match condition. Distinguish missing and malformed validators from unavailable resources. No content on success. Respect the authenticated tenant.',
 ('tenant','eq(jobs.tenant,principal.tenant),','eq(jobs.tenant,jobs.tenant),','An equal numeric ID in another tenant is deleted along with the draft.','Seed the same owner and ID in two tenants and require the other tenant to remain unchanged.'),
 ('strong','if(!/^"[1-9]','if(!/^(?:W\\/)?"[1-9]','A weak tag reaches the database rather than failing validation.','Send a weak revision validator and require status 400.'))
]


def rust(name,brief,*rows):
    return Unit(name,'systems/'+name+'.rs',brief,tuple((k,a,b,msg,'Run the Rust regression '+k+' in the supplied module.') for k,a,b,msg in rows))
SYSTEMS=[
 rust('batches','Pack ordered shaped text clusters into contiguous index ranges under a glyph budget without splitting a cluster. Support empty input, reject impossible sizes and prevent arithmetic overflow.',
 ('boundary','if count > capacity - used','if count >= capacity - used','An exact fit flushes the current batch too soon.'),
 ('empty','start < counts.len()','start <= counts.len()','An empty input produces a phantom draw range.')),
 rust('ring','Keep only the newest finite pointer samples up to a fixed capacity. Enforce strictly increasing timestamps and prevent rejected samples from evicting history.',
 ('chronology','time <= p.0','time < p.0','Equal timestamps evict valid points.'),
 ('retain_newest','self.samples.pop_front()','self.samples.pop_back()','The newest retained sample is evicted first.')),
 rust('surface','Calculate a checked RGBA8 upload pitch and allocation size with 256-byte row alignment. Reject zero dimensions and over-budget copies.',
 ('alignment','checked_add(255)','checked_add(251)','A one-pixel overrun rounds down to the previous scan line.'),
 ('bounds','width == 0 || height == 0','width == 0 && height == 0','Zero-height textures are accepted.')),
 rust('resume','Build a frame publication gate with monotonically increasing tickets and explicit cancellation. Only one completion of the newest request may change the displayed payload.',
 ('reverse_completion','if self.pending != Some(ticket)','if self.pending.is_none() || self.pending < Some(ticket)','A stale render overwrites a newer request.'),
 ('cancellation','pub fn cancel(&mut self) { self.pending = None; }','pub fn cancel(&mut self) { self.presented = None; }','Cancellation forgets the displayed result and leaves work pending.')),
 rust('queue','Coalesce queued counts by tenant and job with checked arithmetic. Refuse nonpositive work, prevent partial updates and support single consumption.',
 ('once','self.0.remove(&(tenant.to_owned(),job))','self.0.get(&(tenant.to_owned(),job)).copied()','A second settlement duplicates a charge.'),
 ('no_partial_mutation','current.checked_add(delta)','Some(current.saturating_add(delta))','Saturation acknowledges work which was never queued.')),
 rust('spring','Advance a critically damped animation spring with exact continuous-time evolution. Preserve initial velocity, reject invalid time or frequency, and test time subdivision.',
 ('independent_of_refresh_rate','velocity-omega*a*dt','velocity-omega*offset*dt','The velocity update breaks time subdivision.'),
 ('invalid_time','omega <= 0.','omega < 0.','An invalid natural frequency produces a plausible but frozen animation.'))
]
