#!/bin/zsh
# Rebuild figures, deck and PDF. Needs: pptxgenjs (NODE_PATH), PPTX_SKILL dir, python venv with lxml/defusedxml for validation.
SCR=/private/tmp/claude-501/-Users-mayfairmi6-Downloads-generativeai-project/70d5b643-179f-4c22-aa0d-b23c1f939d82/scratchpad
export PPTX_SKILL="/Users/mayfairmi6/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/8da667f8-c087-4290-b0a4-053205d22747/236b6751-6ace-49a4-a256-ea451407dfb0/skills/pptx"
export NODE_PATH=$SCR/tools/node_modules
cd "$(dirname $0)"
node build_deck_v3.js . FlowATC_Selective_History_Slot_A.pptx || exit 1
$SCR/pyenv/bin/python "$PPTX_SKILL/scripts/office/validate.py" FlowATC_Selective_History_Slot_A.pptx | tail -3
mkdir -p $SCR/render; rm -f $SCR/render/s-*.jpg $SCR/render/deck.*
cp FlowATC_Selective_History_Slot_A.pptx $SCR/render/deck.pptx
(cd $SCR/render && $SCR/pyenv/bin/python "$PPTX_SKILL/scripts/office/soffice.py" --headless --convert-to pdf deck.pptx >/dev/null 2>&1 && pdftoppm -jpeg -r 80 deck.pdf s && ls s-*.jpg | wc -l)
