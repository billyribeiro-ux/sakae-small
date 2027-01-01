"""Distinct requirements for the six live grading tracks."""
from collections import Counter
from v4_quality import normalized,prompt
from v4_studio import studies
from v4_diversity import fence

EXTRA={
'axum_sem':[
'Preserve the permit until the asynchronous write resolves. Test release after an error.',
'Reject an empty ingest body with 400 before acquiring a permit.',
'Cap payload size at 64 KiB using DefaultBodyLimit. Test a body one byte too large.',
'Return 409 on replay of an existing event key. Avoid a check then insert race.',
'Add a Retry-After header on saturation and verify the value in a test.',
'Support per-channel counters and test two parallel updates to one channel.',
'Check permission to publish to the named channel before mutating state.',
'Bound queue wait with a Tokio timeout and distinguish a closed worker from temporary saturation.'],
'jwt12':[
'Enforce a fixed audience and test the wrong audience.',
'Require a matching issuer. Reject a token missing that claim.',
'Use a short configurable lifetime and test an expired credential with zero leeway.',
'Validate a nonempty subject and return a typed error on blank input.',
'Add a not-before claim and a deterministic future-time rejection test.',
'Map decoding errors to a generic 401 response without logging the key.',
'Resolve key IDs through a fixed key registry. Unknown IDs must be rejected.',
'Require a scoped role after verification and test a read-only caller.'],
'argon2_garde':[
'Normalise the email address before validating the account. Keep secret bytes exact.',
'Reject oversized input before scheduling a blocking task.',
'Limit concurrent hashing with an owned semaphore permit.',
'Verify round-trip and wrong-password handling without printing either value.',
'Use a typed registration error that distinguishes validation and worker failure.',
'Validate the display name by character count. Test a multibyte boundary.',
'Keep the password hash out of the public response and its debug representation.',
'Reject malformed stored hash strings through a Result. Exercise that path.'],
'tokio_tsrs':[
'Recover the unsent item from TrySendError::Full.',
'Return a distinct failure for a closed receiver.',
'Test delivery order with a burst of three events.',
'Use a tagged enum for update and delete messages and verify its type declaration.',
'Skip redundant notifications with the same revision and exercise interleaved keys.',
'Implement separate critical and normal queues. A full normal queue must leave critical capacity.',
'Include an optional parent ID. Test a root event with no parent.',
'Drain queued items before a graceful shutdown, proving that no accepted event is lost.'],
'untrack_form':[
'Allow a reversible edit to a display name. Reset to the initial snapshot.',
'Provide a character counter and reject blank submissions.',
'Handle async save failure without losing the draft or allowing duplicate sends.',
'Show an undo action that restores the prior committed value.',
'Allow Escape to discard edits and restore focus to the trigger.',
'Preserve composition input. Never save on an IME confirmation key.',
'Report the number of changed fields in a two-column contact form.',
'Warn on an incoming conflicting revision and offer explicit reload.'],
'a11y_tabs':[
'Create a timeline with Home and End navigation and a visible keyboard focus ring.',
'Support a disabled time period and skip it when using arrow keys.',
'Provide a large-text layout with native wrapping at 320 CSS pixels.',
'Show a buffered and live traffic comparison with a screen-reader summary.',
'Include an SVG elevation profile with accessible values for the selected route.',
'Make the selected view survive an update that reorders the options.',
'Use a roving focus index and distinguish selection from focus until Enter.',
'Show a perspective-projected Three.js mesh beside a flat section view. Dispose of geometries on cleanup.'],
'gsap_cleanup':[
'Use ScrollTrigger to scrub a cross section in both directions with no accumulated rotation.',
'Animate a two-ink editorial title with staggered words. Restore final text when motion is reduced.',
'Use Flip to keep item identity across a responsive grid reorder.',
'Use a timeline with play and reverse buttons. Interrupt the animation without snapping.',
'Reveal a chart by animating stroke dash offset. Keep all data visible without JavaScript.',
'Keep a pinned figure aligned when loaded images change the scroll length.',
'Create a pointer-tilt product card with a keyboard reset and vertical touch scrolling.',
'Animate a Three.js group on scroll. Remove the renderer and release materials on navigation.'],
'migrate_sv4':[
'Keep the count and derived value visible with a compact number formatter.',
'Port a delayed update with proper timer cancellation on unmount.',
'Expose a reset callback and disable reset at the starting count.',
'Add a bounded stepper that disables increment at its upper bound.',
'Announce changes through a polite live region without moving focus.',
'Allow keyboard increment while focused. Avoid intercepting document shortcuts.',
'Add a reduced-motion-aware tween that follows the doubled value.',
'Keep state independent across two instances with accessible unique identifiers.'],
'sk37_api':[
'Scope queries to the active organisation.',
'Return 400 for malformed JSON and validate a string property before insertion.',
'Implement stable cursor pagination with a tie-breaking ID.',
'Return 409 when a client retries a conflicting idempotency key.',
'Use a cache policy that prevents authenticated data reuse by other accounts.',
'Restrict response fields to the public DTO. Do not return internal metadata.',
'Use a transaction for insertion plus audit event and roll back on error.',
'Require an If-Match value for replacing a resource. Return 412 on stale versions.'],
'sk37_vite_cfg':[
'Keep a single alias for the shared UI directory using fileURLToPath.',
'Add a local development proxy for the service health endpoint.',
'Exclude the server-only database driver from dependency prebundling.',
'Generate hidden production source maps for error reporting.',
'Configure a strict development port and a separate preview port.',
'Define an explicit browser build target supporting modern CSS nesting.',
'Deduplicate the Three.js package across a linked design-system workspace.',
'Use an environment-specific build output folder for a test fixture.'],
'sk37_drizzle_tx':[
'Guard against overwriting a newer row via a revision column.',
'Archive a row and write one audit event in the same transaction.',
'Reject attempts to move a resource across workspaces.',
'Prevent a quantity from going negative under concurrent updates.',
'Validate a patch containing only optional fields and reject empty changes.',
'Invalidate a cached public summary only after the transaction commits.',
'Update the parent modification timestamp together with a child edit.',
'Preserve omitted properties while supporting explicit null for an optional label.'],
'sk37_action':[
'Return the original nonsecret draft for redisplay after validation fails.',
'Reject duplicate checkbox values and unexpected fields.',
'Use a redirect with 303 after a successful post.',
'Normalise a Unicode display name and enforce a grapheme limit.',
'Validate an uploaded image size before reading bytes.',
'Handle repeated form keys with getAll, deduplicating tags in order.',
'Return a conflict result for stale edit revisions.',
'Build two named actions for draft save and publish with different validation rules.'],
'dot_prod':[
'Reject mismatched lengths by returning NaN.','Treat absent trailing elements as zero.',
'Use f64 accumulation to reduce cancellation.','Skip pairs containing a nonfinite component.',
'Return zero when either slice is empty and test the singleton case.',
'Use chunks_exact and process the remaining tail explicitly.',
'Provide a cosine similarity wrapper with a zero-vector fallback.',
'Add an exported squared-length operation and a regression for a 3-4 vector.'],
'lerp_buf':[
'Clamp alpha into the unit interval.','Skip nonfinite targets and count only changed values.',
'On length mismatch leave the buffer intact and return zero.',
'Add a second export that advances a fixed time-step easing curve.',
'Use zip and leave unmatched trailing output values untouched.',
'Handle NaN alpha as zero and verify the input remains unchanged.',
'Avoid overshoot and preserve exact endpoint values at alpha one.',
'Also export an easing variant for camera coordinates that uses smoothstep.'],
'clamp_rms':[
'Clamp input samples before squaring.','Count only finite samples in the denominator.',
'Accumulate in double precision before converting the result.',
'Return zero if the stream contains any nonfinite sample.',
'Expose a second export for peak amplitude and test silence.',
'Compute a DC-corrected variant in a separate exported function.',
'Export an additional stereo helper that handles an odd trailing sample.',
'Use a chunked loop and cover the last partial chunk in a test.'],
'moving_avg':[
'Use a rolling sum and emit only full windows.','Use shorter windows during startup.',
'Pad the leading edge with the first sample.','Return an empty vector when the window exceeds the input.',
'Ignore nonfinite values and return zero for a completely missing window.',
'Use centered windows clipped to available neighbours.','Handle zero window as an identity operation.',
'Add an exported circular smoothing variant for closed path samples.']
}

