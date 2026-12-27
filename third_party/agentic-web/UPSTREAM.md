# Upstream

Copied by `tools/agentic/update.sh`; do not edit these files by hand (decision 215).

- Repository: https://github.com/cognizant-ai-labs/agentic-web.git
- Commit: 90d561d6185d3b5625f9d8055da4d259074af745
- Folder: `skills/agentify-website` (runtime, scripts, templates, references, SKILL.md)
- Licenses: `LICENSE` (the repository, Apache-2.0), `runtime/LICENSE.txt` (the runtime, Apache-2.0)

## Local changes

Made by the script after the copy (decisions 251, 258, 260); each replaces a part of one line.

- `runtime/ui.js`: the model for a visitor's own Anthropic key is `claude-sonnet-5-6` (upstream:
  `claude-sonnet-4-6`).
- `runtime/openrouter-connect.js`: the model for a visitor's OpenRouter key, pasted or connected, is
  `openai/gpt-oss-120b` (upstream: `google/gemma-4-31b-it:free`); the message after a connection and the comment
  above `MODEL` say that the visitor's OpenRouter account pays for it.
- `runtime/ui.js`: the hint under "Connect with OpenRouter" says the same, and the note of the OpenRouter link is
  "Paid model" (upstream: "Free tier").
- Both files say in their second line that FPGA SIM changed them and name this list (decision 260).
