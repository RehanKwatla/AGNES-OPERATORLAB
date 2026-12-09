# UI/UX Design Specification: Mindcase Website (frame-checked)

> **Source of truth:** the ~50 s screen recording (1918×972, 30 fps). If this file and the video disagree, the video wins.
>
> **Units:** CSS px at an assumed 1.25 display scale (viewport about 1534×778, page width about 1519 plus scrollbar). Measured by eye from frames: allow ±4px. Hero, API directory and How It Works are re-measured from PNG screenshots (about ±2px, colors sampled directly). Other sections come from video: ±4px and a few shades.
>
> **[approx]** means inferred or not visible in the recording.

## 0. Hard rules
1. Match structure, copy, sizes and motion. Do not redesign.
2. Square corners everywhere. No pills, soft shadows or glassmorphism.
3. Blue areas are **not flat**: smooth dark-to-light blue variation PLUS blocky pixel/dither clouds.
4. Use only the copy written here.
5. Exact logos, icons, fonts and pixel art need the original assets. Without them, redraw as closely as possible.

## 1. Tokens
| Token | Value | Use |
|---|---|---|
| --blue | #0B21E2 | main blue, globe, buttons, CTA banner |
| --blue-deep | #0000C6 | dark side of blue sections |
| --blue-light | #2337E5, #3C4DE8, #6D7AEE (globe shades) | pixel clouds, panels |
| --white | #FFFFFF | directory, comparison |
| --off-white | #FAFAFA | How It Works |
| --ink | #010101 | text, black buttons, footer |
| --muted | #6B6B6B [approx] | secondary text |
| --border | #E6E6E6 | cards, table, guides |
| --badge | #EBEBEB | endpoint badge |

**Fonts [approx, not identified]**
- Display: monospaced grotesk with slightly pixelated edges (try Geist Mono). Hero, section headings, metrics, provider names.
- Sans: geometric/neutral (try Manrope). Nav, subline, body, filters.
- Mono: command, query chips, endpoint badges, email placeholder (try Geist Mono / JetBrains Mono).
- Weights are regular. Nothing is heavy bold.

**Layout**
- Content container: 1224–1235px, centered (x 150 → 1385).
- Blue sections have 1px faint vertical rails at x≈52 and x≈1482, with fine horizontal ruled lines in the outer gutters.
- White sections have 1px light-gray vertical rails at x≈94 and x≈1440.

**Page order:** Hero + logo marquee → pixel edge → API directory → How It Works → pixel edge → 3 Steps → pixel edge → Comparison + CTA banner + footnote → pixel edge → Closing CTA → pixel edge → Footer.

## 2. Header (height 78)
- Transparent over the hero, 1px faint divider below.
- Left (x150): white wireframe-cube logo + `mindcase`.
- Center: `APIs` (x515), `Docs` (593), `Pricing` (676), `Enterprise` (772), `Blog` (893), `Library` (972). White, 14–15px.
- Right: `Book a Meeting` (x1123, semibold) and white `Get Started` button 123×41 at x1262, black text.
- No dropdowns appear in the recording.

## 3. Hero
**Background:** blue gradient field (darker left/top-left, brighter center-right), large soft pixel-art silhouettes that slowly shift/morph. Faint clusters of horizontal dashes and blocks appear and fade (seen left of headline and behind the nav).

Positions are y from page top, all centered.

| Element | y | Spec |
|---|---|---|
| H1 line 1: `Web <APIs>` | 177 | ~72px display. `Web` at ~60% white, `<APIs>` solid white |
| H1 line 2: `for AI agents` | 260 | `for` ~60% white, `AI agents` solid white |
| Highlight on `AI agents` | 215–297 | 350×82 translucent white fill, small `+` mark at all 4 corners. Only this phrase is highlighted, not `<APIs>` |
| `Structured data from 120+ platforms. No scrapers, no proxies.` | 342 | ~20px sans, white ~85% |
| `Paste this into your coding agent` | 401 | 14px, white, medium |
| Command box | 427–472 | 378×45. Translucent lighter blue. `$` dimmed, then `setup https://mindcase.co/skills.md` in bold mono 14px. 45×45 white copy button, dark icon |
| Agent row | 497 | starburst `Claude Code`, OpenAI knot `Codex`, cube `Cursor`. 13px, gap ~24 |
| Search | 539–611 | 820×72, see below |
| Query chips | 638–670 | see below |
| `Trusted by leading enterprises` | 761 | 15px mono/display, white |
| Logo marquee | ~853 | white monochrome logos |

