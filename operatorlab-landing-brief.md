# AGNES OperatorLab Landing Page — Design Implementation Brief

## Objective
Create a public landing page at the root of the existing AGNES OperatorLab React/Vite app. Follow the full Mindcase MP4 and `design (2).md` closely in visual execution and interaction quality, but replace all Mindcase identity, copy, API directory, logo content, and unrelated sections with accurate OperatorLab product content. Keep the current engineering workspace intact and reachable through a clear `Launch workspace` CTA.

## Authority and source assets
- The video at `D:\codered\Screen Recording 2026-12-08 163800.mp4` is the visual ground truth for appearance, section rhythm, transitions, motion, and interactions.
- `D:\codered\design (2).md` provides measured tokens and layout rules, especially for sections and states not fully visible.
- Reference rules to preserve: cobalt blue gradients with crisp square pixel/dither clouds, square-cell stepped section transitions, white/off-white editorial fields, near-black footer, technical display monospace plus neutral sans and mono details, rectangular buttons/inputs, hairline rules, restrained motion, reduced-motion support.
- Match the recorded desktop proportions around 1534px CSS width and allow the video to resolve ambiguities in the spec. Implement a sensible responsive version based on the spec.

## Product and copy adaptation
AGNES OperatorLab is an engineering tool for numerical operator optimization. The page should present its value as configuring a workload, identifying bottlenecks, comparing candidates, and checking numerical tolerance. Use only product-relevant content. Do not copy Mindcase's branding or exact copy.

Suggested landing composition, in the same section order and approximate geometry as the reference:
1. Transparent-in-hero header: AGNES pixel mark/wordmark; navigation such as Operators, Workflow, Benchmarks, Docs; right-side `Launch workspace` button.
2. Blue hero: large two-line display headline with one phrase inside the reference-style translucent box and four `+` corner marks. Supporting copy about optimizing numerical workloads. A compact copyable command, tool/language chips, a large white framed typewriter query field with changing numerical-optimization prompts, query/category chips, a monochrome marquee of relevant language/operator labels, and a trusted/workloads label.
3. Crisp 8-row pixel edge into white operator directory. Left intro/metrics; category filters; 3-column square operator cards with input/output or complexity tags. Hover lift + thin dark outline + diagonal-hatched offset shadow.
4. Soft off-white workflow explainer with a pixelated matrix/globe motif, faint concentric rings and axis, four offset steps: Configure workload, Analyze bottlenecks, Optimize candidate, Verify accuracy.
5. Blue `Optimize in 3 steps` section with three translucent bordered cards and small UI previews: define inputs/objective; inspect analysis; compare and verify output. Use crisp pixel creature/accent sparingly.
6. White comparison table comparing baseline/manual tuning, generic profiling, and AGNES OperatorLab using factual, engineering-relevant capabilities.
7. Notched cobalt CTA banner with a `Launch workspace` action.
8. Blue closing CTA with boxed phrase and command-style setup callout, then black footer with OperatorLab/product/docs/company links.

## Interaction expectations
- Header anchors scroll to actual sections; `Launch workspace` opens the existing dashboard/workspace without losing any of the existing ten-page application.
- Hero query runs a local demo interaction: query text cycles with caret/typewriter, chips populate the query, submit shows a clear preview toast/response and navigates to the Operator Workspace with contextual information if practical. No fake claims of real computation.
- Copy command provides clipboard feedback.
- Operator category filters filter visible operator cards; cards navigate to the appropriate existing workspace/operator selection where feasible.
- Marquee scrolls continuously in the direction shown by the video. Pixel cloud motion is slow; transitions are grid-aligned. All animation respects `prefers-reduced-motion`.
- Mobile: menu collapses, hero text/input stacks, chips wrap/scroll, operator cards become 2 then 1 column, workflow motif simplifies, three cards stack, comparison table scrolls horizontally, footer stacks.
- All controls have semantic labels, visible focus, and meaningful action/feedback.

## Architecture and limits
- Extend the existing React app; do not replace or remove the Dashboard, Projects, Operator Workspace, AI Analysis, Optimization Workspace, Execution Monitor, Verification Center, Benchmark Lab, Experiment History, or Settings.
- Use local CSS/SVG/canvas for pixels and diagrams; no remote image services. Reuse Lucide and current code conventions.
- Keep homepage and app navigation integrated in the same project. Add only required components/styles.
- Existing backend is absent, so demo interactions must stay clearly local/simulated.

## Validation
- Run `npm run build`.
- Inspect the homepage in a browser at desktop and mobile viewport widths if browser access permits.
- Compare spacing, palette, type hierarchy, section transitions, pixel effects, hover and scroll behavior against both local references. Report any remaining deviation if browser verification is blocked.
