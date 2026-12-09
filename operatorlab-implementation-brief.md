# AGNES OPERATORLAB — Implementation Brief

## Objective and audience
Build a complete, navigable frontend for AGNES OPERATORLAB, an AI-powered numerical operator optimization engineering SaaS. The audience is engineers, researchers, and technical teams configuring numerical kernels, exploring bottlenecks, optimizing code, and verifying/benchmarking candidate implementations. Implement the requested product areas as cohesive UI, not a marketing-only landing page.

## Reference assets and authority
- Read `D:\codered\design (2).md` completely and inspect `D:\codered\Screen Recording 2026-12-08 163800.mp4`. The recording is visual authority for the Mindcase reference's appearance and motion; the written spec has details and measurements.
- Preserve the design language: electric/cobalt blue animated pixel fields, crisp pixelated section edges and small pixel motifs, white/off-white editorial work surfaces, black footer/dark emphasis surfaces, technical type, fine rules, precise alignment, square geometry, restrained motion.
- Adapt information architecture for an engineering workspace. Do not use Mindcase name/copy, API-directory content, or irrelevant sections. Do not make a generic AI dashboard, rely on generic gradients instead of pixel texture, overuse glass effects, or round every panel.

## Stack and output
- No existing app code or package manifest is present. Create a complete working app in `D:\codered` using React + TypeScript + Vite. Keep dependencies light and compatible with the environment; use React Router only if available/needed, Lucide icons if installable, Recharts or a native SVG chart if installable, and a usable code editor via a lightweight editor/textarea or Monaco if feasible.
- Deliver source, styles, package scripts and any local assets in the project directory. Build a consistent responsive system with reusable components.
- No external image-service dependencies. Create pixel art/texture using CSS, canvas, or local SVG as appropriate.

## Product IA and required pages
Create working navigation for these areas, with interactions and informative UI in each:
1. Dashboard: workspace overview, project/experiment counts, optimization success rate, recent experiments, performance charts, activity history, quick actions.
2. Projects: searchable/filterable project list, status, create project dialog/form, project information.
3. Operator Workspace: developer layout with code editor, source upload, language selection, operator selection, input configuration, matrix dimensions, accuracy tolerance, optimization objective, analysis controls.
4. AI Analysis: bottleneck detection, opportunities, suggested transformations, complexity observations.
5. Optimization Workspace: original/proposed code, side-by-side comparison, changed lines and explanation.
6. Execution Monitor: progress, compilation and execution status, logs and resource monitoring; prominently label execution as simulated.
7. Verification Center: numerical correctness, absolute/relative error, tolerance threshold, test-case results.
8. Benchmark Lab: baseline and optimized runtime, speedup, memory use, performance comparison charts.
9. Experiment History: previous experiments, statuses, results, timestamps, approval history.
10. Settings: user, workspace and integration settings.

## Visual direction and design system
- App shell should feel like the same design studio as the reference. Use a clear left navigation rail/sidebar for the engineering workspace and a precise top bar/breadcrumb/status area. Use white/off-white content canvas with delicate dividers; reserve cobalt pixel-field accents for brand moments, active/selected states, chart highlights and key headers. Use a black or near-black surface sparingly.
- Suggested tokens from spec: blue #0B21E2, deep #0000C6, blue lights #2337E5/#3C4DE8/#6D7AEE, ink #010101, white #FFFFFF, off-white #FAFAFA, muted #6B6B6B, border #E6E6E6. Verify in the video and adapt shades as needed.
- Use display monospace or technical grotesk for major headings and metrics; neutral sans for body/navigation; monospace for code, numeric values, IDs and badges. Keep weights mostly regular; a restrained semibold can identify controls.
- Buttons, fields, tabs, status badges, tables, code panels and dialogs share square corners, thin borders, crisp contrast and visible keyboard focus. Do not make every element a rounded card.
- Use pixel-cloud texture and strict-grid pixel transitions intentionally, not behind dense code/data. Preserve crisp edges. Keep animation restrained and honor `prefers-reduced-motion`.
- Include compact, useful empty/loading states and tooltips where appropriate.

## Interaction requirements
- Every visible action must work: page navigation, search/filter, project creation, operator selection, tabs, upload input, language/objective controls, run/analyze actions, copy-to-clipboard feedback, modal open/close, experiment selection, settings controls.
- Use deterministic local mock data and simulated workflows. Label simulated analysis/execution/results clearly; do not imply real compilation or numerical runs. Give buttons immediate feedback, provide progress/log states, and allow completion/reset where appropriate.
- Responsive: desktop dense workspace, tablet collapse/resize, mobile navigation drawer, stacked panels, horizontally scrollable tables or appropriate mobile row presentation. Maintain content readability and control usability.
- Provide semantic labels, keyboard interaction, and visible focus.

## Standout direction
Make the interface memorable through a cobalt pixel-grid identity and a refined developer-tool layout. The dashboard should present real-looking run metrics and concise activity; the Operator Workspace should be the most polished screen, with code and configuration in a clearly prioritized split layout; the Benchmark/Verification screens should make numeric comparisons easy to scan.

## Validation
Run the app and inspect it in a browser at desktop and mobile widths. Confirm navigation across all ten areas, primary interactions and simulated-run states, no broken controls, and no console/runtime errors. Compare the pixel atmosphere, typography, thin borders, square proportions and spacing against the provided reference files. Fix issues found before delivery.