### Search box
- White 820×72 rectangle inside a thin translucent outer frame (offset ~4px), small `+` marks at the 4 corners.
- Provider icon at left (~28px in), text starts ~65px in, 18px gray sans.
- Blue 56×56 submit button with white `→`, inset 8px on the right.
- Thin dark-blue blinking caret.
- A soft white glint sits on the middle of the outer frame's top edge.

### Typewriter loop
Icon changes with each query. Type ≈40ms/char, hold ≈2s with blinking caret, delete ≈15ms/char, then next. [timings approx]

| Order | Icon | Text |
|---|---|---|
| 1 | Meta | `Every ad Notion is running on Facebook and Instagram right now` |
| 2 | LinkedIn | `LinkedIn profiles of 300 heads of marketing at US SaaS companies` |
| 3 | Email | `Professional email of Saurabh, founder of mindcase.co` |
| 4 | Instagram | `Instagram posts and comments from @nike this month` (position in order [approx]) |
| 5 | Similarweb-style | `Monthly visits and top traffic sources for notion.so` |

### Query chips
`Try` (dimmed mono), then `Emails`, `Instagram`, `Meta ads`, `LinkedIn`, `Web traffic`. Each: height 32, 1px translucent border, faint fill, 20×20 white icon tile with colored icon, 12–13px mono, gap 8. Click behavior not shown [approx: fills search].

### Logo marquee
Seen: `BCG (Boston Consulting Group)`, `BAIN & COMPANY` (round mark), `EY Parthenon`, `Nestlé`, `Hindustan Unilever Limited`, `PhonePe`, `Avendus^`, plus at least one more that is faded at the left edge (only its last letters, "gy", are readable; get the full logo list from the owner).
- Infinite loop, **left → right** at ≈75px/s.
- Equal slots, center to center 240px. Logos about 20–28px tall, white, one color.
- Logo row center sits 93px below the center of `Trusted by leading enterprises`.
- Both edges fade out.

## 4. Pixel transitions (used everywhere)
- Square cells of **10×10px** on a strict grid. Band = 8 rows (80px). No rounding, blur or anti-aliasing.
- Hero → white: a 1px blue-gray full-width line sits ≈10px below the band, then white with the vertical rails.
- White → blue: blue blocks rise into white.
- Blue → black footer: black blocks rise into blue, with a 1px dark-blue line below.
- Build as SVG or canvas.

### Hero → white bitmap
Traced from the screenshot. `#` = white cell, `.` = transparent (blue shows through). 152 columns × 8 rows, starting at x=0.

```text
.......#.................#.............#..#.........................#.............#...................#..........#....#........#........................
...##.#..........#.##................#.#...#.#..................#.......#......#..##..........##...#.#.#.........#..#.#......#.#.....#..........#..#....
#.#.....#.....#.##...#..####.........###.#...##...#...#.##..#..#...#..#.##..##...###.#...#....#.##.#..##.#..#...#......#.#...###.####..####.##..##..#..#
######..#.#.....#..#.#..#.#.##........#..##..##.#####..##...#......#.##.###....##..###....#...#.#..##.#.....#...#.##.#..#########.##....#.#...#..#.#####
.###...##.#######.##..#.#.#####.#.####..####..##.#.#####.#..#.####.#..#..#.#.####..#.#..##.###.#....#..##..##.....####....###.#.#.###.#..##.....##..####
#####.####.##.#...#.#######....###.##..#######.###.#####.##.###.##.###...###..######..##########...##.#..######..#.####..####.##..##..#..###.#.######.##
#.####..#####.####.#####.####.####..###.####.###########.######.###.##.######.##.##.#########.##.##..##..#####.#.######.##.####.####.######.##.####.#.##
#######.########.##.#..##############.#############################.##.############.########.#######.##.#####..#.#################.##.###########.######
```

## 5. API directory (white)
### Left column (x150)
- `Our Top APIs` / `For AI Agents`: two lines, ~40px display, line height 48.
- Metrics side by side: `250+` Endpoints (x150), `120+` Platforms (x285). Numbers ~36px display, labels 16px muted.
- Black button `Explore All APIs ↗`, 166×45, white text, level with the last card row.