def enrich(rows):
    counts=Counter()
    by_scene={r['scene']:r for r in studies() if r['curve']==14 and r['scene']<16}
    for row in rows:
        track=row['track']
        if track=='ship_auditor':
            i=int(row['id'].split('_')[-1])-1
            case=by_scene[i]
            src=case['good' if row['expected_verdict']=='PASS' else 'bad']
            q=f"Audit {chr(96)}src/lib/Print.svelte{chr(96)} against the following acceptance criteria. "+case['prompt']+'\n'+fence('',src)
            row.update(prompt=q)
            row['messages'][-1]['content']=q
        elif track=='agentic_grounding':
            i=int(row['id'].split('_')[2])-1
            j=i//4
            msgs=row['messages']
            if i%4==0:
                msgs[0]['content']+=' Extract the '+['motion constraints','viewport matrix','failing route','deployment steps','visual review notes','component state diagram','bundle budget','rollback criteria'][j]+' after reading.'
            elif i%4==1:
                package,old,new=[('svelte','5.61.0','5.64.0'),('gsap','3.14.0','3.15.1'),('three','0.180.0','0.188.0'),('lenis','1.3.0','1.3.32'),('typescript','7.1.1','7.1.2'),('@sveltejs/kit','3.7.0','3.7.1'),('vite-plus','1.11.0','1.12.0'),('playwright','1.65.0','1.66.1')][j]
                def fix(s):return s.replace('svelte',package).replace('5.64.0',new).replace('5.60.'+str(i),old)
                for msg in msgs:
                    msg['content']=fix(msg['content'])
                    for call in msg.get('tool_calls',[]):
                        data=call['function']['arguments']
                        for key in ('old_string','new_string'):
                            if key in data:data[key]=fix(data[key])
                row['expect']['arg_must_contain'][1]=new
                row['expect']['arg_must_contain'].append(package)
            elif i%4==2:
                req=['a strict preview port','hidden build source maps','a dev health proxy','Svelte deduplication','an explicit ES2023 target','a dedicated build output directory','a custom assets directory','a loopback-only dev host'][j]
                msgs[0]['content']+=' Include '+req+'.'
                row['expect']['arg_must_contain'].append(['strictPort','sourcemap','proxy','dedupe','target','outDir','assetsDir','host'][j])
            else:
                key=['version','edition','resolver','rust-version','description','license','repository','default-run'][j]
                msgs[0]['content']=msgs[0]['content'].replace('version',key)
        else:
            sub=row['subtrack']
            row['prompt']+=' '+EXTRA[sub][counts[sub]]
            counts[sub]+=1
    if len(counts)!=16 or set(counts.values())!={8}:raise ValueError(counts)
    keys={normalized(prompt(r) if r.get('messages') else r['prompt']) for r in rows}
    if len(keys)!=192:raise ValueError(f'Only {len(keys)} distinct RL prompts')
    return rows
