# BodyLog AI Copilot Web

This directory contains the Next.js interface for BodyLog AI Copilot. It connects to the local LangGraph Server, renders streamed messages and presents health tips, record drafts, confirmation controls and history summaries.

Use the repository-level [README](../../README.md) for installation, environment variables and the complete demo flow.

## Local development

Run from the repository root:

```powershell
pnpm run dev:web
```

The interface is available at <http://localhost:3000>. The default local graph connection is:

- API URL: `http://localhost:2024`
- Graph ID: `agent`

The UI is adapted from LangChain's open-source Agent Chat UI. Attribution and license information are recorded in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