### Filters (start x527, two rows, gap 8, height 40)
Row 1: `All Categories ↗` (active: 1px black border, black text, no left icon), `E-Commerce` (cart), `Quick Commerce` (bolt), `Social Media` (chat bubbles), `Lead Generation` (cycle arrows), `Job` (briefcase).
Row 2 (starts x675): `Reviews` (star), `Travel` (paper plane), `Local & Maps` (pin), `Ads` (megaphone), `Search` (magnifier).
Inactive: white, 1px light border, gray 14px text.

### Cards: 3 columns × 5 rows = 15
- Size 304×92; columns at x426, 747, 1068; gap 16 both ways (row pitch 108).
- Icon frame 52×52, 20px in: 1px gray outline with a tiny square "selection handle" on each corner; brand icon centered.
- Name 17px display. Badge below: mono 13px on --badge. `↗` black at top right.

| Col 1 | Col 2 | Col 3 |
|---|---|---|
| LinkedIn, 13 Endpoints | Instagram, 8 Endpoints | Google Maps, 2 Endpoints |
| Facebook, 11 Endpoints | India Funding, 3 Endpoints (orange ₹) | Twitter / X, 7 Endpoints |
| TikTok, 10 Endpoints | Reddit, 3 Endpoints | Amazon, 2 Endpoints |
| Startups, 2 Endpoints (orange rocket) | Google, 6 Endpoints | Blinkit, 1 Endpoint (yellow tile) |
| Y Combinator, 3 Endpoints | YouTube, 4 Endpoints | People, 4 Endpoints (purple users) |

### Hover
- Card shifts up-left ≈4px, 1px black border, black diagonal-hatched offset shadow ≈8px on right and bottom.
- On leave, the dark outline fades out gradually, leaving a short trail.
- Cards link to routes such as `/api/linkedin/profiles`, `/api/tiktok/posts`, `/api/india-funding/rounds`, `/api/youtube/videos`.

### Pixel critter
~28px blue pixel creature. Starts above the first card and moves around the edges of the grid (seen on top and on the left side). Exact path [approx].

## 6. How It Works (#FAFAFA, soft fade from white)
- Heading `How It Works`, centered, ~40px display.
- Pixel globe: diameter 300, stepped circular edge, ≈9px squares in several blues. Pixel shades shimmer/rotate [approx]. A small white pixel creature appears at the center at times (not in every state).
- Concentric 1px very faint rings, radii 228, 316, 405, 494. Outer rings fade at top and bottom.
- Full-width faint horizontal axis through the center, with short blue dash segments on it left and right.

Step positions = 7×7 blue square marker, offset from globe center (label sits just below-right, 20px display):

| Step | x | y |
|---|---|---|
| `1. Pick an API` | −479 | −124 |
| `2. Set your inputs` | −381 | +140 |
| `3. We collect it` | +264 | −174 |
| `4. Get your data` | +189 | +129 |

- Below, centered, 13px muted, two lines: `From any public source to clean, structured data in four` / `simple steps. No scrapers to build or maintain.`
- **Scroll reveal:** globe first, then heading, steps 1 → 2 → 3 → 4 with a few scattered dots, then the paragraph.

## 7. Get Started In 3 Steps (blue)
- Heading `Get Started In 3 Steps` (capital I in "In"), white ~40px display, centered.
- White pixel critter above the cards; it changes position.
- 3 cards, each ≈400×453, gap 17, x150 / 567 / 984. Translucent lighter blue, 1px light border.
- Each has a preview panel ≈374×264, inset 13px, thin border with tiny corner marks.
- Below preview: `STEP n` (13px mono, dim), title (26px display, white), body (14px, light blue-white).
- **Scroll reveal:** cards and their contents fade in progressively.

| Card | Preview | Title / body |
|---|---|---|
| STEP 1 | Translucent field with key icon + `mk_live_3240...`, white copy square, pointer cursor below-right | `Get your key` / `Create a free Console account and copy your API key.` |
| STEP 2 | White card `Available Balance` `$100.00`; floating chips `+ $20.00` (top), `+ $110.00` (lower left), `+ $300.00` (right, partly behind) | `Add balance` / `Your balance only goes down when data comes back.` |
| STEP 3 | 5×3 grid of faint cells with corner handles; some hold white icons | `Get your data` / `Call any API, or let your agent do it. Same shape on every platform.` |

