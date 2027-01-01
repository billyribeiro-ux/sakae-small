"""All art authored for the training split. Coordinates use 480 by 270 view boxes."""
vectors=[
('balloon','Dawn ascent','Take flight','Above the ridge','Illustrate a striped hot-air balloon rising diagonally past two mountain ridges into a peach sky.',"""
<rect width="480" height="270" fill="#ffc487"/><circle cx="365" cy="88" r="51" fill="#fff2bd"/>
<path fill="#b55c59" d="M0 182L155 100 240 170 355 137 480 188V270H0Z"/>
<path fill="#532a42" d="M0 210L80 198 204 245 354 184 480 220V270H0Z"/>
<g id="balloon"><ellipse rx="40" ry="45" fill="#ae2333"/><ellipse rx="23" ry="45" fill="#fff3cf"/><ellipse rx="9" ry="45" fill="#ea4837"/>
<path d="M-13 41L-8 56H8L13 41" fill="none" stroke="#41283c" stroke-width="3"/><path d="M-10 53H10V66H-10Z" fill="#452737"/></g>""",
"balloon.setAttribute('transform','translate('+(100+176*p)+' '+(174-116*p)+')')"),
('pod','Rush hour','Go express','Terminus','Draw a cream subway carriage with three windows rolling between red station markers along a raised rail.',"""
<rect width="480" height="270" fill="#bad4ed"/>
<path d="M0 218V76H52V135H116V40H174V140H307V82H383V121H480V218Z" fill="#8caace"/>
<path d="M0 196H480M50 196V270M430 196V270" fill="none" stroke="#172c49" stroke-width="16"/>
<g fill="#ac362e"><circle cx="39" cy="50" r="14"/><circle cx="450" cy="50" r="14"/></g>
<g id="pod"><rect width="152" height="78" rx="23" fill="#fff3cf"/><path d="M0 55H152" stroke="#dc3b2c" stroke-width="11"/>
<path fill="#174165" d="M14 13H48V40H14ZM59 13H93V40H59ZM104 13H138V40H104Z"/>
<circle cx="25" cy="78" r="10"/><circle cx="128" cy="78" r="10"/></g>""",
"pod.setAttribute('transform','translate('+(18+p*292)+' 100)')"),
('hand','Hour study','Advance','Three o’clock','Make a modernist wall clock with a brass center, thick hour marks and a red hand turning by a quarter revolution.',"""
<rect width="480" height="270" fill="#eecabe"/><circle cx="240" cy="135" r="121" fill="#341f2b"/>
<circle cx="240" cy="135" r="111" fill="#fff5df"/><circle cx="240" cy="135" r="98" stroke="#451b29" fill="none" stroke-dasharray="4 47.31" stroke-width="11"/>
<path id="hand" d="M231 155L235 51H245L249 155Z" fill="#d33328"/><circle cx="240" cy="135" r="12" fill="#b67e22"/>""",
"hand.setAttribute('transform','rotate('+90*p+' 240 135)')"),
('whale','Deep blue','Surface','Breathing','Bring a navy whale from the deep to the surface of the ocean, with a pale belly, fin, tail and a small eye.',"""
<rect width="480" height="270" fill="#63bbc5"/><path fill="#f2fff9" d="M0 0H480V26Q340 44 210 26T0 26Z"/>
<path d="M0 200Q140 169 300 207T480 196V270H0Z" fill="#008f99"/>
<g id="whale"><path fill="#142e53" d="M-85 8Q-79-55 3-34Q41-11 62-5L58-34 98-15 84 24 60 10Q-40 76-85 8Z"/>
<path d="M-85 8Q-43 13 38 17Q-44 60-85 8" fill="#fff1cb"/><path d="M-10 0L19 35 25 8" fill="#23537a"/>
<circle cx="-57" cy="-5" r="5" fill="white"/></g>""",
"whale.setAttribute('transform','translate('+(339-198*p)+' '+(193-110*p)+')')"),
('blade','Windmill','Catch wind','Blades turned','Rotate four tapered white sails around a fixed hub on a Dutch windmill above green fields.',"""
<rect width="480" height="270" fill="#94c9ea"/><circle cx="408" cy="61" r="30" fill="#ffe182"/><path fill="#417342" d="M0 210Q210 160 480 201V270H0Z"/>
<path fill="#80402f" d="M191 244L220 110H260L289 244Z"/><path fill="#231c23" d="M225 244V205H255V244"/>
<g id="blade" fill="#fffbe7" stroke="#634436" stroke-width="2"><path d="M240 110L218 15H240ZM240 110L335 88V110ZM240 110L262 205H240ZM240 110L145 132V110Z"/></g>
<circle cx="240" cy="110" r="12" fill="#923426"/>""",
"blade.setAttribute('transform','rotate('+132*p+' 240 110)')"),
('skip','Stone arc','Throw stone','Landed','Make a pebble with a highlight follow a high parabolic arc from one coastal rock to another.',"""
<rect width="480" height="270" fill="#c3dded"/><circle cx="355" cy="127" r="65" fill="#f9975d"/>
<rect y="188" width="480" height="82" fill="#2d7297"/><path stroke="#c2f1ed" stroke-width="6" d="M100 202H280M280 226H339M207 241H260"/>
<path fill="#303148" d="M0 166H93L141 270H0ZM390 166H480V270H347Z"/>
<g id="skip"><ellipse rx="26" ry="15" fill="#6d4a3d"/><path d="M-16-4L-5-8" stroke="white" stroke-width="4"/></g>""",
"skip.setAttribute('transform','translate('+(52+370*p)+' '+(151-460*p*(1-p))+')')"),
('sunrise','Solstice','Start morning','Sun is up','Lift the sun from behind a dark ridge into a twilight sky filled with stars.',"""
<rect width="480" height="270" fill="#243559"/>
<path stroke="#f9f3dd" stroke-width="4" stroke-linecap="round" d="M71 38h1M339 53h1M119 86h1M375 133h1M242 34h1M415 55h1"/>
<circle id="sunrise" cx="230" cy="200" r="53" fill="#ff9b57"/>
<path fill="#794b68" d="M0 204L95 129 220 168 307 136 480 176V270H0Z"/>
<path fill="#161e33" d="M0 166L80 194 227 178 369 208 480 133V270H0Z"/>""",
"sunrise.setAttribute('cy',225-152*p)"),
('fork','Sound test','Strike bell','Resonating','Swing a large brass bell from a fixed ceiling bracket with its clapper attached.',"""
<rect width="480" height="270" fill="#254643"/><path stroke="#dbc7a2" stroke-width="16" d="M0 32H480"/>
<g id="fork"><circle cx="240" cy="205" r="20" fill="#f59240"/>
<path d="M140 205Q181 190 179 120Q184 48 240 50Q296 48 301 120Q299 190 340 205Z" fill="#eab23b"/>
<path d="M197 170L205 103Q213 77 229 76" fill="none" stroke="#ffeb97" stroke-width="14"/><path d="M149 204H331" stroke="#b47126" stroke-width="13"/></g>
<circle cx="240" cy="42" r="16" fill="#643c31"/>""",
"fork.setAttribute('transform','rotate('+41*p+' 240 42)')"),
('tide','Tide pool','Flood basin','High tide','Raise turquoise water around three rocks under a coral sunset. Let the wave crest travel diagonally.',"""
<rect width="480" height="270" fill="#ffa981"/><circle cx="119" cy="94" r="47" fill="#ffeb9c"/>
<path d="M0 270L94 133 175 228 295 120 340 202 410 170 480 270Z" fill="#56314a"/>
<path id="tide" fill="#0f7984" stroke="#faf5c9" stroke-width="7" d="M-150 0Q-110-25-60 0T30 0T120 0T210 0T300 0T390 0T480 0T570 0V280H-150Z"/>""",
"tide.setAttribute('transform','translate('+75*p+' '+(221-119*p)+')')"),
('disc','Vinyl mail','Pull record','Out of sleeve','Slide a grooved charcoal vinyl disc from behind a red square sleeve with diagonal cream stripes.',"""
<rect width="480" height="270" fill="#dfd4ba"/>
<g id="disc"><circle r="93" fill="#181522"/><circle r="76" stroke="#574957" stroke-width="11" fill="none"/><circle r="35" fill="#9dc095"/><circle r="5"/></g>
<rect x="39" y="26" width="218" height="218" fill="#c4332a"/><path d="M54 184L195 43M94 225L235 84" stroke="#ffe4b5" stroke-width="23"/>""",
"disc.setAttribute('transform','translate('+(150+176*p)+' 135)')"),
('arrow','Wayfinding','Change route','Eastbound','Rotate a chunky direction marker a half turn in a circular blue sign over a road.',"""
<rect width="480" height="270" fill="#b5d3e8"/><rect y="214" width="480" height="56" fill="#535562"/><rect x="229" y="146" width="22" height="107" fill="#222c3a"/>
<circle cx="240" cy="105" r="95" fill="#17469b" stroke="white" stroke-width="7"/>
<path id="arrow" fill="#fff" d="M164 105L235 44V85H309V125H235V166Z"/>""",
"arrow.setAttribute('transform','rotate('+180*p+' 240 105)')"),
('needle','Seam line','Pierce cloth','Thread through','Animate a vertical sewing needle piercing a purple strip of folded fabric.',"""
<rect width="480" height="270" fill="#f6d6bf"/>
<path fill="#7d4271" d="M27 167L161 133 269 175 410 139 452 219 300 242 50 213Z"/>
<path stroke="#f8cbbf" stroke-dasharray="12 7" stroke-width="3" d="M44 178L161 150 269 192 410 156"/>
<g id="needle"><path d="M233 10H247L240 131Z" fill="#342f43"/><path d="M240 13V24" stroke="white" stroke-width="4"/></g>""",
"needle.setAttribute('transform','translate(0 '+87*p+')')"),
('elevator','Floor seven','Go upstairs','Arrived','Make an elevator with glass doors rise along twin rails beside a numbered floor marker.',"""
<rect width="480" height="270" fill="#c0cab8"/><path stroke="#2e443c" stroke-width="7" d="M185 0V270M295 0V270"/>
<text x="99" y="79" font-size="55">7</text><g id="elevator"><rect width="130" height="96" fill="#ac412c"/>
<path fill="#efcb8a" d="M10 10H61V90H10ZM69 10H120V90H69Z"/></g>""",
"elevator.setAttribute('transform','translate(175 '+(160-146*p)+')')"),
('fan','Folded paper','Unfold','Fan open','Open an accordion fan around the bottom pivot. Use alternating teal wedges and golden ribs.',"""
<rect width="480" height="270" fill="#f9d39d"/><g stroke="#c88737" stroke-width="5">
<path fill="#227d80" d="M240 226L62 163 109 84Z"/><path fill="#184c62" d="M240 226L109 84 179 36Z"/>
<path id="fan" fill="#327579" d="M240 226L109 84 179 36 249 26Z"/></g><circle cx="240" cy="226" r="13" fill="#6a4023"/>""",
"fan.setAttribute('transform','rotate('+65*p+' 240 226)')"),
('puck','Blue line','Shoot','Goal','Shoot a black hockey puck towards a red goal across an ice rink with a circular center mark.',"""
<rect width="480" height="270" fill="#e8f5fb"/><circle cx="240" cy="135" r="70" stroke="#6087ab" fill="none" stroke-width="5"/>
<path d="M240 0V270M391 76H451V194H391" fill="none" stroke="#ce3536" stroke-width="8"/>
<ellipse id="puck" cy="135" rx="29" ry="23" fill="#15263b"/>""",
"puck.setAttribute('cx',60+354*p)")
]
from solids import solids

