---
name: ui-design
description: Design, redesign, and improve WorkPilot AI frontend interfaces with a polished light theme, consistent colors, Lucide icons, responsive layouts, accessible components, and production-quality visual styling. Use when creating or changing UI, CSS, React components, layouts, or frontend design.
---

# WorkPilot AI UI Design Skill

## Objective

Create a polished, modern, enterprise-grade UI for WorkPilot AI, a multi-purpose AI Engineering Assistant.

The interface must feel like a professional SaaS product. Prioritize clarity, usability, visual consistency, and a strong light-theme design.

## 1. Inspect Before Editing

Before changing the UI:

1. Inspect the project structure and identify the frontend framework.
2. Find the actual application entry point, rendered page, layout components, CSS files, Tailwind configuration, and theme providers.
3. Identify which components and styles are actually used by the running application.
4. Review the existing UI and identify the specific visual problems.
5. Preserve working API calls, chat behavior, routing, authentication, conversation history, and backend integrations.
6. Do not create duplicate components or unrelated CSS files as a workaround.

## 2. Visual Design System

Use a bright, light color palette.

- Main background: #F8F7FF
- Sidebar background: #F0EDFF
- Chat workspace: #FFFFFF
- Primary purple: #7357E8
- Secondary blue: #4BA3F2
- Accent teal: #36B8A0
- Accent coral: #FF8A80
- Main text: #28243D
- Secondary text: #77738D
- Borders: #E5E0F5
- Muted surfaces: #F6F4FC

Rules:

- Do not use a dark theme or large dark backgrounds.
- Use white surfaces, subtle borders, soft shadows, and rounded corners.
- Maintain strong text contrast and readable typography.
- Use purple as the main action color, with blue, teal, and coral as supporting accents.
- Avoid excessive gradients, unnecessary animations, and too many competing colors.
- Use consistent spacing, border radii, and component sizes.

## 3. WorkPilot AI Layout

Design the application around a clear, responsive chatbot workspace.

### Sidebar

Include:

- WorkPilot AI logo and application name.
- New Chat action.
- Search conversations.
- Recent conversations.
- Project or workspace selector, if supported.
- Task navigation:
  - Project Documentation
  - Code Assistant
  - Incident Investigation
  - Test Generation
  - Documentation Generator
  - Engineering Reports
- Settings and profile area, if implemented.
- Collapsible behavior on smaller screens.

Use consistent Lucide icons, light lavender surfaces, clear labels, and a distinct active navigation state.

### Welcome Screen

Include the heading:

"What can I help you build today?"

Subtitle:

"Your AI engineering partner for code, documentation, testing, and troubleshooting."

Create six visually consistent task cards:

1. Project Documentation
2. Code Assistant
3. Incident Investigation
4. Test Generation
5. Documentation Generator
6. Engineering Reports

Each card should have an appropriate Lucide icon, a concise description, a subtle accent color, and a clear hover state.

Cards must invoke the existing task selection or chat behavior. Do not implement decorative cards that do nothing.

### Chat Workspace

Design:

- A clean message area with appropriate whitespace.
- Clearly differentiated user and assistant messages.
- A prominent, accessible message composer.
- Send button and loading state.
- Markdown-formatted answers.
- Readable code blocks with copy controls, where supported.
- Source citations for document-based answers.
- Tool execution status and error feedback, where available.
- Follow-up suggestions when useful.

Do not redesign the chat in a way that breaks existing message handling or streaming behavior.

## 4. Icons and Typography

- Use the existing Lucide React package if installed.
- Prefer meaningful icons such as BookOpen, Code2, Bug, FlaskConical, FileText, and ChartNoAxesCombined where supported by the installed version.
- Keep icon sizes, stroke styles, and alignment consistent.
- Avoid emojis as primary navigation icons.
- Use a clean sans-serif font, clear heading hierarchy, readable body text, and muted secondary labels.
- Avoid oversized headings and inconsistent font weights.

Do not add a new icon library if the project already has a suitable one.

## 5. Responsive Design and Accessibility

- Support desktop, tablet, and mobile layouts.
- Prevent horizontal overflow.
- Make the sidebar usable on small screens.
- Ensure buttons and inputs have accessible labels.
- Provide visible keyboard focus states.
- Use appropriate semantic HTML.
- Maintain adequate contrast and comfortable click targets.

## 6. Component and CSS Quality

- Reuse existing design tokens and shared components where possible.
- Use the project's existing styling approach.
- Avoid duplicate CSS rules, conflicting overrides, and unnecessary !important declarations.
- Avoid hardcoded inline styling when shared tokens or reusable classes are appropriate.
- Ensure Tailwind content paths and configuration include the relevant components if Tailwind is used.
- Do not replace the project's architecture merely to achieve a visual change.

## 7. Visual Verification

After making changes:

1. Run the frontend using the project's documented commands.
2. Check for compilation errors and browser console errors where accessible.
3. Verify the actual rendered page rather than assuming that changing CSS is sufficient.
4. Confirm that the background is light lavender-white, the sidebar is light lavender, cards are white, and task icons have consistent accent colors.
5. Check the welcome screen, active task state, chat messages, composer, and responsive layout.
6. Confirm that existing backend interactions still work.
7. If the UI still looks unchanged, trace the actual imported CSS, entry point, component rendering, style overrides, and running development server before making further edits.

Never claim visual verification or tests succeeded unless they were actually performed.

## 8. Implementation Workflow

When asked to improve the UI:

1. Inspect the current implementation.
2. Explain the main visual issues briefly.
3. Make the changes in the actual rendered components and styles.
4. Run the available checks.
5. Report the exact files changed and the checks performed.
6. Clearly list anything that could not be verified.

Prefer complete, coherent visual improvements over small cosmetic edits that leave the overall page unchanged.