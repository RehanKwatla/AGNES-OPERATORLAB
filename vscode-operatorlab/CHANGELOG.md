# Changelog

## 1.2.4

- Redesigned the `AGNES: Open OperatorLab` dashboard webview (`src/webview.ts`) with native VS Code dark/light theme variables, a 3-step workflow stepper, KPI summary tiles, smart Sign In/Sign Out header, actionable empty states, responsive scrollable tables, and refined brand mark.

## 1.2.3

- Automatically select an existing project or create a default `"VS Code Experiments"` project when saving/analyzing an experiment with no project selected, removing the dead-end `"Select or create a project first."` error.

## 1.2.2

- Prevented optional MCP provider registration errors from blocking extension command registration (`operatorlab.signIn` and all workbench commands).
- Wired sidebar Sign In / Sign Out buttons directly to `runSignIn` / `runSignOut` and added `onView:operatorlab.workbench` activation event.

## 1.2.1

- Fixed monochrome Activity Bar SVG icon (`media/icon.svg`) by removing the solid background rectangle so VS Code masks the 3×3 sparse-matrix grid properly.

## 1.2.0

- Redesigned sidebar into a 4-stage researcher workflow (`Analyze`, `Experiment`, `Optimize`, `Results`) with progressive disclosure.
- Replaced inline sidebar `<textarea>` candidate editing with native VS Code editor/diff workflows and added `Approve & Run`.
- Added reproducible Markdown experiment report export (`Copy Report` / `Open Full Report`) and workspace persistence for valid workload settings.
- Streamlined the Python editor context menu to reduce clutter.

## 1.1.2

- Added AGNES OperatorLab Activity Bar icon and Quick Actions sidebar view.

## 1.1.1

- Added 128×128 AGNES OperatorLab extension icon.

## 1.0.0

- Initial release with MCP server provider registration, active-file kernel verification/benchmarking, operator catalog quick-pick, and workbench webview.