Step 3 icons (row, column) in the captured state: LinkedIn (1,2), Instagram (1,3), Instagram (2,2), LinkedIn (2,4), TikTok (3,1), Instagram (3,4), Facebook (3,5).

## 8. How Mindcase Compares (white)
Heading `How Mindcase Compares`, left aligned x150, ~40px display.

Table x150–1385. Columns: labels 185, Mindcase 260, Apify ≈395, In-house ≈392. Header 61px, rows 60px.

| Label (line icon) | Mindcase | vs Apify | vs In-house scrapers |
|---|---|---|---|
| You get (puzzle) | Ready-to-call APIs | Scrapers to run | Code you maintain |
| Output (code) | Same shape, every platform | Raw JSON | Whatever you parse |
| Proxies & infra (server) | Included | You manage | You buy and run |
| Pricing (tag) | Pay per result | Compute + proxy + storage | Engineers + proxies + servers |
| When it breaks (wrench) | We fix it | You fix it | You fix it |

- Headers: `vs` + tri-color Apify logo + `Apify`, with gray `↗` at the far right; `vs` + `</>` + `In-house scrapers`. Header fill #FAFAFA.
- Mindcase column is raised ≈5px above the table: black header with white logo + `mindcase`, white body with black text, dark border, diagonal-hatched shadow right and bottom.
- Blue pixel critter sits above its right side.
- Other columns use gray text.

## 9. CTA banner and footnote
- ≈1235×111 at x150, blue with pixel clouds. **Edges are notched** by pixel blocks, with checker-like clusters at top-left and bottom-right.
- `Get Your First API Key` (24px display, white) and `Structured data from 120+ platforms. No scrapers, no proxies.` (14px).
- Black `Get Started` button ≈123×45 on the right.
- White pixel critter on the top edge.
- Below, right aligned, 13px: `*Based on public pricing and documentation, 2026. Details may change.`

## 10. Closing CTA (blue)
- One line: `Give your AI agents better data`, ~48px display, white ~75%.
- `AI agents` solid white in the translucent box with `+` corners.
- Then `Paste this into your coding agent`, the same command box and the same agent row. No search box.
- White pixel critter near the headline.
- Same moving pixel-cloud background. Ends in the black pixel edge.

## 11. Footer (#010101)
**Columns** at x150, 776, 999, 1222. Headings 14px white; links light gray, ≈43px apart.

- x150: `Email`; envelope + `support@mindcase.co`; `Subscribe`; input 290×51 (dark #1A1A1A, 1px border, mono placeholder `Email Address`) joined to a white 50×51 paper-plane button.
- `Product`: APIs, Pricing, Blog, Free Tools, Docs, Get API Key
- `Company`: Compare, Enterprise, Book a Meeting
- `Legal`: Support, Refund & Cancellation, Data Processing

**Large logo:** white cube mark + `mindcase`, ≈480×92, left aligned x150.

**Bottom row:** left `© 2026 Mindcase Technologies Private Limited`; right `Privacy Policy`, `Terms of Service`, LinkedIn icon.

## 12. Motion summary
| Item | Behavior |
|---|---|
| Blue backgrounds | slow morphing pixel clouds |
| Search | typewriter loop (§3) |
| Logos | continuous marquee |
| Cards | lift + hatch shadow, fading trail |
| Critters | move between spots |
| How It Works, 3 Steps | scroll reveal |

Respect `prefers-reduced-motion`.

## 13. Not shown in the recording [approx]
- Tablet/mobile: nav becomes a menu; cards 2 then 1 column; steps stack; table scrolls horizontally; footer stacks.
- Hover/focus for nav, buttons, filters and chips; copy confirmation; filter results; form validation.
- Accessibility: semantic HTML, labelled icon buttons, visible focus, decorative art hidden from screen readers.

## 14. QA checklist
Compare at 1534px width, 125% scaling = browser window as recorded.
- [ ] Only `AI agents` is boxed
- [ ] All 5 typewriter queries with matching icons
- [ ] 6 logos scrolling right
- [ ] 15 provider cards + `Explore All APIs`
- [ ] 4 rings, globe, 4 offset steps
- [ ] 3 step previews as specified
- [ ] Raised Mindcase column and footnote
- [ ] Notched CTA banner
- [ ] Large footer logo and legal bottom row
- [ ] Every pixel transition present
